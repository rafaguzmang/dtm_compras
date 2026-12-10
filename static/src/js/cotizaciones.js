/** @odoo-module **/

import { Component, useState, onWillStart, useExternalListener } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { PreciosModal } from "@dtm_compras/js/precios_modal";
import { SeguimientoModal } from "@dtm_compras/js/seguimiento_modal";
import { ProveedoresModal, NUM_COTIZACIONES } from "@dtm_compras/js/proveedores_modal";

export class Cotizaciones extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.notification = useService("notification");
        this.state = useState({
            materiales: [],
            cargando: true,
            error: null,
            modalMaterial: null, // material de la fila abierta en el modal (null = cerrado)
            modalOrdenes: [],    // órdenes de dtm.compras.requerido que piden ese material
            modalCargando: false,
            modalError: null,
            modalGuardado: null, // {tipo: 'guardando' | 'ok' | 'error', texto}
            proveedores: [],
            modalQuitadas: 0,     // órdenes quitadas del modal (solo en pantalla, no del modelo)
            puedeComprar: false,  // lo decide el servidor según el correo del usuario
            puedeCotizar: false,  // admin y usuario de compras: ven y capturan cotizaciones de proveedores
            comprando: false,
            preciosAbierto: false, // modal de la tabla de precios (PreciosModal)
            seguimientoAbierto: false, // modal de seguimiento de OT/NPI (SeguimientoModal)
            proveedoresAbierto: false, // popup de cotizaciones de proveedores (ProveedoresModal)
            // Filtros de la tabla de material directo (t-model en el XML)
            filtros: { folio: "", codigo: "", cliente: "", proveedor: "" },
            // Selección manual de filas del material directo (para juntarlas y hacer screenshot).
            // modo: "" = sin usar, "eligiendo" = se muestran checkboxes, "filtrado" = solo las elegidas
            seleccion: { modo: "", ids: {} },
        });

        // Zonas de la vista: arriba material directo (OT, NPI, otros), abajo indirecto (Requi)
        this.zonas = [
            {
                clave: "proj",
                kicker: "Material directo",
                titulo: "Material para proyectos",
                descripcion: "Órdenes de trabajo (OT), NPI y otros",
                filtro: (m) => !m.requi,
                filtrable: true, // los filtros solo aplican a esta zona
            },
            {
                clave: "prod",
                kicker: "Material indirecto",
                titulo: "Material para producción y consumibles",
                descripcion: "Requisiciones",
                filtro: (m) => m.requi,
            },
        ];

        onWillStart(() =>
            Promise.all([this.cargarMateriales(), this.cargarProveedores(), this.cargarPermisos()])
        );
        // Cerrar el modal abierto con Escape
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key !== "Escape") {
                return;
            }
            // El popup de proveedores va encima del modal del material: se cierra primero
            if (this.state.proveedoresAbierto) {
                this.state.proveedoresAbierto = false;
            } else if (this.state.preciosAbierto) {
                this.state.preciosAbierto = false;
            } else if (this.state.seguimientoAbierto) {
                this.state.seguimientoAbierto = false;
            } else if (this.state.modalMaterial) {
                this.cerrarModal();
            }
        });
    }

    abrirModal(material) {
        console.log("Abriendo modal para material:", material);
        this.state.modalMaterial = material;
        this.cargarOrdenes(material);
    }

    // Órdenes de dtm.compras.requerido que piden el material (endpoint JSON-RPC)
    async cargarOrdenes(material) {
        this.state.modalOrdenes = [];
        this.state.modalQuitadas = 0;
        this.state.modalError = null;
        this.state.modalCargando = true;
        // Si mientras llega la respuesta se cerró el modal o se abrió otro material, se descarta
        const sigueAbierto = () => this.state.modalMaterial && this.state.modalMaterial.id === material.id;
        try {
            const ordenes = await this.rpc("/dtm_compras/material/get_ordenes", {
                codigo: material.codigo,
                tipo_orden: material.requi ? "Requi" : "Directo",
            });
            if (sigueAbierto()) {
                this.state.modalOrdenes = ordenes;
            }
        } catch (error) {
            console.error("Error al consultar las órdenes del material", error);
            if (sigueAbierto()) {
                this.state.modalError = "No se pudieron cargar las órdenes de este material.";
            }
        } finally {
            if (sigueAbierto()) {
                this.state.modalCargando = false;
            }
        }
    }

    async cargarPermisos() {
        try {
            const permisos = await this.rpc("/dtm_compras/cotizaciones/permisos", {});
            this.state.puedeComprar = Boolean(permisos.puede_comprar);
            this.state.puedeCotizar = Boolean(permisos.puede_cotizar);
        } catch (error) {
            console.error("Error al consultar los permisos", error);
            this.state.puedeComprar = false;
            this.state.puedeCotizar = false;
        }
    }

    /**
     * Quita una orden solo de la lista del modal; no toca dtm.compras.requerido.
     * Al cerrar y volver a abrir, cargarOrdenes() la trae otra vez del servidor.
     */
    quitarOrden(orden) {
        this.state.modalOrdenes = this.state.modalOrdenes.filter((o) => o.id !== orden.id);
        this.state.modalQuitadas++;
    }

    /**
     * Campos obligatorios para comprar (Observaciones es opcional). Precio en 0 cuenta como vacío.
     * Mismas reglas que el endpoint /comprar: el proveedor sale de la cotización seleccionada,
     * así que se pide esa en lugar del proveedor.
     */
    camposFaltantes(material) {
        if (!material) {
            return [];
        }
        const requeridos = [
            ["mostrador", "mostrador"],
            ["mayoreo", "mayoreo"],
            ["unitario", "precio unitario"],
            ["fecha_recepcion", "fecha estimada"],
        ];
        const faltantes = requeridos.filter(([campo]) => !material[campo]).map(([, etiqueta]) => etiqueta);
        if (!(material.cotizaciones || []).some((c) => c.seleccionado)) {
            faltantes.unshift("cotización de proveedor seleccionada");
        }
        return faltantes;
    }

    /**
     * Compra solo las órdenes que quedaron en el modal (igual que Confirmar del wizard):
     * pasan a dtm.compras.realizado y se borran de dtm.compras.requerido.
     */
    async comprar() {
        const material = this.state.modalMaterial;
        const ordenes = this.state.modalOrdenes;
        if (!material || !ordenes.length || this.state.comprando) {
            return;
        }
        this.state.comprando = true;
        try {
            const resultado = await this.rpc("/dtm_compras/material/comprar", {
                material_id: material.id,
                requerido_ids: ordenes.map((o) => o.id),
            });
            this.notification.add(
                `${material.nombre}: ${resultado.comprados} orden(es) enviadas a compras realizadas.`,
                { type: "success" }
            );
            this.cerrarModal();
            await this.cargarMateriales();
        } catch (error) {
            console.error("Error al autorizar", error);
            const detalle = error.data && error.data.message ? error.data.message : "No se pudo autorizar el material.";
            this.notification.add(detalle, { type: "danger" });
        } finally {
            this.state.comprando = false;
        }
    }

    get minCotizaciones() {
        return NUM_COTIZACIONES;
    }

    // Respuesta de guardar_cotizaciones: actualiza el mismo objeto que usa la tabla y el modal
    alGuardarCotizaciones(actualizado) {
        if (this.state.modalMaterial) {
            Object.assign(this.state.modalMaterial, actualizado);
        }
        this.state.proveedoresAbierto = false;
        this.state.modalGuardado = { tipo: "ok", texto: "Cotizaciones guardadas" };
    }

    cerrarModal() {
        this.state.proveedoresAbierto = false;
        this.state.modalQuitadas = 0;
        this.state.modalMaterial = null;
        this.state.modalOrdenes = [];
        this.state.modalCargando = false;
        this.state.modalError = null;
        this.state.modalGuardado = null;
    }

    async cargarProveedores() {
        try {
            this.state.proveedores = await this.rpc("/dtm_compras/proveedor/get_lista", {});
        } catch (error) {
            console.error("Error al consultar los proveedores", error);
        }
    }

    // Enter en un input: quita el foco para que el navegador dispare "change" y se guarde
    alPresionarTecla(ev) {
        if (ev.key === "Enter") {
            ev.target.blur();
        }
    }

    /**
     * Guarda un campo de dtm.compras.material. Se llama desde t-on-change, que el navegador
     * dispara al salir del input (o con Enter, ver alPresionarTecla) solo si el valor cambió.
     */
    async guardarCampo(material, campo, ev) {
        const input = ev.target;
        let valor = input.value;

        if (["mostrador", "mayoreo", "unitario"].includes(campo)) {
            valor = valor === "" ? 0 : Number(valor);
            if (Number.isNaN(valor) || valor < 0) {
                this.state.modalGuardado = { tipo: "error", texto: "Escribe un precio válido." };
                input.value = material[campo] || 0;
                return;
            }
        }

        this.state.modalGuardado = { tipo: "guardando", texto: "Guardando…" };
        try {
            const actualizado = await this.rpc("/dtm_compras/material/guardar", {
                material_id: material.id,
                campo,
                valor,
            });
            // Actualiza el mismo objeto que usa la tabla, así la fila refleja el cambio (p. ej. el total)
            Object.assign(material, actualizado);
            this.state.modalGuardado = { tipo: "ok", texto: "Cambios guardados" };
        } catch (error) {
            console.error(`Error al guardar ${campo}`, error);
            const detalle = error.data && error.data.message ? error.data.message : "No se pudo guardar.";
            this.state.modalGuardado = { tipo: "error", texto: detalle };
            // Regresa el input al último valor guardado
            input.value = material[campo] ?? "";
        }
    }

    // Totales del modal calculados a partir de las órdenes
    get resumenModal() {
        const ordenes = this.state.modalOrdenes;
        return {
            ordenes: new Set(ordenes.map((o) => `${o.tipo}-${o.folio}`)).size,
            piezas: ordenes.reduce((suma, o) => suma + (o.cantidad || 0), 0),
            nesteo: ordenes.filter((o) => o.nesteo).length,
        };
    }

    porcentajeDe(orden, piezas) {
        return piezas ? `${Math.round((orden.cantidad / piezas) * 100)}%` : "—";
    }

    async cargarMateriales() {
        this.state.cargando = true;
        this.state.error = null;
        try {
            const response = await fetch("/dtm_compras/material/get_data", { method: "GET" });
            if (!response.ok) {
                throw new Error(`Error ${response.status} al consultar materiales`);
            }
            this.state.materiales = await response.json();
        } catch (error) {
            console.error(error);
            this.state.error = error.message;
        } finally {
            this.state.cargando = false;
        }
    }

    materialesDe(zona) {
        const materiales = this.state.materiales.filter(zona.filtro);
        return zona.filtrable ? materiales.filter((m) => this.cumpleFiltros(m)) : materiales;
    }

    totalDe(zona) {
        return this.state.materiales.filter(zona.filtro).length;
    }

    // ---------------------------------------------------------------- Filtros
    get materialesDirectos() {
        return this.state.materiales.filter((m) => !m.requi);
    }

    // Clientes de las órdenes (dtm.compras.requerido cruzado con dtm.odt) del material directo
    // Órdenes (dtm.compras.requerido) del material directo. Valor "tipo|folio" porque una OT y
    // una NPI pueden compartir número.
    get opcionesFolio() {
        const folios = new Map();
        for (const material of this.materialesDirectos) {
            for (const orden of material.ordenes || []) {
                const clave = this.claveOrden(orden);
                if (orden.folio && !folios.has(clave)) {
                    folios.set(clave, { clave, etiqueta: `${orden.tipo} ${orden.folio}`, tipo: orden.tipo, folio: orden.folio });
                }
            }
        }
        const numero = (folio) => Number(folio) || 0;
        return [...folios.values()].sort(
            (a, b) => a.tipo.localeCompare(b.tipo, "es") || numero(a.folio) - numero(b.folio)
        );
    }

    // Códigos de dtm.compras.material del material directo
    get opcionesCodigo() {
        const codigos = new Map();
        for (const material of this.materialesDirectos) {
            const clave = String(material.codigo);
            if (!codigos.has(clave)) {
                codigos.set(clave, { clave, etiqueta: `${material.codigo} · ${material.nombre}` });
            }
        }
        return [...codigos.values()].sort((a, b) => Number(a.clave) - Number(b.clave));
    }

    claveOrden(orden) {
        return `${orden.tipo}|${orden.folio}`;
    }

    get opcionesCliente() {
        const clientes = new Set();
        for (const material of this.materialesDirectos) {
            for (const orden of material.ordenes || []) {
                if (orden.cliente) {
                    clientes.add(orden.cliente);
                }
            }
        }
        return [...clientes].sort((a, b) => a.localeCompare(b, "es"));
    }

    // Proveedores asignados en dtm.compras.material del material directo
    get opcionesProveedor() {
        const proveedores = new Map();
        for (const material of this.materialesDirectos) {
            if (material.proveedor_id) {
                proveedores.set(String(material.proveedor_id), material.proveedor);
            }
        }
        return [...proveedores]
            .map(([id, nombre]) => ({ id, nombre }))
            .sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
    }

    cumpleFiltros(material) {
        const f = this.state.filtros;
        const ordenes = material.ordenes || [];

        if (f.folio && !ordenes.some((o) => this.claveOrden(o) === f.folio)) {
            return false;
        }
        if (f.codigo && String(material.codigo) !== f.codigo) {
            return false;
        }
        if (f.cliente && !ordenes.some((o) => o.cliente === f.cliente)) {
            return false;
        }
        if (this.state.seleccion.modo === "filtrado" && !this.state.seleccion.ids[material.id]) {
            return false;
        }
        if (f.proveedor === "sin") {
            if (material.proveedor_id) {
                return false;
            }
        } else if (f.proveedor && String(material.proveedor_id) !== f.proveedor) {
            return false;
        }
        return true;
    }

    // Chips con los filtros activos
    get filtrosActivos() {
        const f = this.state.filtros;
        const activos = [];
        if (f.folio) activos.push({ clave: "folio", etiqueta: "Orden", valor: f.folio.replace("|", " ") });
        if (f.codigo) activos.push({ clave: "codigo", etiqueta: "Código", valor: f.codigo });
        if (f.cliente) activos.push({ clave: "cliente", etiqueta: "Cliente", valor: f.cliente });
        if (f.proveedor) {
            const proveedor = this.opcionesProveedor.find((p) => p.id === f.proveedor);
            activos.push({
                clave: "proveedor",
                etiqueta: "Proveedor",
                valor: f.proveedor === "sin" ? "Sin proveedor" : proveedor ? proveedor.nombre : f.proveedor,
            });
        }
        if (this.state.seleccion.modo === "filtrado") {
            activos.push({ clave: "seleccion", etiqueta: "Selección", valor: `${this.filasSeleccionadas} fila(s)` });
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
        if (seleccion.modo === "eligiendo") {
            if (this.filasSeleccionadas) {
                seleccion.modo = "filtrado";
            }
        } else {
            seleccion.modo = "eligiendo";
        }
    }

    cancelarSeleccion() {
        this.state.seleccion.modo = "";
        this.state.seleccion.ids = {};
    }

    alternarFila(material) {
        const ids = this.state.seleccion.ids;
        if (ids[material.id]) {
            delete ids[material.id];
        } else {
            ids[material.id] = true;
        }
    }

    // Mientras se eligen filas, el clic en la fila la marca en lugar de abrir el modal
    eligiendoEn(zona) {
        return zona.filtrable && this.state.seleccion.modo === "eligiendo";
    }

    alClicFila(zona, material) {
        if (this.eligiendoEn(zona)) {
            this.alternarFila(material);
        } else {
            this.abrirModal(material);
        }
    }

    resumenDe(zona) {
        const materiales = this.materialesDe(zona);
        return {
            materiales: materiales.length,
            sinProveedor: materiales.filter((m) => !m.proveedor).length,
            total: materiales.reduce((suma, m) => suma + (m.costo || 0), 0),
        };
    }

    // Un chip por folio (sin repetir) con su tipo de orden
    foliosDe(material) {
        const folios = new Map();
        for (const orden of material.ordenes || []) {
            folios.set(`${orden.tipo}-${orden.folio}`, orden);
        }
        return [...folios.values()];
    }

    claseFolio(tipo) {
        return ["OT", "NPI", "Requi"].includes(tipo) ? `comprascot-fol--${tipo}` : "";
    }

    formatoMoneda(valor) {
        return (valor || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
    }
}
Cotizaciones.template = "dtm_compras.cotizaciones_nuevo";
Cotizaciones.components = { PreciosModal, SeguimientoModal, ProveedoresModal };

registry.category("actions").add("dtm_compras.cotizaciones_nuevo", Cotizaciones);
