/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

// Igual que TASA_IVA en models/dtm_compras_comparacion.py
export const TASA_IVA = 0.16;

// Mismo formato que PATRON_RFC en models/dtm_compras_comparacion.py
const PATRON_RFC = /^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$/;

let siguienteLinea = 1;

/**
 * Modal para llenar la orden de compra (dtm.compras.ordenes) desde el modal de un material
 * en Compras. El RFC sale del catálogo de proveedores (dtm.compras.proveedores); si el
 * proveedor no lo tiene se pide y el servidor lo guarda en el catálogo.
 *
 * Cada renglón de la orden sale de renglones de dtm.compras.realizado pendientes de comprar
 * (realizadoIds): los del material abierto y los que se agreguen con "Agregar renglón", que
 * solo ofrece material pendiente que todavía no está en la orden. Al guardar regresa con
 * props.onSaved el folio y los ids de realizado de toda la orden, para comprarlos juntos.
 *
 * props.renglones: renglones de dtm.compras.realizado que quedaron en la compra.
 * props.pendientes: todos los renglones pendientes de comprar (los que muestra Compras).
 * props.proveedor: nombre del proveedor de los renglones (para preseleccionarlo).
 * props.folio: con folio el modal actualiza esa orden (la carga del servidor); sin él la crea.
 */
