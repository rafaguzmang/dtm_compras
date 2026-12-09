/** @odoo-module **/

import { Component } from "@odoo/owl";

/**
 * Modal del indicador "Entrega de material a OT". Se abre desde su botón en Indicadores.
 * Por ahora solo es el render; después se conecta a los datos.
 */
export class EntregasModal extends Component {}
EntregasModal.template = "dtm_compras.entregas_modal";
