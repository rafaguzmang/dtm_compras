from odoo import models, fields, api

FORMAS_PAGO = [('credito', 'Crédito'), ('contado', 'Contado')]


class DtmComprasComparacion(models.Model):
    """Comparativo de las cotizaciones de proveedores por orden y material. Se llena desde el
    popup de proveedores de la vista OWL (/dtm_compras/material/guardar_cotizaciones); la llave
    es (orden_trabajo, material)."""
    _name = 'dtm.compras.comparacion'
    _description = 'Modelo para sacar los indicadores de compras'

    orden_trabajo = fields.Integer(string='Orden', required=True)
    tipo_orden = fields.Char(string='OT/NPI')
    material = fields.Char(string='Material')
    cantidad = fields.Integer(string='Cantidad')
    proveedor1 = fields.Char(string='Proveedor')
    precio1 = fields.Float(string='Precio')
    fecha_entrega1 = fields.Date(string='Fecha')
    forma_pago1 = fields.Selection(FORMAS_PAGO, string='Forma de pago')
    costo_envio1 = fields.Float(string='Costo de envío')
    proveedor2 = fields.Char(string='Proveedor')
    precio2 = fields.Float(string='Precio')
    fecha_entrega2 = fields.Date(string='Fecha')
    forma_pago2 = fields.Selection(FORMAS_PAGO, string='Forma de pago')
    costo_envio2 = fields.Float(string='Costo de envío')
    proveedor3 = fields.Char(string='Proveedor')
    precio3 = fields.Float(string='Precio')
    fecha_entrega3 = fields.Date(string='Fecha')
    forma_pago3 = fields.Selection(FORMAS_PAGO, string='Forma de pago')
    costo_envio3 = fields.Float(string='Costo de envío')
    precio_compra = fields.Float(string='Precio de compra')
    diferencia = fields.Float(string='Diferencia')
    fecha_entrega = fields.Date(string='Fecha de entrega')
    fecha_compra = fields.Date(string='Fecha de compra')
    # Las llaves de un Selection deben ser texto: con True/False Odoo no puede cargar el módulo
    comprado = fields.Selection([('comprado', 'Comprado'), ('cancelado', 'Cancelado')], string='Comprado', default='cancelado')
