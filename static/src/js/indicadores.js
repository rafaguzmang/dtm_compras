/** @odoo-module **/

import { Component, useState, useExternalListener } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { AhorroModal } from "@dtm_compras/js/ahorro_modal";
import { EntregasModal } from "@dtm_compras/js/entregas_modal";
import { EvaluacionModal } from "@dtm_compras/js/evaluacion_modal";

export class Indicadores extends Component {
    setup() {
        // Modal abierto: "" (ninguno), "ahorro", "entregas" o "evaluacion"
        this.state = useState({ modal: "" });

        this.indicadores = [
            {
                clave: "ahorro",
                icono: "fa-line-chart",
                titulo: "Ahorro sobre costo inicial",
                meta: "Meta: 10% al cierre del proyecto",
            },
            {
                clave: "entregas",
                icono: "fa-truck",
                titulo: "Entrega de material a OT",
                meta: "Meta: máximo 2 días",
            },
            {
                clave: "evaluacion",
                icono: "fa-star-half-o",
                titulo: "Evaluación de proveedores",
                meta: "Calificación por proveedor",
            },
        ];

        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape") {
                this.cerrar();
            }
        });
    }

    abrir(clave) {
        this.state.modal = clave;
    }

    cerrar() {
        this.state.modal = "";
    }
}
Indicadores.template = "dtm_compras.indicadores";
Indicadores.components = { AhorroModal, EntregasModal, EvaluacionModal };

registry.category("actions").add("dtm_compras.indicadores", Indicadores);
