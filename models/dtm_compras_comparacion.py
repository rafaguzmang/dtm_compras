import base64
import re

from num2words import num2words

from odoo import models, fields, api
from odoo.exceptions import ValidationError
from odoo.tools import file_open

# RFC de persona moral (12) o física (13): 3-4 letras, fecha AAMMDD y homoclave de 3
PATRON_RFC = re.compile(r'^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$')


def limpiar_rfc(rfc):
    """RFC en mayúsculas y sin espacios ni guiones."""
    return re.sub(r'[\s-]', '', rfc or '').upper()


def validar_rfc(rfc):
    """Regresa el RFC limpio o lanza ValidationError si no tiene el formato del SAT."""
    rfc = limpiar_rfc(rfc)
    if not PATRON_RFC.match(rfc):
        raise ValidationError(f'El RFC "{rfc}" no es válido: deben ser 12 o 13 caracteres (p. ej. ABC010203XY1).')
    return rfc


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


# Tasa de IVA de las órdenes de compra
TASA_IVA = 0.16

# Formato impreso de la orden de compra (reports/orden_compra_formato.xml)
MESES_CORTOS = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
LOGO_IMPRESION = 'dtm_compras/static/src/img/dtm.png'

ESTADOS_ORDEN = [
    ('pendiente', 'Pendiente'),
    ('parcial', 'Entrega parcial'),
    ('entregada', 'Entregada'),
    ('cancelada', 'Cancelada'),
]
ESTADOS_MATERIAL = [
    ('pendiente', 'Pendiente'),
    ('parcial', 'Parcial'),
    ('entregado', 'Entregado'),
    ('cancelado', 'Cancelado'),
]


