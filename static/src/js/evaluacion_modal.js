/** @odoo-module **/

import { Component } from "@odoo/owl";

/**
 * Modal del indicador "Evaluación de proveedores". Se abre desde su botón en Indicadores.
 * Por ahora solo es el render; después se conecta a los datos.
 */
export class EvaluacionModal extends Component {}
EvaluacionModal.template = "dtm_compras.evaluacion_modal";
