from datetime import datetime, time

import pytz
from dateutil.relativedelta import relativedelta

from odoo import fields, http
from odoo.http import request

from .controller import clientes_por_folio, dato_de

CAMPOS_COMPARACION = [
    'orden_trabajo', 'tipo_orden', 'material', 'cantidad',
    'proveedor1', 'precio1', 'proveedor2', 'precio2', 'proveedor3', 'precio3',
    'precio_compra', 'diferencia',
]


class Indicadores(http.Controller):

    @staticmethod
    def _rango_mes(mes=None):
        """Inicio del mes pedido (1-12, del año en curso) y del siguiente, en la zona horaria del
        usuario, convertidos a UTC sin tz (así guarda Odoo los Datetime) para comparar contra
        create_date. Sin mes, o con uno inválido o futuro, se usa el mes actual."""
        zona = pytz.timezone(request.env.user.tz or 'UTC')
        hoy = fields.Date.context_today(request.env.user)
        try:
            mes = int(mes)
        except (TypeError, ValueError):
            mes = hoy.month
        if not 1 <= mes <= hoy.month:
            mes = hoy.month
        inicio = hoy.replace(day=1, month=mes)
        fin = inicio + relativedelta(months=1)
        a_utc = lambda dia: zona.localize(datetime.combine(dia, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        return a_utc(inicio), a_utc(fin)

    @staticmethod
    def _material_ahorro(renglon):
        """Un material de la orden con sus precios. El costo inicial es el precio más alto
        cotizado y el ahorro es lo que se dejó de pagar respecto a él; solo cuentan los
        materiales con precio de compra (cotización seleccionada)."""
        precios = [renglon[f'precio{n}'] for n in (1, 2, 3) if renglon[f'precio{n}'] > 0]
        cantidad = renglon['cantidad'] or 0
        compra = renglon['precio_compra'] or 0
        alto = max(precios) if precios else 0
        cuenta = bool(compra and alto)
        return {
            'id': renglon['id'],
            'material': renglon['material'] or '',
            'cantidad': cantidad,
            'proveedores': [
                {'nombre': renglon[f'proveedor{n}'] or '', 'precio': renglon[f'precio{n}']}
                for n in (1, 2, 3)
            ],
            'precio_bajo': min(precios) if precios else 0,
            'precio_promedio': sum(precios) / len(precios) if precios else 0,
            'precio_alto': alto,
            'precio_compra': compra,
            'diferencia': renglon['diferencia'],
            'costo_inicial': alto * cantidad if cuenta else 0,
            'costo_compra': compra * cantidad if cuenta else 0,
        }

    @http.route('/dtm_compras/indicadores/ahorro', type='json', auth='user', methods=['POST'])
    def get_ahorro(self, mes=None, **kw):
        """Órdenes con renglones en dtm.compras.comparacion creados en el mes indicado del año
        en curso, por default el actual (se filtra
        por create_date porque fecha_compra todavía no se llena en ninguna pantalla), cada una
        con su cliente, proyecto, materiales y % de ahorro sobre el costo inicial."""
        inicio, fin = self._rango_mes(mes)
        renglones = request.env['dtm.compras.comparacion'].search_read(
            [('create_date', '>=', inicio), ('create_date', '<', fin)],
            CAMPOS_COMPARACION,
            order='orden_trabajo desc, material',
        )
        clientes = clientes_por_folio(r['orden_trabajo'] for r in renglones if r['tipo_orden'] != 'Requi')

        ordenes = {}
        for renglon in renglones:
            tipo, folio = renglon['tipo_orden'] or '', renglon['orden_trabajo']
            orden = ordenes.get((tipo, folio))
            if orden is None:
                orden = ordenes[(tipo, folio)] = {
                    'clave': f'{tipo}-{folio}',
                    'tipo_orden': tipo,
                    'orden_trabajo': folio,
                    'cliente': dato_de(clientes, tipo, folio, 'cliente'),
                    'proyecto': dato_de(clientes, tipo, folio, 'proyecto'),
                    'materiales': [],
                }
            orden['materiales'].append(self._material_ahorro(renglon))

        for orden in ordenes.values():
            inicial = sum(m['costo_inicial'] for m in orden['materiales'])
            compra = sum(m['costo_compra'] for m in orden['materiales'])
            orden.update({
                'costo_inicial': inicial,
                'costo_compra': compra,
                'ahorro': inicial - compra,
                # None = ningún material comprado todavía: no hay ahorro que medir
                'ahorro_pct': (inicial - compra) / inicial * 100 if inicial else None,
            })
        return list(ordenes.values())
