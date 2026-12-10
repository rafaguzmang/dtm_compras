from odoo import http
from odoo.http import request
import json
import unicodedata
from collections import defaultdict
from odoo.exceptions import AccessError, ValidationError

# Campos de dtm.compras.material que la vista OWL puede editar uno por uno. El proveedor no está:
# se asigna al seleccionar una cotización (/dtm_compras/material/guardar_cotizaciones).
CAMPOS_EDITABLES = ('mostrador', 'mayoreo', 'unitario', 'fecha_recepcion', 'observacion')

# Usuarios (correo) que pueden comprar desde la vista OWL
CORREOS_COMPRA = ('ventas1@dtmindustry.com', 'rafaguzmang@hotmail.com')


# Tipos de orden que muestra el seguimiento (las requisiciones se quedaron fuera a propósito)
TIPOS_SEGUIMIENTO = ['OT', 'NPI']

# Orden de los materiales dentro de una orden: lámina, perfilería y después lo demás
PERFILERIA = ('angulo', 'canal', 'ipr', 'ptr', 'perfil', 'polin', 'tubo', 'varilla', 'viga')


def _sin_acentos(texto):
    texto = unicodedata.normalize('NFKD', texto or '')
    return texto.encode('ASCII', 'ignore').decode().lower()


def _prioridad_material(nombre):
    nombre = _sin_acentos(nombre)
    if 'lamina' in nombre:
        return 0
    if any(palabra in nombre for palabra in PERFILERIA):
        return 1
    return 2


def _puede_cotizar(env):
    """Solo los grupos con acceso a dtm.compras.material.cotizacion (admin y usuario de compras)
    ven y capturan las cotizaciones de proveedores. Se revisa aparte porque get_data lee los
    materiales con sudo."""
    return env['dtm.compras.material.cotizacion'].check_access_rights('read', raise_exception=False)


def _puede_comprar(user):
    """Compara el correo del contacto del usuario (como _compute_permiso) y también su login."""
    correos = {(user.partner_id.email or '').strip().lower(), (user.login or '').strip().lower()}
    return bool(correos & set(CORREOS_COMPRA))


def clientes_por_folio(folios):
    """Cliente y proyecto de cada orden OT/NPI, cruzando los folios (números) con el ot_number
    de las órdenes (igual que Conceptos en action_wizard), una consulta por modelo.
    Regresa {(tipo_orden, folio_texto): {'cliente': ..., 'proyecto': ..., 'disenador': ...}}, más un respaldo
    (None, folio_texto) por si el tipo de orden no coincide. Leer con dato_de().

    Fuentes, de menor a mayor prioridad (la última que tenga el dato gana):
      1. dtm.facturado.npi: NPI que ya se facturaron y salieron de dtm.odt.
      2. dtm.odt: órdenes vigentes; si hay varias versiones, gana la más reciente.
    """
    folios = set(folios)
    if not folios:
        return {}

    fuentes = [
        # (modelo, orden de lectura, tipo por defecto si tipe_order viene vacío)
        ('dtm.facturado.npi', 'id asc', 'NPI'),
        ('dtm.odt', 'revision_ot asc, id asc', None),
    ]
    clientes = {}  # {(tipo, folio): {'cliente': ..., 'proyecto': ...}}
    for modelo, orden, tipo_defecto in fuentes:
        if modelo not in request.env:  # el módulo que lo define puede no estar instalado
            continue
        campos = ['ot_number', 'tipe_order', 'name_client']
        # nombre del proyecto y diseñador, si el modelo los tiene
        campos += [c for c in ('product_name', 'disenador') if c in request.env[modelo]._fields]
        registros = request.env[modelo].sudo().search_read(
            [('ot_number', 'in', list(folios))], campos, order=orden,
        )
        for registro in registros:
            valores = {
                'cliente': (registro['name_client'] or '').strip(),
                'proyecto': (registro.get('product_name') or '').strip(),
                'disenador': (registro.get('disenador') or '').strip(),
            }
            # Valores por defecto de los campos de dtm.odt: cuentan como vacíos
            for campo, defecto in (('cliente', 'Nombre del Cliente'), ('disenador', 'Nombre del Diseñador')):
                if valores[campo] == defecto:
                    valores[campo] = ''
            valores = {campo: valor for campo, valor in valores.items() if valor}
            if not valores:
                continue
            folio = str(registro['ot_number'])
            # Respaldo (None, folio) por si el tipo de orden de requerido no coincide con el de la orden
            for clave in ((registro['tipe_order'] or tipo_defecto, folio), (None, folio)):
                clientes.setdefault(clave, {}).update(valores)
    return clientes


