/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

// Compras cotiza cada material con tres proveedores distintos
export const NUM_COTIZACIONES = 3;

/**
 * Popup para capturar las cotizaciones de proveedores de un material. Solo una puede ir
 * seleccionada: esa llena proveedor, mostrador, mayoreo y P. unitario al guardar. Al guardar
 * también se crea/actualiza dtm.compras.comparacion por orden y material.
 * Se abre encima del modal del material, dentro de ".comprascot"; lo propio lleva el prefijo
 * "comprasprov-".
 */
export class ProveedoresModal extends Component {
    setup() {
        this.rpc = useService("rpc");
        const guardadas = this.props.material.cotizaciones || [];
        const renglones = [];
        for (let i = 0; i < Math.max(NUM_COTIZACIONES, guardadas.length); i++) {
            const c = guardadas[i];
            renglones.push({
                clave: i,
                proveedorId: c ? String(c.proveedor_id) : "",
                precio: c && c.precio ? String(c.precio) : "",
                fechaEntrega: (c && c.fecha_entrega) || "",
                formaPago: (c && c.forma_pago) || "",
                costoEnvio: c && c.costo_envio ? String(c.costo_envio) : "",
                seleccionado: Boolean(c && c.seleccionado),
            });
        }
        this.state = useState({ renglones, guardando: false, error: null });
        this.minimo = NUM_COTIZACIONES;
    }

    // Un proveedor ya elegido en otro renglón no se puede repetir
    ocupado(proveedorId, renglon) {
        return this.state.renglones.some((r) => r !== renglon && r.proveedorId === String(proveedorId));
    }

    completo(renglon) {
        return Boolean(renglon.proveedorId) && Number(renglon.precio) > 0;
    }

    // Checkbox exclusivo: marcar uno desmarca los demás; se puede dejar ninguno
    seleccionar(renglon, ev) {
        const marcado = ev.target.checked;
        for (const r of this.state.renglones) {
            r.seleccionado = marcado && r === renglon;
        }
    }

    // Un renglón incompleto (sin proveedor o sin precio) nunca cuenta como seleccionado
    elegido(renglon) {
        return renglon.seleccionado && this.completo(renglon);
    }

    get capturadas() {
        return this.state.renglones.filter((r) => this.completo(r)).length;
    }

    async guardar() {
        const invalido = (valor) => valor !== "" && (Number.isNaN(Number(valor)) || Number(valor) < 0);
        if (this.state.renglones.some((r) => invalido(r.precio) || invalido(r.costoEnvio))) {
            this.state.error = "Escribe precios y costos de envío válidos.";
            return;
        }
        this.state.guardando = true;
        this.state.error = null;
        try {
            const actualizado = await this.rpc("/dtm_compras/material/guardar_cotizaciones", {
                material_id: this.props.material.id,
                cotizaciones: this.state.renglones
                    .filter((r) => r.proveedorId)
                    .map((r) => ({
                        proveedor_id: Number(r.proveedorId),
                        precio: r.precio === "" ? 0 : Number(r.precio),
                        fecha_entrega: r.fechaEntrega || false,
                        forma_pago: r.formaPago || false,
                        costo_envio: r.costoEnvio === "" ? 0 : Number(r.costoEnvio),
                        seleccionado: this.elegido(r),
                    })),
            });
            this.props.onSaved(actualizado);
        } catch (error) {
            console.error("Error al guardar las cotizaciones", error);
            this.state.error = error.data && error.data.message ? error.data.message : "No se pudieron guardar las cotizaciones.";
        } finally {
            this.state.guardando = false;
        }
    }
}
ProveedoresModal.template = "dtm_compras.proveedores_modal";
ProveedoresModal.props = {
    material: Object,
    proveedores: Array,
    onSaved: Function,
    onClose: Function,
};
