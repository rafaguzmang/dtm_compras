from odoo import models, fields, api
from odoo.exceptions import ValidationError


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
    proveedor2 = fields.Char(string='Proveedor')
    precio2 = fields.Float(string='Precio')
    fecha_entrega2 = fields.Date(string='Fecha')
    proveedor3 = fields.Char(string='Proveedor')
    precio3 = fields.Float(string='Precio')
    fecha_entrega3 = fields.Date(string='Fecha')
    precio_compra = fields.Float(string='Precio de compra')  # el de la cotización seleccionada
    diferencia = fields.Float(string='Diferencia')
    fecha_entrega = fields.Date(string='Fecha de entrega')
    fecha_compra = fields.Date(string='Fecha de compra')
    # Las llaves de un Selection deben ser texto: con True/False Odoo no puede cargar el módulo
    comprado = fields.Selection([('comprado', 'Comprado'), ('cancelado', 'Cancelado')], string='Comprado', default='cancelado')
    entrega_atiempo = fields.Selection([('si', 'Sí'), ('no', 'No')], string='Entrega a tiempo')

class Proveedores(models.Model):
    """Catálogo de distribuidores: alta, modificación y baja. El nombre es como se le conoce
    (p. ej. "Cominox") y la razón social es la legal (p. ej. "Herinox S.A. de C.V.")."""
    _name = 'dtm.compras.proveedores'
    _description = 'Catálogo de proveedores'
    _rec_name = 'nombre'
    _order = 'nombre'

    nombre = fields.Char(string='Nombre', required=True)
    razon_social = fields.Char(string='Razón social')
    # Char y no Integer: un teléfono puede tener ceros a la izquierda, lada, extensión o pasar de 2^31
    telefono = fields.Char(string='Teléfono')
    correo = fields.Char(string='Correo')

    def init(self):
        # Nombre único sin importar mayúsculas ni espacios: evita COMINOX / Cominox / " cominox"
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS dtm_compras_proveedores_nombre_unico
            ON dtm_compras_proveedores (lower(trim(nombre)))
        """)

    @staticmethod
    def _limpiar(vals):
        if vals.get('nombre'):
            vals['nombre'] = ' '.join(vals['nombre'].split())  # quita espacios sobrantes
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._limpiar(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._limpiar(vals))

    @api.constrains('nombre')
    def _check_nombre_unico(self):
        # Mensaje claro antes de que truene el índice único
        for proveedor in self:
            # =ilike compara sin mayúsculas; se escapan % y _ para que no actúen como comodines
            patron = proveedor.nombre.replace('\\', '\\\\').replace('%', r'\%').replace('_', r'\_')
            otro = self.search([('id', '!=', proveedor.id), ('nombre', '=ilike', patron)], limit=1)
            if otro:
                raise ValidationError(f'Ya existe el proveedor "{otro.nombre}".')


class ProveedoresIndicadores(models.Model):
    """Indicadores de evaluación de proveedores (la antigua clase Proveedores, sin cambios)."""
    _name = 'dtm.compras.proveedores.indicadores'
    _description = 'Indicadores de evaluación de proveedores'

    razon_social = fields.Char(string='Razón social', required=True)
    nombre_comercial = fields.Char(string='Nombre comercial')
    estatus = fields.Selection([('activo', 'Activo'), ('inactivo', 'Inactivo')], string='Estatus', default='activo')
    telefono = fields.Integer(string='Teléfono')
    fecha_evaluacion = fields.Date(string='Fecha de evaluación')
    evaluacion_actual = fields.Float(string='Evaluación actual')
    evaluacion_anterior = fields.Float(string='Evaluación anterior')
    promedio = fields.Float(string='Promedio')
    clasificacion = fields.Selection([('excelente', 'Excelente'), ('satisfactorio', 'Satisfactorio'), ('insatisfactorio', 'Insatisfactorio')], string='Clasificación')
    fecha_proxima_evaluacion = fields.Date(string='Fecha de próxima evaluación')
    observaciones = fields.Text(string='Observaciones')
