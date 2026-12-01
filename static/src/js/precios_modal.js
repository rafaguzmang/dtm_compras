/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";

/**
 * Modal de solo lectura con la tabla de precios (dtm.compras.precios).
 * Se abre desde el botón "Precios" de Cotizaciones y reemplaza el menú "Tabla de Precios".
 * Se renderiza dentro de ".comprascot", así que reutiliza sus variables y clases base
 * (overlay, modal, input, botones); lo propio del modal lleva el prefijo "comprasprec-".
 */
export class PreciosModal extends Component {
    setup() {
        this.state = useState({
            precios: [],
            cargando: true,
            error: null,
            busqueda: "",
            tipo: "", // "" = todos, "Directo" o "Indirecto"
        });
        onWillStart(() => this.cargarPrecios());
    }

    async cargarPrecios() {
        this.state.cargando = true;
        this.state.error = null;
        try {
            const response = await fetch("/dtm_compras/precios/get_data", { method: "GET" });
            if (!response.ok) {
                throw new Error(`Error ${response.status} al consultar los precios`);
            }
            this.state.precios = await response.json();
        } catch (error) {
            console.error(error);
            this.state.error = error.message;
        } finally {
            this.state.cargando = false;
        }
    }

    // Busca por código exacto o por texto dentro del nombre
    get preciosFiltrados() {
        const texto = this.state.busqueda.trim().toLowerCase();
        return this.state.precios.filter((p) => {
            if (this.state.tipo && p.tipo_material !== this.state.tipo) {
                return false;
            }
            return !texto || String(p.codigo) === texto || p.nombre.toLowerCase().includes(texto);
        });
    }

    claseTipo(tipo) {
        return ["Directo", "Indirecto"].includes(tipo) ? `comprasprec-tipo--${tipo}` : "";
    }

    formatoMoneda(valor) {
        return (valor || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
    }
}
PreciosModal.template = "dtm_compras.precios_modal";
PreciosModal.props = { onClose: Function };
