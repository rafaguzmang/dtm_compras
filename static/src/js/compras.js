/** @odoo-module **/

import { Component, useState, onWillStart, useExternalListener } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { CompradosModal } from "@dtm_compras/js/comprados_modal";
import { OrdenCompraModal } from "@dtm_compras/js/orden_compra_modal";
import { RevisarOrdenesModal } from "@dtm_compras/js/revisar_ordenes_modal";
import { ReporteProyectosModal } from "@dtm_compras/js/reporte_proyectos_modal";

/**
 * Vista OWL de Compras (dtm.compras.realizado). Muestra lo autorizado que falta por comprar
 * (filtro "Para Comprar" de la vista tree) agrupado por material: arriba OT, NPI y otros,
 * abajo requisiciones. Al abrir un material se ven sus órdenes en solo lectura; lo único que
 * se captura la orden de compra de cada renglón (columna O.C.: se guarda al cambiarla y la
 * llena el folio al generar una orden de compra con ese material). Comprar marca los renglones
 * como comprados (listo_btn). Lo ya comprado se consulta en CompradosModal.
 */
export class Compras extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.notification = useService("notification");
        this.state = useState({
            renglones: [],
            cargando: true,
            error: null,
            puedeComprar: false,
            filtros: { texto: "", folio: "", cliente: "", proveedor: "" },
            // Selección manual de materiales (como en Cotizaciones) para armar el reporte por proyecto.
            // modo: "" = sin usar, "eligiendo" = se muestran checkboxes, "filtrado" = solo los elegidos
            seleccion: { modo: "", ids: {} },
            reporteAbierto: false, // ReporteProyectosModal
            // Modal del material
            modalGrupo: null,
            modalRenglones: [], // renglones del grupo que siguen en esta compra
            comprando: false,
            modalError: null,
            ocGuardando: null, // id del renglón cuya O.C. se está guardando
            compradosZona: null, // zona cuyo modal de comprados está abierto (null = cerrado)
            // Orden de compra: null (cerrado), "nueva" y "actualizar" (OrdenCompraModal) o
            // "revisar" (historial, RevisarOrdenesModal)
            ordenVista: null,
            ordenFolio: null, // folio de la orden que se actualiza
        });

        this.zonas = [
            {
                clave: "proj",
                kicker: "Material directo",
                titulo: "Material para proyectos",
                descripcion: "Órdenes de trabajo (OT), NPI y otros",
                filtro: (g) => !g.requi,
                requi: false,
                compradosTitulo: "Comprados · OT, NPI y otros",
            },
            {
                clave: "prod",
                kicker: "Material indirecto",
                titulo: "Material para producción y consumibles",
                descripcion: "Requisiciones",
                filtro: (g) => g.requi,
                requi: true,
                compradosTitulo: "Comprados · Requisiciones",
            },
        ];

        onWillStart(() => this.cargar());
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key !== "Escape") {
                return;
            }
            if (this.state.ordenVista) {
                // Actualizar regresa al historial, el historial a la nueva orden y esta se cierra
                this.state.ordenVista = { actualizar: "revisar", revisar: "nueva" }[this.state.ordenVista] || null;
            } else if (this.state.compradosZona) {
                this.state.compradosZona = null;
            } else if (this.state.reporteAbierto) {
                this.state.reporteAbierto = false;
            } else if (this.state.modalGrupo) {
                this.cerrarModal();
            }
        });
    }

    get zonaComprados() {
        return this.zonas.find((z) => z.clave === this.state.compradosZona) || null;
    }

    async cargar() {
        this.state.cargando = true;
        this.state.error = null;
        try {
            const datos = await this.rpc("/dtm_compras/compras/get_data", {});
            this.state.renglones = datos.renglones;
            this.state.puedeComprar = Boolean(datos.puede_comprar);
        } catch (error) {
            console.error("Error al consultar las compras pendientes", error);
            this.state.error = "No se pudieron cargar las compras pendientes.";
        } finally {
            this.state.cargando = false;
        }
    }

    // ------------------------------------------------------------------ Grupos
    /** Un grupo por material (requisición o no, código y nombre), como en Cotizaciones. */
    get todosLosGrupos() {
        const grupos = new Map();
        for (const r of this.state.renglones) {
            const clave = `${r.requi ? 1 : 0}|${r.codigo}|${r.nombre}`;
            let grupo = grupos.get(clave);
            if (!grupo) {
                grupo = { clave, requi: r.requi, codigo: r.codigo, nombre: r.nombre, renglones: [] };
                grupos.set(clave, grupo);
            }
            grupo.renglones.push(r);
        }
        return [...grupos.values()].map((g) => this.resumirGrupo(g));
    }

    resumirGrupo(grupo) {
        const renglones = grupo.renglones;
        const proveedores = [...new Set(renglones.map((r) => r.proveedor).filter(Boolean))];
        const unitarios = [...new Set(renglones.map((r) => r.unitario))];
        const fechas = (campo) => renglones.map((r) => r[campo]).filter(Boolean).sort();
        return Object.assign(grupo, {
            cantidad: renglones.reduce((s, r) => s + (r.cantidad || 0), 0),
            costo: renglones.reduce((s, r) => s + (r.costo || 0), 0),
            proveedores,
            unitario: unitarios.length === 1 ? unitarios[0] : null, // null = precios distintos
            solicitado: fechas("solicitado")[0] || null,
            fechaRecepcion: fechas("fecha_recepcion")[0] || null,
            extra: renglones.some((r) => r.extra_materials),
        });
    }

    gruposDe(zona) {
        return this.todosLosGrupos.filter(zona.filtro).filter((g) => this.cumpleFiltros(g));
    }

    totalDe(zona) {
        return this.todosLosGrupos.filter(zona.filtro).length;
    }

    resumenDe(zona) {
        const grupos = this.gruposDe(zona);
        return {
            materiales: grupos.length,
            ordenes: new Set(grupos.flatMap((g) => g.renglones.map((r) => this.claveOrden(r)))).size,
            total: grupos.reduce((s, g) => s + g.costo, 0),
        };
    }

    // Un chip por orden (sin repetir)
    foliosDe(grupo) {
        const folios = new Map();
        for (const r of grupo.renglones) {
            folios.set(this.claveOrden(r), r);
        }
        return [...folios.values()];
    }

    claveOrden(renglon) {
        return `${renglon.tipo}|${renglon.folio}`;
    }

    claseFolio(tipo) {
        return ["OT", "NPI", "Requi"].includes(tipo) ? `comprasrea-fol--${tipo}` : "";
    }

    // ----------------------------------------------------------------- Filtros
    get opcionesFolio() {
        const folios = new Map();
        for (const r of this.state.renglones) {
            const clave = this.claveOrden(r);
            if (r.folio && !folios.has(clave)) {
                folios.set(clave, { clave, etiqueta: `${r.tipo || "—"} ${r.folio}`, tipo: r.tipo, folio: r.folio });
            }
        }
        const numero = (folio) => Number(folio) || 0;
        return [...folios.values()].sort(
            (a, b) => (a.tipo || "").localeCompare(b.tipo || "", "es") || numero(a.folio) - numero(b.folio)
        );
    }

    get opcionesCliente() {
        const clientes = new Set(this.state.renglones.map((r) => r.cliente).filter(Boolean));
        return [...clientes].sort((a, b) => a.localeCompare(b, "es"));
    }

    get opcionesProveedor() {
        const proveedores = new Set(this.state.renglones.map((r) => r.proveedor).filter(Boolean));
        return [...proveedores].sort((a, b) => a.localeCompare(b, "es"));
    }

    cumpleFiltros(grupo) {
        const f = this.state.filtros;
        const texto = f.texto.trim().toLowerCase();
        if (texto && !`${grupo.codigo} ${grupo.nombre}`.toLowerCase().includes(texto)) {
            return false;
        }
        if (f.folio && !grupo.renglones.some((r) => this.claveOrden(r) === f.folio)) {
            return false;
        }
        if (f.cliente && !grupo.renglones.some((r) => r.cliente === f.cliente)) {
            return false;
        }
        if (f.proveedor && !grupo.proveedores.includes(f.proveedor)) {
            return false;
        }
        if (this.state.seleccion.modo === "filtrado" && !this.state.seleccion.ids[grupo.clave]) {
            return false;
        }
        return true;
    }

    get filtrosActivos() {
        const f = this.state.filtros;
        const activos = [];
        if (f.texto.trim()) activos.push({ clave: "texto", etiqueta: "Material", valor: f.texto.trim() });
        if (f.folio) activos.push({ clave: "folio", etiqueta: "Orden", valor: f.folio.replace("|", " ") });
        if (f.cliente) activos.push({ clave: "cliente", etiqueta: "Cliente", valor: f.cliente });
        if (f.proveedor) activos.push({ clave: "proveedor", etiqueta: "Proveedor", valor: f.proveedor });
        if (this.state.seleccion.modo === "filtrado") {
            activos.push({ clave: "seleccion", etiqueta: "Selección", valor: `${this.filasSeleccionadas} material(es)` });
        }
        return activos;
    }

    quitarFiltro(clave) {
        if (clave === "seleccion") {
            this.cancelarSeleccion();
        } else {
            this.state.filtros[clave] = "";
        }
    }

    limpiarFiltros() {
        for (const clave of Object.keys(this.state.filtros)) {
            this.state.filtros[clave] = "";
        }
        this.cancelarSeleccion();
    }

    // ------------------------------------------------- Selección manual de filas
    get filasSeleccionadas() {
        return Object.keys(this.state.seleccion.ids).length;
    }

    // Botón de 3 estados: sin usar → eligiendo → filtrado → (editar) eligiendo
    avanzarSeleccion() {
        const seleccion = this.state.seleccion;
        if (seleccion.modo !== "eligiendo") {
            seleccion.modo = "eligiendo";
        } else if (this.filasSeleccionadas) {
            seleccion.modo = "filtrado";
        }
    }

    cancelarSeleccion() {
        this.state.seleccion.modo = "";
        this.state.seleccion.ids = {};
    }

    alternarFila(grupo) {
        const ids = this.state.seleccion.ids;
        if (ids[grupo.clave]) {
            delete ids[grupo.clave];
        } else {
            ids[grupo.clave] = true;
        }
    }

    get eligiendo() {
        return this.state.seleccion.modo === "eligiendo";
    }

    // Mientras se eligen filas, el clic en la fila la marca en lugar de abrir el modal
    alClicFila(grupo) {
        if (this.eligiendo) {
            this.alternarFila(grupo);
        } else {
            this.abrirModal(grupo);
        }
    }

    /**
     * Renglones del reporte por proyecto: los de los materiales visibles en las dos tablas,
     * sin los de otras órdenes, clientes o proveedores si esos filtros están puestos.
     */
    get renglonesReporte() {
        const f = this.state.filtros;
        return this.zonas
            .flatMap((zona) => this.gruposDe(zona))
            .flatMap((grupo) => grupo.renglones)
            .filter((r) => (!f.folio || this.claveOrden(r) === f.folio)
                && (!f.cliente || r.cliente === f.cliente)
                && (!f.proveedor || r.proveedor === f.proveedor));
    }

    // ------------------------------------------------------------------- Modal
    abrirModal(grupo) {
        this.state.modalGrupo = grupo;
        this.state.modalRenglones = [...grupo.renglones];
        this.state.modalError = null;
    }

    cerrarModal() {
        this.state.modalGrupo = null;
        this.state.modalRenglones = [];
        this.state.modalError = null;
    }

    /**
     * Quita un renglón solo de esta compra (en pantalla, no del modelo): no se compra. Al
     * reabrir el material regresa.
     */
    quitarRenglon(renglon) {
        this.state.modalRenglones = this.state.modalRenglones.filter((r) => r.id !== renglon.id);
    }

    get quitados() {
        const grupo = this.state.modalGrupo;
        return grupo ? grupo.renglones.length - this.state.modalRenglones.length : 0;
    }

    get resumenModal() {
        const renglones = this.state.modalRenglones;
        return {
            ordenes: new Set(renglones.map((r) => this.claveOrden(r))).size,
            piezas: renglones.reduce((s, r) => s + (r.cantidad || 0), 0),
            total: renglones.reduce((s, r) => s + (r.costo || 0), 0),
            proveedores: [...new Set(renglones.map((r) => r.proveedor).filter(Boolean))],
        };
    }

    /** 'N/A' es lo que pone el sistema cuando todavía no hay orden de compra. */
    ocValida(valor) {
        const texto = (valor || "").trim();
        return Boolean(texto) && texto.toUpperCase() !== "N/A";
    }

    // Renglones de la compra que todavía no tienen orden de compra
    get sinOrdenCompra() {
        return this.state.modalRenglones.filter((r) => !this.ocValida(r.orden_compra)).length;
    }

    /** Guarda la O.C. de un renglón al salir del input (cambia el renglón en el modelo). */
    async cambiarOrdenCompra(renglon, ev) {
        const valor = ev.target.value.trim();
        if (valor === (renglon.orden_compra || "")) {
            return;
        }
        this.state.ocGuardando = renglon.id;
        this.state.modalError = null;
        try {
            const resultado = await this.rpc("/dtm_compras/compras/set_orden_compra", {
                realizado_id: renglon.id,
                orden_compra: valor,
            });
            renglon.orden_compra = resultado.orden_compra;
            renglon.orden_folio = resultado.orden_folio;
        } catch (error) {
            console.error("Error al guardar la orden de compra", error);
            ev.target.value = renglon.orden_compra || "";
            this.state.modalError = error.data && error.data.message ? error.data.message : "No se pudo guardar la orden de compra.";
        } finally {
            this.state.ocGuardando = null;
        }
    }

    async comprar() {
        const grupo = this.state.modalGrupo;
        const ids = this.state.modalRenglones.map((r) => r.id);
        if (!grupo || !ids.length || this.sinOrdenCompra || this.state.comprando || this.state.ocGuardando) {
            return;
        }
        this.state.comprando = true;
        this.state.modalError = null;
        try {
            const resultado = await this.rpc("/dtm_compras/compras/comprar", { realizado_ids: ids });
            this.notification.add(`${resultado.comprados} renglón(es) comprados.`, { type: "success" });
            this.cerrarModal();
            await this.cargar();
        } catch (error) {
            console.error("Error al comprar", error);
            this.state.modalError = error.data && error.data.message ? error.data.message : "No se pudo realizar la compra.";
        } finally {
            this.state.comprando = false;
        }
    }

    // -------------------------------------------------------- Orden de compra
    /**
     * Material que se puede agregar a una orden nueva: pendiente de comprar y sin orden de
     * compra guardada (orden_folio es el folio de dtm.compras.ordenes; el texto libre de la
     * vista tree no cuenta como orden).
     */
    get pendientesSinOrden() {
        return this.state.renglones.filter((r) => !r.orden_folio);
    }

    /** Al actualizar también se puede volver a agregar el material que ya era de esa orden. */
    get pendientesDeOrden() {
        const folio = this.state.ordenFolio;
        return this.state.renglones.filter((r) => !r.orden_folio || r.orden_folio === folio);
    }

    abrirOrden(vista, folio = null) {
        this.state.ordenFolio = folio;
        this.state.ordenVista = vista;
    }

    async alGuardarOrden(orden) {
        const actualizada = this.state.ordenVista === "actualizar";
        this.notification.add(`Orden de compra ${orden.folio} ${actualizada ? "actualizada" : "guardada"}.`, {
            type: "success",
            buttons: [{
                name: "Imprimir",
                icon: "fa-print",
                primary: true,
                onClick: () => window.open(`/report/pdf/dtm_compras.orden_compra_template/${orden.id}`, "_blank"),
            }],
        });
        // Después de actualizar se regresa al historial para seguir revisando
        this.abrirOrden(actualizada ? "revisar" : null);
        await this.cargar();
    }

    // ---------------------------------------------------------------- Formatos
    formatoMoneda(valor) {
        return (valor || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
    }

    formatoFecha(valor) {
        if (!valor) {
            return "—";
        }
        const [anio, mes, dia] = valor.slice(0, 10).split("-");
        return `${dia}/${mes}/${anio}`;
    }
}
Compras.template = "dtm_compras.compras";
Compras.components = { CompradosModal, OrdenCompraModal, RevisarOrdenesModal, ReporteProyectosModal };

registry.category("actions").add("dtm_compras.compras", Compras);
