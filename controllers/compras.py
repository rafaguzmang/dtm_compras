from odoo import fields, http
from odoo.exceptions import AccessError, ValidationError
from odoo.http import request

from .controller import clientes_por_folio, dato_de
from ..models.dtm_compras_comparacion import validar_rfc

# Lo que compras tiene pendiente: igual que el filtro "Para Comprar" de la vista tree
DOMINIO_PENDIENTE = [('listo_btn', '=', False), ('comprado', '=', False)]

# Consulta de comprados: máximo de renglones por búsqueda (los más recientes primero)
LIMITE_COMPRADOS = 200

# Historial de órdenes de compra: órdenes por página (las más recientes primero)
LIMITE_ORDENES = 50


def _puede_comprar(user):
    """La vista tree editable de dtm.compras.realizado solo la ve Administración: igual aquí."""
    return user.has_group('dtm_compras.group_compras_admin')


def _orden_compra_valida(orden_compra):
    """'N/A' es lo que pone _comprar_requeridos cuando todavía no hay orden de compra."""
    orden_compra = (orden_compra or '').strip()
    return orden_compra if orden_compra and orden_compra.upper() != 'N/A' else ''


class ComprasController(http.Controller):

    @staticmethod
    def _renglones_a_dict(renglones):
        clientes = clientes_por_folio(
            int(r.orden_trabajo) for r in renglones
            if r.tipo_orden != 'Requi' and (r.orden_trabajo or '').isdigit()
        )
        # Folios de dtm.compras.ordenes que existen: la O.C. de un renglón solo cuenta si es una
        # orden de compra guardada (no texto libre de la vista tree como "2 semanas")
        numeros = {int(r.orden_compra) for r in renglones if (r.orden_compra or '').strip().isdigit()}
        folios = set(request.env['dtm.compras.ordenes'].sudo().search(
            [('folio', 'in', list(numeros))]).mapped('folio')) if numeros else set()
        folio_de = lambda r: int(r.orden_compra) if (r.orden_compra or '').strip().isdigit() \
            and int(r.orden_compra) in folios else None
        return [{
            'id': r.id,
            'folio': r.orden_trabajo or '',
            'tipo': r.tipo_orden or '',
            'revision': r.revision_ot,
            'requi': r.tipo_orden == 'Requi',
            'codigo': r.codigo,
            'nombre': r.nombre or '',
            'cantidad': r.cantidad,
            'cantidad_almacen': r.cantidad_almacen,
            'proveedor': r.proveedor or '',
            'unitario': r.unitario,
            'costo': r.costo,
            'mostrador': r.mostrador,
            'mayoreo': r.mayoreo,
            'orden_compra': _orden_compra_valida(r.orden_compra),
            'orden_folio': folio_de(r),
            'solicitado': r.solicitado.isoformat(sep=' ', timespec='minutes') if r.solicitado else None,
            'fecha_compra': r.fecha_compra.isoformat() if r.fecha_compra else None,
            'fecha_recepcion': r.fecha_recepcion.isoformat() if r.fecha_recepcion else None,
            'comprado': r.comprado or '',
            'autoriza': r.autoriza or '',
            'status': dict(r._fields['status'].selection).get(r.status, ''),
            'status_clave': r.status or '',
            'entrega': dict(r._fields['entrega'].selection).get(r.entrega, ''),
            'extra_materials': r.extra_materials,
            'cliente': dato_de(clientes, r.tipo_orden, r.orden_trabajo, 'cliente'),
            'proyecto': dato_de(clientes, r.tipo_orden, r.orden_trabajo, 'proyecto'),
            'disenador': dato_de(clientes, r.tipo_orden, r.orden_trabajo, 'disenador'),
        } for r in renglones]

    @http.route('/dtm_compras/compras/get_data', type='json', auth='user', methods=['POST'])
    def get_data(self, **kw):
        """Renglones de dtm.compras.realizado pendientes de comprar (sin orden de compra
        confirmada). Antes corre la misma sincronización que la vista tree."""
        Realizado = request.env['dtm.compras.realizado']
        Realizado.sudo()._sincronizar_realizado()
        renglones = Realizado.search(DOMINIO_PENDIENTE, order='solicitado, id')
        return {
            'renglones': self._renglones_a_dict(renglones),
            'puede_comprar': _puede_comprar(request.env.user),
        }

    @http.route('/dtm_compras/compras/set_orden_compra', type='json', auth='user', methods=['POST'])
    def set_orden_compra(self, realizado_id, orden_compra, **kw):
        """Cambia la orden de compra de un renglón pendiente desde la columna O.C. del modal
        del material. Vacía queda como 'N/A', lo que pone el sistema cuando no hay orden."""
        if not _puede_comprar(request.env.user):
            raise AccessError("No tienes permiso para cambiar la orden de compra.")
        renglon = request.env['dtm.compras.realizado'].browse(int(realizado_id)).exists()
        renglon = renglon.filtered_domain(DOMINIO_PENDIENTE)
        if not renglon:
            raise ValidationError("El material ya no está pendiente; actualiza la vista.")
        renglon.write({'orden_compra': _orden_compra_valida(orden_compra) or 'N/A'})
        datos = self._renglones_a_dict(renglon)[0]
        return {'orden_compra': datos['orden_compra'], 'orden_folio': datos['orden_folio']}

    @http.route('/dtm_compras/compras/comprar', type='json', auth='user', methods=['POST'])
    def comprar(self, realizado_ids, **kw):
        """Marca como comprados (listo_btn) los renglones indicados con la orden de compra que
        ya tiene cada uno (columna O.C.), lo mismo que activar el botón en la vista tree, con la
        fecha de hoy como fecha de compra."""
        if not _puede_comprar(request.env.user):
            raise AccessError("No tienes permiso para comprar materiales.")

        renglones = request.env['dtm.compras.realizado'].browse([int(i) for i in realizado_ids]).exists()
        renglones = renglones.filtered_domain(DOMINIO_PENDIENTE)
        if not renglones:
            raise ValidationError("Los materiales seleccionados ya no están pendientes; actualiza la vista.")
        sin_orden = renglones.filtered(lambda r: not _orden_compra_valida(r.orden_compra))
        if sin_orden:
            folios = ', '.join(f"{r.tipo_orden or ''} {r.orden_trabajo or ''}".strip() for r in sin_orden)
            raise ValidationError(f"Falta la orden de compra en: {folios}.")

        # La fecha de compra es el día en que se da Comprar
        renglones.write({'listo_btn': True, 'fecha_compra': fields.Date.context_today(renglones)})
        return {'comprados': len(renglones)}

    @http.route('/dtm_compras/compras/get_comprados', type='json', auth='user', methods=['POST'])
    def get_comprados(self, busqueda='', estado='', requi=False, **kw):
        """Consulta de lo ya comprado (listo_btn), los más recientes primero.

        :param busqueda: texto a buscar en orden de trabajo, material, código, proveedor u orden de compra.
        :param estado: 'recibido', 'pendiente' (sin recibir) o vacío para todos.
        :param requi: True solo requisiciones; False todo lo demás (OT, NPI y sin tipo).
        """
        # '!=' en Odoo también trae los renglones con tipo_orden vacío
        dominio = [('listo_btn', '=', True), ('tipo_orden', '=' if requi else '!=', 'Requi')]
        if estado == 'recibido':
            dominio.append(('comprado', '!=', False))
        elif estado == 'pendiente':
            dominio.append(('comprado', '=', False))

        busqueda = (busqueda or '').strip()
        if busqueda:
            texto = ['|', '|', '|', ('orden_trabajo', 'ilike', busqueda), ('nombre', 'ilike', busqueda),
                     ('proveedor', 'ilike', busqueda), ('orden_compra', 'ilike', busqueda)]
            if busqueda.isdigit():
                texto = ['|', ('codigo', '=', int(busqueda))] + texto
            dominio += texto

        Realizado = request.env['dtm.compras.realizado']
        renglones = Realizado.search(dominio, order='id desc', limit=LIMITE_COMPRADOS)
        return {
            'renglones': self._renglones_a_dict(renglones),
            'total': Realizado.search_count(dominio),
            'limite': LIMITE_COMPRADOS,
        }

    # ------------------------------------------------------- Órdenes de compra
    @staticmethod
    def _orden_por_folio(folio):
        orden = request.env['dtm.compras.ordenes'].search([('folio', '=', int(folio or 0))], limit=1)
        if not orden:
            raise ValidationError(f"No existe la orden de compra {folio}.")
        return orden

    @staticmethod
    def _motivo_no_editable(orden):
        """Por qué no se puede actualizar una orden, o '' si se puede: solo las creadas hoy
        (create_date en la zona horaria del usuario; el campo fecha se puede editar y no cuenta),
        activas, sin entregas y sin material ya comprado."""
        if fields.Datetime.context_timestamp(orden, orden.create_date).date() != fields.Date.context_today(orden):
            return "Solo se actualizan las órdenes creadas hoy."
        if orden.cancelada:
            return "La orden está cancelada."
        if any(m.estado != 'pendiente' for m in orden.material_ids):
            return "Ya tiene material entregado o cancelado."
        if orden.material_ids.realizado_ids.filtered('listo_btn'):
            return "Su material ya se compró."
        return ''

    @classmethod
    def _revisar_editable(cls, orden):
        motivo = cls._motivo_no_editable(orden)
        if motivo:
            raise ValidationError(f"No se puede actualizar la orden {orden.folio}: {motivo}")

    @staticmethod
    def _valores_orden(proveedor_id, rfc, fecha, materiales, folio=None):
        """Valida los datos que captura el modal y regresa los valores de la orden.

        :param materiales: ``{cantidad, unidad, descripcion, valor_unitario, realizado_ids}``;
            los cuatro primeros obligatorios (cantidad y valor unitario mayores a cero).
            realizado_ids son renglones pendientes sin orden de compra (o de la orden ``folio``).
        :return: (valores para create/write sin material, lista de (valores del material, renglones))
        """
        if not fecha:
            raise ValidationError("Escribe la fecha de la orden.")
        proveedor = request.env['dtm.compras.proveedores'].browse(int(proveedor_id or 0)).exists()
        if not proveedor:
            raise ValidationError("Elige el proveedor del catálogo.")
        # Si el proveedor no tiene RFC se le guarda el capturado; si ya tiene, se usa el del catálogo
        if proveedor.rfc:
            rfc = proveedor.rfc
        else:
            rfc = validar_rfc(rfc)
            proveedor.write({'rfc': rfc})

        Realizado = request.env['dtm.compras.realizado']
        propio = str(folio) if folio else None
        lineas = []
        for numero, m in enumerate(materiales or [], start=1):
            descripcion = (m.get('descripcion') or '').strip()
            unidad = (m.get('unidad') or '').strip()
            cantidad = float(m.get('cantidad') or 0)
            valor = float(m.get('valor_unitario') or 0)
            if not descripcion or not unidad or cantidad <= 0 or valor <= 0:
                raise ValidationError(f"Completa el renglón {numero}: cantidad, unidad, descripción y valor unitario.")
            renglones = Realizado.browse([int(i) for i in m.get('realizado_ids') or []]).exists()
            renglones = renglones.filtered_domain(DOMINIO_PENDIENTE)
            # Un renglón de compras solo puede estar en una orden
            ajenos = renglones.filtered(lambda r: (r.orden_compra or '').strip().isdigit()
                                        and r.orden_compra.strip() != propio)
            if ajenos and request.env['dtm.compras.ordenes'].search_count(
                    [('folio', 'in', [int(r.orden_compra) for r in ajenos])]):
                raise ValidationError(f"El renglón {numero} ya está en otra orden de compra; actualiza la vista.")
            lineas.append(({
                'cantidad': cantidad,
                'unidad': unidad,
                'descripcion': descripcion,
                'valor_unitario': valor,
                'realizado_ids': [(6, 0, renglones.ids)],
            }, renglones))
        if not lineas:
            raise ValidationError("Agrega al menos un renglón a la orden.")

        valores = {
            'fecha': fecha,
            'proveedor_id': proveedor.id,
            # El cliente de la orden es el proveedor: su razón social o, sin ella, su nombre
            'cliente': proveedor.razon_social or proveedor.nombre,
            'rfc': rfc,
        }
        return valores, lineas

    @http.route('/dtm_compras/compras/crear_orden', type='json', auth='user', methods=['POST'])
    def crear_orden(self, rfc, materiales, fecha=None, proveedor_id=None, **kw):
        """Crea una orden de compra (dtm.compras.ordenes) con su material. El folio se escribe
        como orden de compra en los renglones de compras de la orden (siguen pendientes hasta
        que se da Comprar)."""
        if not _puede_comprar(request.env.user):
            raise AccessError("No tienes permiso para crear órdenes de compra.")
        valores, lineas = self._valores_orden(proveedor_id, rfc, fecha, materiales)
        valores['material_ids'] = [(0, 0, v) for v, _ in lineas]
        orden = request.env['dtm.compras.ordenes'].create(valores)

        renglones = request.env['dtm.compras.realizado'].union(*(r for _, r in lineas))
        renglones.write({'orden_compra': str(orden.folio)})
        return {'id': orden.id, 'folio': orden.folio, 'total': orden.total,
                'realizado_ids': renglones.ids, 'liberados_ids': []}

    @http.route('/dtm_compras/compras/get_ordenes', type='json', auth='user', methods=['POST'])
    def get_ordenes(self, busqueda='', estado='', offset=0, **kw):
        """Historial de órdenes de compra, las más recientes primero, por páginas.

        :param busqueda: folio, proveedor (nombre o razón social), RFC o descripción del material.
        :param estado: clave de ESTADOS_ORDEN o vacío para todas.
        :param offset: órdenes ya mostradas (para "Ver más").
        """
        dominio = []
        if estado:
            dominio.append(('estado', '=', estado))
        busqueda = (busqueda or '').strip()
        if busqueda:
            texto = ['|', '|', '|', ('cliente', 'ilike', busqueda), ('proveedor_id.nombre', 'ilike', busqueda),
                     ('rfc', 'ilike', busqueda), ('material_ids.descripcion', 'ilike', busqueda)]
            if busqueda.isdigit():
                texto = ['|', ('folio', '=', int(busqueda))] + texto
            dominio += texto

        Ordenes = request.env['dtm.compras.ordenes']
        ordenes = Ordenes.search(dominio, order='folio desc', offset=int(offset or 0), limit=LIMITE_ORDENES)
        estados = dict(Ordenes._fields['estado'].selection)
        materiales = dict(request.env['dtm.compras.orden.material']._fields['estado'].selection)
        puede = _puede_comprar(request.env.user)
        resultado = []
        for o in ordenes:
            motivo = self._motivo_no_editable(o) if puede else "No tienes permiso para actualizar órdenes."
            creada = fields.Datetime.context_timestamp(o, o.create_date) if o.create_date else None
            resultado.append({
                'id': o.id,
                'folio': o.folio,
                'creada': creada.strftime('%Y-%m-%d %H:%M') if creada else None,
                'creador': o.create_uid.name or '',
                'proveedor': o.proveedor_id.nombre or o.cliente or '',
                'razon_social': o.cliente or '',
                'rfc': o.rfc or '',
                'estado': o.estado or '',
                'estado_nombre': estados.get(o.estado, ''),
                'subtotal': o.subtotal,
                'iva': o.iva,
                'total': o.total,
                'editable': not motivo,
                'motivo': motivo,
                'materiales': [{
                    'id': m.id,
                    'cantidad': m.cantidad,
                    'unidad': m.unidad or '',
                    'descripcion': m.descripcion or '',
                    'valor_unitario': m.valor_unitario,
                    'importe': m.importe,
                    'estado': m.estado,
                    'estado_nombre': materiales.get(m.estado, ''),
                    'entregado': m.cantidad_entregada,
                } for m in o.material_ids],
            })
        return {'ordenes': resultado, 'total': Ordenes.search_count(dominio), 'limite': LIMITE_ORDENES}

    @http.route('/dtm_compras/compras/get_orden', type='json', auth='user', methods=['POST'])
    def get_orden(self, folio, **kw):
        """Datos de una orden de compra para actualizarla desde el modal."""
        orden = self._orden_por_folio(folio)
        self._revisar_editable(orden)
        proveedor = orden.proveedor_id
        if not proveedor and orden.cliente:
            # Órdenes anteriores al campo proveedor: se busca por razón social o nombre
            proveedor = request.env['dtm.compras.proveedores'].search(
                ['|', ('razon_social', '=', orden.cliente), ('nombre', '=', orden.cliente)], limit=1)
        return {
            'folio': orden.folio,
            'proveedor_id': proveedor.id or None,
            'rfc': orden.rfc or '',
            'fecha': orden.fecha.isoformat() if orden.fecha else None,
            'lineas': [{
                'cantidad': m.cantidad,
                'unidad': m.unidad or '',
                'descripcion': m.descripcion or '',
                'valor_unitario': m.valor_unitario,
                'realizado_ids': m.realizado_ids.ids,
            } for m in orden.material_ids],
        }

    @http.route('/dtm_compras/compras/actualizar_orden', type='json', auth='user', methods=['POST'])
    def actualizar_orden(self, folio, rfc, materiales, fecha=None, proveedor_id=None, **kw):
        """Reemplaza los datos y el material de una orden de compra. Los renglones de compras que
        salen de la orden quedan sin orden de compra; los que entran reciben el folio."""
        if not _puede_comprar(request.env.user):
            raise AccessError("No tienes permiso para actualizar órdenes de compra.")
        orden = self._orden_por_folio(folio)
        self._revisar_editable(orden)
        valores, lineas = self._valores_orden(proveedor_id, rfc, fecha, materiales, folio=orden.folio)
        valores['material_ids'] = [(5, 0, 0)] + [(0, 0, v) for v, _ in lineas]

        Realizado = request.env['dtm.compras.realizado']
        antes = Realizado.search(DOMINIO_PENDIENTE + [('orden_compra', '=', str(orden.folio))])
        orden.write(valores)
        renglones = Realizado.union(*(r for _, r in lineas))
        liberados = antes - renglones
        liberados.write({'orden_compra': 'N/A'})
        renglones.write({'orden_compra': str(orden.folio)})
        return {'id': orden.id, 'folio': orden.folio, 'total': orden.total,
                'realizado_ids': renglones.ids, 'liberados_ids': liberados.ids}
