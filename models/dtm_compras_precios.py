from odoo import fields,api,models

class Precios(models.Model):
    _name = 'dtm.compras.precios'
    _description = 'Registro de precios de los materiales'
    _rec_name = 'nombre'
    _order = 'codigo'

    codigo = fields.Integer(string='Código', readonly=True)
    tipo_material = fields.Char(string='Tipo')
    nombre = fields.Char(string='Nombre', readonly=True)
    precio = fields.Float(string='Mostrador', readonly=True)
    mayoreo = fields.Float(string='Mayoreo', readonly=True)



    def get_view(self, view_id=None, view_type='form', **options):
        res = super(Precios, self).get_view(view_id, view_type, **options)
        self._actualizar_desde_catalogos()
        return res

    def _actualizar_desde_catalogos(self):
        """Actualiza nombre, precios y tipo con los catálogos de materiales: dtm.materiales
        (indirecto, trae mostrador/mayoreo) y dtm.diseno.almacen (directo). Lo usan la vista tree
        y el modal de precios de la vista OWL de cotizaciones."""
        for item in self.search([]):
            get_data = self.env['dtm.materiales'].search([('id','=',item.codigo)],limit=1)
            get_inv = self.env['dtm.diseno.almacen'].search([('id','=',item.codigo)],limit=1)
            if get_data.nombre and get_data.nombre in item.nombre:
                item.write({'nombre':f"{get_data.nombre} {get_data.medida}",'precio':get_data.mostrador,'mayoreo':get_data.mayoreo,'tipo_material':'Indirecto'})
            if get_inv.nombre and get_inv.nombre in item.nombre:
                item.write({'nombre': f"{get_inv.nombre} {get_inv.medida}" ,'tipo_material':'Directo'})
