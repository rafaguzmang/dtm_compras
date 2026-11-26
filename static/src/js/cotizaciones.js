/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";

export class Cotizaciones extends Component {
    setup() {
        this.state = useState({});
    }
}
Cotizaciones.template = "dtm_compras.cotizaciones";

registry.category("actions").add("dtm_compras.cotizaciones", Cotizaciones);