def dato_de(clientes, tipo_orden, folio, campo):
    """Dato ('cliente', 'proyecto' o 'disenador') de una orden en el resultado de clientes_por_folio."""
    folio = str(folio or '')
    return (clientes.get((tipo_orden, folio), {}).get(campo)
            or clientes.get((None, folio), {}).get(campo) or '')


class CotizacionesController(http.Controller):

    @staticmethod
    def _clientes_por_folio(requeridos):
        """clientes_por_folio con los folios OT/NPI de los renglones de dtm.compras.requerido.
        Las requisiciones no tienen cliente."""
        return clientes_por_folio(
            int(req.orden_trabajo) for req in requeridos
            if req.tipo_orden != 'Requi' and (req.orden_trabajo or '').isdigit()
        )

    @staticmethod
    def _dato_de(clientes, req, campo):
        return dato_de(clientes, req.tipo_orden, req.orden_trabajo, campo)

    @classmethod
    def _cliente_de(cls, clientes, req):
        return cls._dato_de(clientes, req, 'cliente')

    @staticmethod
    def _material_a_dict(material):
        return {
            'id': material.id,
            'requi': material.requi,
            'proveedor_id': material.proveedor_id.id if material.proveedor_id else None,
            'proveedor': material.proveedor_id.nombre if material.proveedor_id else None,
            'codigo': material.codigo,
            'nombre': material.nombre,
            'cantidad': material.cantidad,
            'unitario': material.unitario,
            'costo': material.costo,
            'mostrador': material.mostrador,
            'mayoreo': material.mayoreo,
            'orden_compra': material.orden_compra if material.orden_compra else None,
            'fecha_recepcion': material.fecha_recepcion.isoformat() if material.fecha_recepcion else None,
            'observacion': material.observacion if material.observacion else None,
            'aprobacion': material.aprobacion,
            'servicio': material.servicio,
            'retrazo': material.retrazo,
            'en_compras': material.create_date.isoformat() if material.create_date else None,
            'cotizaciones': [{
                'proveedor_id': c.proveedor_id.id,
                'precio': c.precio,
                'fecha_entrega': c.fecha_entrega.isoformat() if c.fecha_entrega else None,
                'seleccionado': c.seleccionado,
            } for c in material.sudo().cotizacion_ids] if _puede_cotizar(request.env) else [],
        }

    # auth='user': esta ruta crea, actualiza y borra registros, así que solo usuarios con sesión
    # (la vista OWL corre dentro de Odoo y manda la cookie de sesión en el fetch).
    @http.route('/dtm_compras/material/get_data', type='http', auth='user', methods=['GET'], csrf=False)
    def get_data(self, **kw):
        # 1. Lee dtm.compras.requerido y crea/actualiza dtm.compras.material (misma lógica que la vista tree)
        materiales = request.env['dtm.compras.material'].sudo()._sincronizar_desde_requerido()

        # Órdenes que piden cada material, agrupadas igual que en la sincronización
        # (requi, código, nombre) para mostrar los folios en la columna "Órdenes".
        requeridos = request.env['dtm.compras.requerido'].sudo().search(
            [('cantidad', '!=', 0)], order='orden_trabajo')
        clientes = self._clientes_por_folio(requeridos)
        ordenes = defaultdict(list)
        for req in requeridos:
            ordenes[(req.tipo_orden == 'Requi', req.codigo, req.nombre)].append({
                'folio': req.orden_trabajo or '',
                'tipo': req.tipo_orden or '',
                'cantidad': req.cantidad,
                'solicita': req.disenador or '',
                'cliente': self._cliente_de(clientes, req),
            })

        # 2. La información final se lee de dtm.compras.material ya actualizado
        list_materiales = []
        for material in materiales.sorted('create_date'):
            datos = self._material_a_dict(material)
            datos['ordenes'] = ordenes[(material.requi, material.codigo, material.nombre)]
            list_materiales.append(datos)

        return request.make_response(
            json.dumps(list_materiales),
            headers={'Content-Type': 'application/json'},
        )

    @http.route('/dtm_compras/precios/get_data', type='http', auth='user', methods=['GET'], csrf=False)
    def get_precios(self, **kw):
        """Tabla de precios (dtm.compras.precios) para el modal de precios de la vista OWL.

        Primero se actualiza con los catálogos de materiales (lo que antes hacía la vista tree
        al abrirse) y después se lee con el entorno del usuario para respetar sus permisos.
        """
        request.env['dtm.compras.precios'].sudo()._actualizar_desde_catalogos()
        precios = request.env['dtm.compras.precios'].search([])
        datos = [{
            'id': p.id,
            'codigo': p.codigo,
            'tipo_material': p.tipo_material or '',
            'nombre': p.nombre or '',
            'precio': p.precio,
            'mayoreo': p.mayoreo,
        } for p in precios]
        return request.make_response(json.dumps(datos), headers={'Content-Type': 'application/json'})

    @http.route('/dtm_compras/seguimiento/get_data', type='http', auth='user', methods=['GET'], csrf=False)
    def get_seguimiento(self, **kw):
        """Status de todos los materiales de las OT y NPI que tienen al menos un material en
        cotización (dtm.compras.requerido). Las requisiciones no se incluyen.

        :return: lista de clientes ``[{cliente, ordenes: [{tipo, folio, revision, producto,
                 disenador, entrega, falta_nesteo, po_pdf_url, materiales: [...]}]}]``
        """
        env = request.env
        requeridos = env['dtm.compras.requerido'].sudo().search(
            [('tipo_orden', 'in', TIPOS_SEGUIMIENTO), ('cantidad', '!=', 0)])
        if not requeridos:
            return self._json([])

        # Todo se agrupa por (tipo, folio, versión, ...): una OT y una NPI pueden compartir número
        por_orden = defaultdict(lambda: env['dtm.compras.requerido'])
        req_por_codigo = {}
        for req in requeridos:
            por_orden[(req.tipo_orden, req.orden_trabajo, req.revision_ot)] |= req
            req_por_codigo[(req.tipo_orden, req.orden_trabajo, req.revision_ot, req.codigo)] = req

        folios = list({folio for _, folio, _ in por_orden})
        numeros = [int(f) for f in folios if (f or '').isdigit()]
        odts = {
            (o.tipe_order, str(o.ot_number), o.revision_ot): o
            for o in env['dtm.odt'].sudo().search([('ot_number', 'in', numeros)])
        }
        realizados = {
            (r.tipo_orden, r.orden_trabajo, r.revision_ot, r.codigo): r
            for r in env['dtm.compras.realizado'].sudo().search([('orden_trabajo', 'in', folios)])
        }
        # Precios y proveedor que se están cotizando (material directo, no requisiciones)
        cotizando = {
            (m.codigo, m.nombre): m
            for m in env['dtm.compras.material'].sudo().search([('requi', '=', False)])
        }
        pdfs = self._po_pdfs(numeros)

        clientes = defaultdict(list)
        for (tipo, folio, revision), reqs in por_orden.items():
            odt = odts.get((tipo, folio, revision))
            if not odt:
                continue
            materiales = []
            for linea in odt.materials_ids:
                codigo = linea.materials_list.id
                llave = (tipo, folio, revision, codigo)
                req = req_por_codigo.get(llave)
                realizado = realizados.get(llave)
                nombre = req.nombre if req else f"{linea.materials_list.nombre or ''} {linea.materials_list.medida or ''}".strip()
                material = cotizando.get((codigo, nombre)) if req else None

                if realizado:
                    proveedor, costo = realizado.proveedor, realizado.costo
                elif material:
                    proveedor = material.proveedor_id.nombre
                    costo = material.unitario * req.cantidad
                else:
                    proveedor, costo = None, 0

                en_compras = req.create_date if req else realizado.solicitado if realizado else None
                materiales.append({
                    'id': linea.id,
                    'codigo': codigo,
                    'nombre': nombre,
                    'requerido': linea.materials_cuantity,
                    'inventario': linea.materials_availabe,
                    'comprar': linea.materials_required,
                    'proveedor': proveedor or None,
                    'costo': costo or 0,
                    'en_compras': en_compras.date().isoformat() if en_compras else None,
                    'status': self._status_linea(linea, req, realizado),
                    'notas': (material.observacion if material else None) or linea.notas or None,
                })
            materiales.sort(key=lambda m: (_prioridad_material(m['nombre']), _sin_acentos(m['nombre'])))

            clientes[odt.name_client or 'Sin cliente'].append({
                'clave': f"{tipo}-{folio}-{revision}",
                'tipo': tipo,
                'folio': folio,
                'revision': revision,
                'producto': odt.product_name or None,
                'disenador': reqs[:1].disenador or None,
                'entrega': odt.date_rel.isoformat() if odt.date_rel else None,
                'falta_nesteo': not all(reqs.mapped('nesteo')),
                'po_pdf_url': pdfs.get(folio),
                'materiales': materiales,
            })

        resultado = []
        for cliente in sorted(clientes, key=_sin_acentos):
            # Primero las entregas más próximas; sin fecha al final
            ordenes = sorted(clientes[cliente], key=lambda o: (o['entrega'] is None, o['entrega'] or '', o['folio']))
            resultado.append({'cliente': cliente, 'ordenes': ordenes})
        return self._json(resultado)

    @staticmethod
    def _status_linea(linea, requerido, realizado):
        """Mismo orden de prioridad que el seguimiento anterior."""
        if linea.entregado:
            return 'Entregado'
        if realizado:
            return 'Comprado' if realizado.comprado else 'En camino'
        if requerido:
            return 'En cotización'
        if linea.materials_required == 0 and linea.materials_cuantity > 0:
            return 'En almacén'
        if not linea.almacen:
            return 'En revisión'
        return None

    @staticmethod
    def _po_pdfs(numeros):
        """URL del PDF de la P.O. (módulo de órdenes de compra de ventas) por folio."""
        if 'dtm.compras.items' not in request.env:
            return {}
        pdfs = {}
        for item in request.env['dtm.compras.items'].sudo().search([('orden_trabajo', 'in', numeros)]):
            archivo = item.model_id.archivos_id[:1]
            if archivo and str(item.orden_trabajo) not in pdfs:
                pdfs[str(item.orden_trabajo)] = f'/web/content/{archivo.id}?mimetype=application/pdf&download=false'
        return pdfs

    @staticmethod
    def _json(datos):
        return request.make_response(json.dumps(datos), headers={'Content-Type': 'application/json'})

    @http.route('/dtm_compras/material/get_ordenes', type='json', auth='user', methods=['POST'])
    def get_ordenes(self, codigo, tipo_orden, **kw):
        """Órdenes de dtm.compras.requerido que solicitan un material.

        :param codigo: código del material.
        :param tipo_orden: 'Requi' trae solo requisiciones; 'Directo' trae todo lo que no es
                           requisición (OT, NPI, otros); cualquier otro valor ('OT', 'NPI', ...)
                           filtra por ese tipo exacto.
        :return: lista de diccionarios, uno por orden.
        """
        dominio = [('codigo', '=', int(codigo)), ('cantidad', '!=', 0)]
        if str(tipo_orden).lower() == 'directo':
            dominio.append(('tipo_orden', '!=', 'Requi'))
        else:
            dominio.append(('tipo_orden', '=', tipo_orden))

        requeridos = request.env['dtm.compras.requerido'].sudo().search(dominio, order='orden_trabajo')
        clientes = self._clientes_por_folio(requeridos)
        return [{
            'id': req.id,
            'folio': req.orden_trabajo or '',
            'tipo': req.tipo_orden or '',
            'revision': req.revision_ot,
            'codigo': req.codigo,
            'nombre': req.nombre,
            'cantidad': req.cantidad,
            'solicita': req.disenador or '',
            'cliente': self._cliente_de(clientes, req),
            'proyecto': self._dato_de(clientes, req, 'proyecto'),
            'nesteo': req.nesteo,
            'extra_materials': req.extra_materials,
        } for req in requeridos]

    @http.route('/dtm_compras/material/comprar', type='json', auth='user', methods=['POST'])
    def comprar(self, material_id, requerido_ids, **kw):
        """Compra las órdenes que quedaron en el modal (mismo proceso que el botón Confirmar del
        wizard): pasan a dtm.compras.realizado y se borran de dtm.compras.requerido. Las órdenes
        que se quitaron del modal no se mandan, así que no se tocan."""
        if not _puede_comprar(request.env.user):
            raise AccessError("No tienes permiso para autorizar materiales.")

        Material = request.env['dtm.compras.material']
        material = Material.browse(int(material_id)).exists()
        if not material:
            raise ValidationError("El material ya no existe; actualiza la vista.")

        # Solo órdenes que siguen existiendo y que pertenecen a este material
        requeridos = request.env['dtm.compras.requerido'].browse([int(i) for i in requerido_ids]).exists()
        requeridos = requeridos.filtered(
            lambda r: r.codigo == material.codigo
            and (r.tipo_orden == 'Requi') == material.requi
            and r.cantidad
        )
        if not requeridos:
            raise ValidationError("Las órdenes seleccionadas ya no existen; actualiza la vista.")
        if 'Cotización' in requeridos.mapped('tipo_orden'):
            raise ValidationError("Las cotizaciones de ventas se compran desde la vista de compras.")

        # Mismos campos obligatorios que oculta/muestra el botón en la vista (Observaciones es opcional).
        # El proveedor sale de la cotización seleccionada, así que se pide esa en lugar del proveedor.
        obligatorios = [
            ('mostrador', 'mostrador'), ('mayoreo', 'mayoreo'),
            ('unitario', 'precio unitario'), ('fecha_recepcion', 'fecha estimada'),
        ]
        faltantes = [etiqueta for campo, etiqueta in obligatorios if not material[campo]]
        if not material.sudo().cotizacion_ids.filtered('seleccionado'):
            faltantes.insert(0, 'cotización de proveedor seleccionada')
        if faltantes:
            raise ValidationError("Para autorizar falta: %s." % ', '.join(faltantes))

        comprados = len(requeridos)
        material._comprar_requeridos(requeridos)
        Material._sincronizar_desde_requerido()
        return {'comprados': comprados}

    @http.route('/dtm_compras/cotizaciones/permisos', type='json', auth='user', methods=['POST'])
    def get_permisos(self, **kw):
        """Permisos del usuario actual para la vista de cotizaciones."""
        return {
            'puede_comprar': _puede_comprar(request.env.user),
            'puede_cotizar': _puede_cotizar(request.env),
        }

    @http.route('/dtm_compras/proveedor/get_lista', type='json', auth='user', methods=['POST'])
    def get_proveedores(self, **kw):
        """Proveedores para el selector del modal."""
        proveedores = request.env['dtm.compras.proveedores'].search([], order='nombre')
        return [{'id': p.id, 'nombre': p.nombre or '', 'razon_social': p.razon_social or '', 'rfc': p.rfc or ''}
                for p in proveedores]

    @http.route('/dtm_compras/material/guardar', type='json', auth='user', methods=['POST'])
    def guardar_campo(self, material_id, campo, valor, **kw):
        """Guarda un campo editable de dtm.compras.material y regresa el material actualizado.

        Se usa el entorno del usuario (sin sudo) para respetar sus permisos de escritura y para
        que el chatter registre quién hizo el cambio.
        """
        if campo not in CAMPOS_EDITABLES:
            raise ValidationError("El campo '%s' no se puede editar desde esta vista." % campo)

        material = request.env['dtm.compras.material'].browse(int(material_id)).exists()
        if not material:
            raise ValidationError("El material ya no existe; actualiza la vista.")

        if campo in ('mostrador', 'mayoreo', 'unitario'):
            valor = float(valor or 0)
            if valor < 0:
                raise ValidationError("El precio no puede ser negativo.")
        else:  # fecha_recepcion ('YYYY-MM-DD') y observacion
            valor = valor or False

        vals = {campo: valor}
        # Al capturar Mayoreo, el precio unitario toma ese valor para no tener que llenarlo dos veces.
        # Solo en esa dirección: editar el unitario después (p. ej. para usar Mostrador) no toca Mayoreo,
        # y borrar Mayoreo (0) no borra el unitario.
        if campo == 'mayoreo' and valor:
            vals['unitario'] = valor

        material.write(vals)
        return self._material_a_dict(material)

    @http.route('/dtm_compras/material/guardar_cotizaciones', type='json', auth='user', methods=['POST'])
    def guardar_cotizaciones(self, material_id, cotizaciones, **kw):
        """Reemplaza las cotizaciones de proveedores de un material.

        :param cotizaciones: lista de ``{proveedor_id, precio, fecha_entrega, seleccionado}``; los renglones sin proveedor se ignoran. Solo una puede ir
            seleccionada, y esa llena proveedor, mostrador, mayoreo y P. unitario del material.
            Sin seleccionada, el material no se toca.
        :return: el material actualizado (mismo formato que get_data).

        También crea o actualiza dtm.compras.comparacion por cada orden del material
        (ver _guardar_comparacion).
        """
        if not _puede_cotizar(request.env):
            raise AccessError("No tienes permiso para capturar cotizaciones de proveedores.")
        material = request.env['dtm.compras.material'].browse(int(material_id)).exists()
        if not material:
            raise ValidationError("El material ya no existe; actualiza la vista.")

        renglones = []
        for cotizacion in cotizaciones or []:
            if not cotizacion.get('proveedor_id'):
                continue
            precio = float(cotizacion.get('precio') or 0)
            if precio < 0:
                raise ValidationError("El precio no puede ser negativo.")
            renglones.append({
                'proveedor_id': int(cotizacion['proveedor_id']),
                'precio': precio,
                'fecha_entrega': cotizacion.get('fecha_entrega') or False,  # 'YYYY-MM-DD'
                'seleccionado': bool(cotizacion.get('seleccionado')),
            })

        proveedores = [r['proveedor_id'] for r in renglones]
        if len(proveedores) != len(set(proveedores)):
            raise ValidationError("Cada cotización debe ser de un proveedor diferente.")
        seleccionados = [r for r in renglones if r['seleccionado']]
        if len(seleccionados) > 1:
            raise ValidationError("Solo se puede seleccionar una cotización.")
        if seleccionados and not seleccionados[0]['precio']:
            raise ValidationError("La cotización seleccionada necesita un precio.")

        vals = {'cotizacion_ids': [(5, 0, 0)] + [(0, 0, r) for r in renglones]}
        if seleccionados:
            elegida = seleccionados[0]
            vals.update({
                'proveedor_id': elegida['proveedor_id'],
                'mostrador': elegida['precio'],
                'mayoreo': elegida['precio'],
                'unitario': elegida['precio'],
            })
        material.write(vals)
        self._guardar_comparacion(material, renglones)
        return self._material_a_dict(material)

    @staticmethod
    def _guardar_comparacion(material, renglones):
        """Crea o actualiza un renglón de dtm.compras.comparacion por cada orden que pide el
        material, buscando por (tipo_orden, orden_trabajo, material = nombre del material).
        El tipo (OT, NPI, Requi, ...) sale de dtm.compras.requerido, igual que la columna "Tipo"
        del modal del material: una OT y una NPI pueden compartir número.

        - proveedorN / precioN / ...: las cotizaciones en el orden del popup; las posiciones
          sin cotización se limpian.
        - precio_compra y fecha_entrega: los de la cotización seleccionada (vacíos si no hay).
        - diferencia: precio más alto menos el más barato, solo si hay más de un proveedor con
          precio.
        - fecha_compra y comprado no se tocan (se llenan en otra pantalla).
        """
        requeridos = request.env['dtm.compras.requerido'].sudo().search([
            ('codigo', '=', material.codigo),
            ('nombre', '=', material.nombre),
            ('tipo_orden', '=' if material.requi else '!=', 'Requi'),
            ('cantidad', '!=', 0),
        ])
        # Una misma orden puede pedir el material en varios renglones: se suman
        cantidades = defaultdict(int)
        for req in requeridos:
            if (req.orden_trabajo or '').isdigit():
                cantidades[(req.tipo_orden or False, int(req.orden_trabajo))] += req.cantidad
        if not cantidades:
            return

        proveedores = {p.id: p.nombre for p in request.env['dtm.compras.proveedores'].sudo().browse(
            [r['proveedor_id'] for r in renglones])}
        datos = {}
        for i in range(3):
            r = renglones[i] if i < len(renglones) else {}
            n = i + 1
            datos.update({
                f'proveedor{n}': proveedores.get(r.get('proveedor_id')) or False,
                f'precio{n}': r.get('precio', 0),
                f'fecha_entrega{n}': r.get('fecha_entrega') or False,
            })
        elegida = next((r for r in renglones if r['seleccionado']), None)
        precios = [r['precio'] for r in renglones if r['precio'] > 0]
        datos.update({
            'precio_compra': elegida['precio'] if elegida else 0,
            'fecha_entrega': elegida['fecha_entrega'] if elegida else False,
            'diferencia': max(precios) - min(precios) if len(precios) > 1 else 0,
        })

        Comparacion = request.env['dtm.compras.comparacion']
        registros = Comparacion.search([
            ('orden_trabajo', 'in', list({orden for _, orden in cantidades})),
            ('material', '=', material.nombre),
        ])
        existentes = {(c.tipo_orden or False, c.orden_trabajo): c for c in registros}
        # Renglones guardados antes de existir tipo_orden: se reutilizan y se les llena el tipo
        sin_tipo = {c.orden_trabajo: c for c in registros if not c.tipo_orden}
        for (tipo, orden), cantidad in cantidades.items():
            vals = dict(datos, cantidad=cantidad, tipo_orden=tipo)
            registro = existentes.get((tipo, orden)) or sin_tipo.pop(orden, None)
            if registro:
                registro.write(vals)
            else:
                Comparacion.create(dict(vals, orden_trabajo=orden, material=material.nombre))