export class OrdenCompraModal extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.state = useState({
            proveedores: [],
            proveedorId: "",
            cliente: "", // solo lectura: lo llena elegirProveedor
            rfc: "",
            fecha: this.hoy(),
            lineas: this.props.folio ? [] : this.lineasDe(this.props.renglones),
            cargando: true,
            guardando: false,
            error: null,
        });
        onWillStart(() => this.cargar());
    }

    get esActualizacion() {
        return Boolean(this.props.folio);
    }

    async cargar() {
        await this.cargarProveedores();
        if (this.esActualizacion) {
            await this.cargarOrden();
        }
        this.state.cargando = false;
    }

    /** Actualizar: datos y material de la orden guardada, con sus renglones de compras. */
    async cargarOrden() {
        try {
            const orden = await this.rpc("/dtm_compras/compras/get_orden", { folio: Number(this.props.folio) });
            this.elegirProveedor(orden.proveedor_id ? String(orden.proveedor_id) : "");
            if (!this.rfcDelCatalogo) {
                this.state.rfc = orden.rfc;
            }
            this.state.fecha = orden.fecha || this.hoy();
            this.state.lineas = orden.lineas.map((l) => ({
                id: siguienteLinea++,
                realizadoIds: l.realizado_ids,
                cantidad: l.cantidad,
                unidad: l.unidad,
                descripcion: l.descripcion,
                valor_unitario: l.valor_unitario,
            }));
        } catch (error) {
            console.error("Error al consultar la orden de compra", error);
            this.state.error = error.data && error.data.message ? error.data.message : "No se pudo cargar la orden de compra.";
        }
    }

    hoy() {
        const d = new Date();
        const dos = (n) => String(n).padStart(2, "0");
        return `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())}`;
    }

    // ------------------------------------------------------------- Proveedor
    async cargarProveedores() {
        try {
            this.state.proveedores = await this.rpc("/dtm_compras/proveedor/get_lista", {});
            // Preselecciona el proveedor de los renglones si está en el catálogo
            const nombre = this.normalizar(this.props.proveedor);
            const proveedor = this.state.proveedores.find((p) => this.normalizar(p.nombre) === nombre);
            if (proveedor) {
                this.elegirProveedor(String(proveedor.id));
            }
        } catch (error) {
            console.error("Error al consultar los proveedores", error);
            this.state.error = "No se pudo cargar el catálogo de proveedores.";
        }
    }

    normalizar(texto) {
        return (texto || "").trim().toLowerCase();
    }

    get proveedor() {
        return this.state.proveedores.find((p) => String(p.id) === this.state.proveedorId) || null;
    }

    // Para el <select>: los templates de OWL no tienen String() ni otras funciones globales
    esProveedorElegido(proveedor) {
        return String(proveedor.id) === this.state.proveedorId;
    }

    // El RFC del catálogo no se edita aquí; sin RFC en el catálogo se captura
    get rfcDelCatalogo() {
        return Boolean(this.proveedor && this.proveedor.rfc);
    }

    elegirProveedor(id) {
        this.state.proveedorId = id;
        const proveedor = this.proveedor;
        this.state.rfc = proveedor ? proveedor.rfc || "" : "";
        this.state.cliente = proveedor ? proveedor.razon_social || proveedor.nombre : "";
    }

    alCambiarRfc(ev) {
        this.state.rfc = ev.target.value.replace(/[\s-]/g, "").toUpperCase();
    }

    get rfcValido() {
        return PATRON_RFC.test(this.state.rfc);
    }

    // ---------------------------------------------------------------- Líneas
    /** Agrupa renglones de realizado por material y precio: un renglón de la orden por grupo. */
    agrupar(renglones) {
        const grupos = new Map();
        for (const r of renglones) {
            const clave = `${r.codigo}|${r.nombre}|${r.unitario}`;
            let grupo = grupos.get(clave);
            if (!grupo) {
                grupo = { clave, codigo: r.codigo, nombre: r.nombre, unitario: r.unitario || 0,
                          cantidad: 0, ids: [], proveedores: new Set(), folios: [] };
                grupos.set(clave, grupo);
            }
            grupo.cantidad += r.cantidad || 0;
            grupo.ids.push(r.id);
            if (r.proveedor) {
                grupo.proveedores.add(r.proveedor);
            }
            grupo.folios.push(`${r.tipo || ""} ${r.folio}`.trim());
        }
        return [...grupos.values()];
    }

    lineaDeGrupo(grupo) {
        return {
            id: siguienteLinea++,
            realizadoIds: grupo.ids,
            codigo: grupo.codigo,
            cantidad: grupo.cantidad,
            unidad: "PZA",
            descripcion: grupo.nombre,
            valor_unitario: grupo.unitario,
        };
    }

    lineasDe(renglones) {
        return this.agrupar(renglones).map((g) => this.lineaDeGrupo(g));
    }

    get idsEnOrden() {
        return new Set(this.state.lineas.flatMap((l) => l.realizadoIds));
    }

    /**
     * Material pendiente de comprar que todavía no está en la orden, separado entre el del
     * proveedor de la orden y el de otros proveedores.
     */
    get disponibles() {
        const usados = this.idsEnOrden;
        const grupos = this.agrupar(this.props.pendientes.filter((r) => !usados.has(r.id)));
        const nombre = this.normalizar(this.proveedor ? this.proveedor.nombre : this.props.proveedor);
        const delProveedor = (g) => nombre && [...g.proveedores].some((p) => this.normalizar(p) === nombre);
        const etiqueta = (g) => {
            const proveedores = [...g.proveedores].join(", ") || "sin proveedor";
            return `${g.codigo} · ${g.nombre} · ${g.cantidad} pza · ${this.formatoMoneda(g.unitario)} · ${proveedores} · ${g.folios.join(", ")}`;
        };
        const conEtiqueta = (lista) => lista.map((g) => ({ ...g, etiqueta: etiqueta(g) }));
        return {
            total: grupos.length,
            delProveedor: conEtiqueta(grupos.filter(delProveedor)),
            otros: conEtiqueta(grupos.filter((g) => !delProveedor(g))),
        };
    }

    agregarDisponible(ev) {
        const clave = ev.target.value;
        ev.target.value = "";
        const usados = this.idsEnOrden;
        const grupo = this.agrupar(this.props.pendientes.filter((r) => !usados.has(r.id)))
            .find((g) => g.clave === clave);
        if (grupo) {
            this.state.lineas.push(this.lineaDeGrupo(grupo));
        }
    }

    quitarLinea(linea) {
        this.state.lineas = this.state.lineas.filter((l) => l.id !== linea.id);
    }

    cambiarNumero(linea, campo, ev) {
        const valor = Number(ev.target.value);
        linea[campo] = Number.isNaN(valor) || valor < 0 ? 0 : valor;
    }

    importe(linea) {
        return (linea.cantidad || 0) * (linea.valor_unitario || 0);
    }

    // Campos vacíos de un renglón (para el borde rojo y para habilitar Guardar)
    vacio(linea, campo) {
        const valor = linea[campo];
        return typeof valor === "number" ? !(valor > 0) : !(valor || "").trim();
    }

    lineaCompleta(linea) {
        return !["cantidad", "unidad", "descripcion", "valor_unitario"].some((c) => this.vacio(linea, c));
    }

    get totales() {
        const subtotal = this.state.lineas.reduce((s, l) => s + this.importe(l), 0);
        const iva = subtotal * TASA_IVA;
        return { subtotal, iva, total: subtotal + iva };
    }

    get faltantes() {
        const faltan = [];
        if (!this.state.proveedorId) faltan.push("proveedor");
        if (!this.rfcValido) faltan.push("RFC válido");
        if (!this.state.fecha) faltan.push("fecha");
        if (!this.state.lineas.length) {
            faltan.push("al menos un renglón");
        } else if (!this.state.lineas.every((l) => this.lineaCompleta(l))) {
            faltan.push("completar los renglones marcados en rojo");
        }
        return faltan;
    }

    async guardar() {
        if (this.faltantes.length || this.state.guardando || this.state.cargando) {
            return;
        }
        this.state.guardando = true;
        this.state.error = null;
        try {
            const datos = {
                proveedor_id: Number(this.state.proveedorId),
                rfc: this.state.rfc,
                fecha: this.state.fecha,
                materiales: this.state.lineas.map((l) => ({
                    cantidad: l.cantidad,
                    unidad: l.unidad,
                    descripcion: l.descripcion,
                    valor_unitario: l.valor_unitario,
                    realizado_ids: l.realizadoIds,
                })),
            };
            const orden = this.esActualizacion
                ? await this.rpc("/dtm_compras/compras/actualizar_orden", { ...datos, folio: Number(this.props.folio) })
                : await this.rpc("/dtm_compras/compras/crear_orden", datos);
            this.props.onSaved(orden);
        } catch (error) {
            console.error("Error al guardar la orden de compra", error);
            this.state.error = error.data && error.data.message ? error.data.message : "No se pudo guardar la orden de compra.";
        } finally {
            this.state.guardando = false;
        }
    }

    formatoMoneda(valor) {
        return (valor || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
    }
}
OrdenCompraModal.template = "dtm_compras.orden_compra_modal";
