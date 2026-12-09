/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

// Meta del indicador: % de ahorro sobre el costo inicial
export const META_AHORRO = 10;

/**
 * Modal del indicador "Ahorro sobre costo inicial". Se abre desde su botón en Indicadores y
 * pide los datos al abrirse (el componente se monta con el clic).
 * Muestra la lista de órdenes del mes; al hacer clic en una fila cambia al detalle de esa
 * orden con todo su material (botón "Volver" para regresar a la lista).
 * Los botones de mes (enero al mes actual del año en curso) cambian el mes consultado;
 * al abrir siempre se muestra el mes actual.
 */
export class AhorroModal extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.meta = META_AHORRO;
        const mesActual = new Date().getMonth() + 1;
        this.meses = Array.from({ length: mesActual }, (_, i) => {
            const nombre = new Date(2000, i, 1).toLocaleString("es-MX", { month: "long" });
            return { numero: i + 1, nombre: nombre.charAt(0).toUpperCase() + nombre.slice(1) };
        });
        this.state = useState({
            mes: mesActual,
            ordenes: [],
            cargando: true,
            error: null,
            seleccionada: null, // orden abierta en el detalle (null = lista)
        });
        onWillStart(() => this.cargarDatos());
    }

    async cargarDatos() {
        this.state.cargando = true;
        this.state.error = null;
        try {
            this.state.ordenes = await this.rpc("/dtm_compras/indicadores/ahorro", { mes: this.state.mes });
        } catch (error) {
            console.error("Error al consultar el indicador de ahorro", error);
            this.state.error = "No se pudo consultar el indicador de ahorro.";
        } finally {
            this.state.cargando = false;
        }
    }

    seleccionarMes(mes) {
        if (mes === this.state.mes || this.state.cargando) {
            return;
        }
        this.state.mes = mes;
        this.state.seleccionada = null;
        this.cargarDatos();
    }

    get nombreMes() {
        const mes = this.meses.find((m) => m.numero === this.state.mes);
        return mes ? mes.nombre.toLowerCase() : "";
    }

    abrirOrden(orden) {
        this.state.seleccionada = orden;
    }

    volver() {
        this.state.seleccionada = null;
    }

    clasePct(pct) {
        if (pct === null) {
            return "";
        }
        return pct >= this.meta ? "comprasaho-pct--ok" : "comprasaho-pct--bajo";
    }

    formatoPct(pct) {
        return pct === null ? "—" : `${pct.toFixed(1)}%`;
    }

    // Precios en 0 = sin cotización / sin compra
    formatoMoneda(valor) {
        return valor ? valor.toLocaleString("es-MX", { style: "currency", currency: "MXN" }) : "—";
    }
}
AhorroModal.template = "dtm_compras.ahorro_modal";
