/** @odoo-module **/

import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

/**
 * Modal de solo consulta con lo ya comprado (dtm.compras.realizado con listo_btn). Se abre
 * desde el botón "Comprados" de cada tabla de la vista de Compras: la de OT/NPI trae todo lo
 * que no es requisición (props.requi = false) y la de requisiciones solo las Requi. La búsqueda se hace en el servidor y
 * trae los renglones más recientes primero, con un tope (ver LIMITE_COMPRADOS en
 * controllers/compras.py).
 */
export class CompradosModal extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.state = useState({
            busqueda: "",
            estado: "pendiente", // "pendiente" = sin recibir, "recibido" o "" = todos
            renglones: [],
            total: 0,
            limite: 0,
            cargando: true,
            error: null,
        });
        this.estados = [
            { clave: "pendiente", etiqueta: "Sin recibir" },
            { clave: "recibido", etiqueta: "Recibidos" },
            { clave: "", etiqueta: "Todos" },
        ];
        this.temporizador = null;
        this.consulta = 0; // descarta respuestas de búsquedas anteriores
        onWillStart(() => this.cargar());
        onWillUnmount(() => clearTimeout(this.temporizador));
    }

    async cargar() {
        const consulta = ++this.consulta;
        this.state.cargando = true;
        this.state.error = null;
        try {
            const datos = await this.rpc("/dtm_compras/compras/get_comprados", {
                busqueda: this.state.busqueda,
                estado: this.state.estado,
                requi: this.props.requi,
            });
            if (consulta === this.consulta) {
                this.state.renglones = datos.renglones;
                this.state.total = datos.total;
                this.state.limite = datos.limite;
            }
        } catch (error) {
            console.error("Error al consultar lo comprado", error);
            if (consulta === this.consulta) {
                this.state.error = "No se pudo consultar lo comprado.";
            }
        } finally {
            if (consulta === this.consulta) {
                this.state.cargando = false;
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

    claseFolio(tipo) {
        return ["OT", "NPI", "Requi"].includes(tipo) ? `comprasrea-fol--${tipo}` : "";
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
}
CompradosModal.template = "dtm_compras.comprados_modal";