class Ordenes(models.Model):
    """Orden de compra. El folio es un consecutivo que sale de la secuencia
    'dtm.compras.ordenes' (data/dtm_compras_ordenes_data.xml) al crear la orden.
    Subtotal, IVA y total se calculan con el material de la orden."""
    _name = 'dtm.compras.ordenes'
    _description = 'Órdenes de compra'
    _rec_name = 'folio'
    _order = 'folio desc'

    folio = fields.Integer(string='Folio', readonly=True, copy=False, index=True)
    fecha = fields.Date(string='Fecha', default=fields.Date.context_today)
    proveedor_id = fields.Many2one('dtm.compras.proveedores', string='Proveedor', readonly=True)
    cliente = fields.Char(string='Cliente')
    rfc = fields.Char(string='RFC')
    material_ids = fields.One2many('dtm.compras.orden.material', 'orden_id', string='Material')
    cancelada = fields.Boolean(string='Cancelada', readonly=True, copy=False)
    estado = fields.Selection(ESTADOS_ORDEN, string='Estado', compute='_compute_estado', store=True)
    subtotal = fields.Float(string='Subtotal', compute='_compute_totales', store=True)
    iva = fields.Float(string='IVA', compute='_compute_totales', store=True)
    total = fields.Float(string='Total', compute='_compute_totales', store=True)

    _sql_constraints = [
        ('folio_unico', 'unique(folio)', 'Ya existe una orden de compra con ese folio.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('rfc'):
                vals['rfc'] = limpiar_rfc(vals['rfc'])
        Secuencia = self.env['ir.sequence'].sudo()
        for vals in vals_list:
            if not vals.get('folio'):
                # next_by_code regresa False si no hay secuencia para la empresa del usuario:
                # sin esta revisión int(False) daría folio 0
                folio = Secuencia.next_by_code('dtm.compras.ordenes')
                if not folio:
                    raise ValidationError('No se encontró la secuencia del folio de órdenes de compra '
                                          '(dtm.compras.ordenes); avisa al administrador.')
                vals['folio'] = int(folio)
        return super().create(vals_list)

    @api.depends('cancelada', 'material_ids.estado')
    def _compute_estado(self):
        """Estado de la orden a partir del de su material. Cancelar la orden completa gana."""
        for orden in self:
            estados = set(orden.material_ids.mapped('estado'))
            if orden.cancelada or (estados and estados == {'cancelado'}):
                orden.estado = 'cancelada'
            elif estados and estados <= {'entregado', 'cancelado'}:
                orden.estado = 'entregada'
            elif estados & {'entregado', 'parcial'}:
                orden.estado = 'parcial'
            else:
                orden.estado = 'pendiente'

    def action_entregar_todo(self):
        """Todo el material que no está cancelado llegó completo."""
        for orden in self:
            orden.material_ids.filtered(lambda m: m.estado != 'cancelado').action_entregado()

    def action_cancelar(self):
        """Cancela la orden: el material pendiente o parcial queda cancelado; lo entregado se queda."""
        for orden in self:
            orden.material_ids.filtered(lambda m: m.estado in ('pendiente', 'parcial')).write({'estado': 'cancelado'})
            orden.cancelada = True

    def action_reabrir(self):
        """Quita la cancelación de la orden; su material cancelado se marca pendiente otra vez."""
        for orden in self:
            orden.cancelada = False
            orden.material_ids.filtered(lambda m: m.estado == 'cancelado').action_pendiente()

    @api.depends('material_ids.importe')
    def _compute_totales(self):
        for orden in self:
            subtotal = sum(orden.material_ids.mapped('importe'))
            orden.subtotal = subtotal
            orden.iva = subtotal * TASA_IVA
            orden.total = subtotal + orden.iva

    # ------------------------------------------------------------ Impresión
    def _fecha_impresion(self):
        """Fecha de la orden como en el formato: 30/Dic/2024."""
        self.ensure_one()
        f = self.fecha
        return f"{f.day:02d}/{MESES_CORTOS[f.month - 1]}/{f.year}" if f else ''

    def _importe_letra(self):
        """Total con letra como en el formato: mil trescientos noventa y siete Pesos 80/100 M.N."""
        self.ensure_one()
        centavos_totales = round(self.total * 100)
        pesos, centavos = divmod(centavos_totales, 100)
        return f"{num2words(pesos, lang='es')} Pesos {centavos:02d}/100 M.N."

    @staticmethod
    def _numero(valor, decimales=2):
        """Número con separador de miles: 1,205.00."""
        return f"{valor or 0:,.{decimales}f}"

    @staticmethod
    def _cantidad(valor):
        """Cantidad sin ceros de más: 5, 2.5, 0.75."""
        return f"{valor or 0:,.2f}".rstrip('0').rstrip('.')

    @staticmethod
    def _logo_impresion():
        """Logo del módulo incrustado (data URI): wkhtmltopdf no tiene que pedirlo por HTTP."""
        with file_open(LOGO_IMPRESION, 'rb') as logo:
            return 'data:image/png;base64,' + base64.b64encode(logo.read()).decode()


class OrdenMaterial(models.Model):
    """Material que se pide en una orden de compra (dtm.compras.ordenes)."""
    _name = 'dtm.compras.orden.material'
    _description = 'Material de una orden de compra'
    _order = 'orden_id, id'

    orden_id = fields.Many2one('dtm.compras.ordenes', string='Orden', required=True, ondelete='cascade', index=True)
    cantidad = fields.Float(string='Cantidad')
    unidad = fields.Char(string='Unidad')
    descripcion = fields.Char(string='Descripción')
    valor_unitario = fields.Float(string='Valor unit.')
    importe = fields.Float(string='Importe', compute='_compute_importe', store=True)
    estado = fields.Selection(ESTADOS_MATERIAL, string='Estado', default='pendiente', required=True, readonly=True)
    cantidad_entregada = fields.Float(string='Entregado', readonly=True)
    fecha_entrega = fields.Date(string='Fecha de entrega', readonly=True)
    # Renglones de compras (dtm.compras.realizado) que surte este material: con ellos la vista
    # Compras vuelve a armar la orden para actualizarla
    realizado_ids = fields.Many2many('dtm.compras.realizado', string='Renglones de compras', readonly=True)

    @api.depends('cantidad', 'valor_unitario')
    def _compute_importe(self):
        for material in self:
            material.importe = material.cantidad * material.valor_unitario

    def action_entregado(self):
        for material in self:
            material.write({
                'estado': 'entregado',
                'cantidad_entregada': material.cantidad,
                'fecha_entrega': fields.Date.context_today(self),
            })

    def action_parcial(self):
        """Abre la ventana para capturar cuánto llegó."""
        self.ensure_one()
        return {
            'name': 'Entrega parcial',
            'type': 'ir.actions.act_window',
            'res_model': 'dtm.compras.orden.parcial.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_material_id': self.id},
        }

    def action_cancelar(self):
        self.write({'estado': 'cancelado'})

    def action_pendiente(self):
        """Deshace entregado, parcial o cancelado."""
        self.write({'estado': 'pendiente', 'cantidad_entregada': 0, 'fecha_entrega': False})


class OrdenParcialWizard(models.TransientModel):
    """Captura la cantidad entregada de un material de una orden de compra."""
    _name = 'dtm.compras.orden.parcial.wizard'
    _description = 'Entrega parcial de material de una orden de compra'

    material_id = fields.Many2one('dtm.compras.orden.material', required=True, readonly=True)
    descripcion = fields.Char(related='material_id.descripcion')
    cantidad = fields.Float(related='material_id.cantidad', string='Cantidad pedida')
    unidad = fields.Char(related='material_id.unidad')
    cantidad_entregada = fields.Float(string='Cantidad entregada', required=True)
    fecha_entrega = fields.Date(string='Fecha de entrega', required=True, default=fields.Date.context_today)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        material = self.env['dtm.compras.orden.material'].browse(res.get('material_id'))
        if material.exists() and 'cantidad_entregada' in fields_list:
            res['cantidad_entregada'] = material.cantidad_entregada
        return res

    def action_confirmar(self):
        self.ensure_one()
        if self.cantidad_entregada <= 0:
            raise ValidationError('La cantidad entregada debe ser mayor a cero.')
        if self.cantidad_entregada > self.cantidad:
            raise ValidationError('La cantidad entregada no puede ser mayor a la pedida.')
        completa = self.cantidad_entregada == self.cantidad
        self.material_id.write({
            'estado': 'entregado' if completa else 'parcial',
            'cantidad_entregada': self.cantidad_entregada,
            'fecha_entrega': self.fecha_entrega,
        })
        return {'type': 'ir.actions.act_window_close'}

class Proveedores(models.Model):
    """Catálogo de distribuidores: alta, modificación y baja. El nombre es como se le conoce
    (p. ej. "Cominox") y la razón social es la legal (p. ej. "Herinox S.A. de C.V.")."""
    _name = 'dtm.compras.proveedores'
    _description = 'Catálogo de proveedores'
    _rec_name = 'nombre'
    _order = 'nombre'

    nombre = fields.Char(string='Nombre', required=True)
    razon_social = fields.Char(string='Razón social')
    rfc = fields.Char(string='RFC')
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
        if vals.get('rfc'):
            vals['rfc'] = limpiar_rfc(vals['rfc'])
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

    @api.constrains('rfc')
    def _check_rfc(self):
        for proveedor in self.filtered('rfc'):
            validar_rfc(proveedor.rfc)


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
