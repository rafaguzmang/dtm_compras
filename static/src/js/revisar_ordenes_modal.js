/** @odoo-module **/

import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

/**
 * Historial de órdenes de compra (dtm.compras.ordenes), las más recientes primero y por
 * páginas (ver LIMITE_ORDENES en controllers/compras.py). Se abre desde "Revisar órdenes" del
 * formato de nueva orden. Cada orden se despliega para ver su material. Solo las creadas hoy
 * (activas, sin entregas y sin material comprado) se pueden actualizar: el servidor decide
 * cuáles con `editable` y explica el motivo de las demás.
 *
 * props.onClose: regresa al formato de nueva orden.
 * props.onActualizar(folio): abre la orden en el formato para actualizarla.
 */
export class RevisarOrdenesModal extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.state = useState({
            busqueda: "",
            estado: "",
            ordenes: [],
            total: 0,
            abiertas: {}, // folio → true si su material está desplegado
            cargando: true,
            cargandoMas: false,
            error: null,
        });
        this.estados = [
            { clave: "", etiqueta: "Todas" },
            { clave: "pendiente", etiqueta: "Pendientes" },
            { clave: "parcial", etiqueta: "Entrega parcial" },
            { clave: "entregada", etiqueta: "Entregadas" },
            { clave: "cancelada", etiqueta: "Canceladas" },
        ];
        this.temporizador = null;
        this.consulta = 0; // descarta respuestas de búsquedas anteriores
        onWillStart(() => this.cargar());
        onWillUnmount(() => clearTimeout(this.temporizador));
    }

    /** Con mas = true agrega la siguiente página; si no, vuelve a empezar. */
    async cargar(mas = false) {
        const consulta = ++this.consulta;
        this.state[mas ? "cargandoMas" : "cargando"] = true;
        this.state.error = null;
        try {
            const datos = await this.rpc("/dtm_compras/compras/get_ordenes", {
                busqueda: this.state.busqueda,
                estado: this.state.estado,
                offset: mas ? this.state.ordenes.length : 0,
            });
            if (consulta === this.consulta) {
                this.state.ordenes = mas ? [...this.state.ordenes, ...datos.ordenes] : datos.ordenes;
                this.state.total = datos.total;
            }
        } catch (error) {
            console.error("Error al consultar las órdenes de compra", error);
            if (consulta === this.consulta) {
                this.state.error = "No se pudieron consultar las órdenes de compra.";
            }
        } finally {
            if (consulta === this.consulta) {
                this.state.cargando = false;
                this.state.cargandoMas = false;
            }
        }
    }

    // Busca al dejar de escribir
    alEscribir(ev) {
        this.state.busqueda = ev.target.value;
        clearTimeout(this.temporizador);
        this.temporizador = setTimeout(() => this.cargar(), 350);
    }

    elegirEstado(clave) {
        if (clave !== this.state.estado) {
            this.state.estado = clave;
            this.cargar();
        }
    }

    alternar(orden) {
        this.state.abiertas[orden.folio] = !this.state.abiertas[orden.folio];
    }

    /** PDF de la orden (reports/orden_compra_formato.xml) en otra pestaña. */
    imprimir(orden) {
        window.open(`/report/pdf/dtm_compras.orden_compra_template/${orden.id}`, "_blank");
    }

    get hayMas() {
        return this.state.ordenes.length < this.state.total;
    }

    clasePill(estado) {
        return {
            pendiente: "comprasrea-pill--espera",
            parcial: "comprasrea-pill--espera",
            entregada: "comprasrea-pill--ok",
            entregado: "comprasrea-pill--ok",
            cancelada: "comprasrea-pill--cancelado",
            cancelado: "comprasrea-pill--cancelado",
        }[estado] || "";
    }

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

    formatoHora(valor) {
        return valor ? valor.slice(11, 16) : "";
    }
}
RevisarOrdenesModal.template = "dtm_compras.revisar_ordenes_modal";
