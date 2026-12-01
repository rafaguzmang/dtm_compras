/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";

// Color de cada status: reutiliza las pills de Cotizaciones (comprascot-st-*)
const CLASE_STATUS = {
    "Entregado": "comprascot-st-aprobado",
    "En almacén": "comprascot-st-listo",
    "Comprado": "comprascot-st-listo",
    "En camino": "comprascot-st-parc",
    "En cotización": "comprascot-st-pend",
    "En revisión": "comprascot-st-sin",
};

/**
 * Modal de seguimiento: status de todos los materiales de las OT y NPI que tienen al menos un
 * material en cotización, agrupados por cliente. Reemplaza la vista "Seguimiento" del menú.
 * Se renderiza dentro de ".comprascot" y reutiliza sus clases base; lo propio lleva el
 * prefijo "comprasseg-".
 */
export class SeguimientoModal extends Component {
    setup() {
        this.state = useState({
            clientes: [],
            cargando: true,
            error: null,
            busqueda: "",
        });
        onWillStart(() => this.cargarSeguimiento());
    }

    async cargarSeguimiento() {
        this.state.cargando = true;
        this.state.error = null;
        try {
            const response = await fetch("/dtm_compras/seguimiento/get_data", { method: "GET" });
            if (!response.ok) {
                throw new Error(`Error ${response.status} al consultar el seguimiento`);
            }
            this.state.clientes = await response.json();
        } catch (error) {
            console.error(error);
            this.state.error = error.message;
        } finally {
            this.state.cargando = false;
        }
    }

    // Filtra por cliente, folio (con o sin tipo: "OT 123", "123") o producto
    get clientesFiltrados() {
        const texto = this.state.busqueda.trim().toLowerCase();
        if (!texto) {
            return this.state.clientes;
        }
        const resultado = [];
        for (const cliente of this.state.clientes) {
            if (cliente.cliente.toLowerCase().includes(texto)) {
                resultado.push(cliente);
                continue;
            }
            const ordenes = cliente.ordenes.filter((o) =>
                `${o.tipo} ${o.folio}`.toLowerCase().includes(texto) ||
                (o.producto || "").toLowerCase().includes(texto)
            );
            if (ordenes.length) {
                resultado.push({ ...cliente, ordenes });
            }
        }
        return resultado;
    }

    get totalOrdenes() {
        return this.state.clientes.reduce((suma, c) => suma + c.ordenes.length, 0);
    }

    claseStatus(status) {
        return CLASE_STATUS[status] || "";
    }

    claseFolio(tipo) {
        return ["OT", "NPI"].includes(tipo) ? `comprascot-fol--${tipo}` : "";
    }

    formatoMoneda(valor) {
        return (valor || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
    }
}
SeguimientoModal.template = "dtm_compras.seguimiento_modal";
SeguimientoModal.props = { onClose: Function };
