{
    'name': 'Compras',
    'version': '1.1',
    'author': 'Rafael Guzmán',
    'description': 'Módulo para el área de compras',
    'depends': ['base', 'mail', 'dtm_procesos','web'],
    'data': [
        # Security
        'security/res_groups.xml',
        'security/ir.model.access.csv',
        # Data
        'data/dtm_compras_ordenes_data.xml',
        # Views
        'views/dtm_compras_realizado_views.xml',
        'views/dtm_compras_servicios_views.xml',
        'views/dtm_compras_precios_view.xml',
        'views/dtm_compras_material_view.xml',
        'views/dtm_compra_confirm_wizard.xml',
        'views/cotizaciones_view_owl.xml',
        'views/indicadores_view_owl.xml',
        'views/compras_view_owl.xml',
        'views/dtm_compras_ordenes_view.xml',
        'views/dtm_compras_proveedores_views.xml',
        # Reportes
        'reports/orden_compra_formato.xml',
        # Angular assets
        # 'views/angular_assets.xml',
        # Menú
        'views/dtm_menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # CSS
            'dtm_compras/static/src/css/cotizaciones.css',
            'dtm_compras/static/src/css/precios_modal.css',
            'dtm_compras/static/src/css/seguimiento_modal.css',
            'dtm_compras/static/src/css/proveedores_modal.css',
            'dtm_compras/static/src/css/indicadores.css',
            'dtm_compras/static/src/css/ahorro_modal.css',
            'dtm_compras/static/src/css/compras.css',
            'dtm_compras/static/src/css/comprados_modal.css',
            'dtm_compras/static/src/css/orden_compra_modal.css',
            'dtm_compras/static/src/css/revisar_ordenes_modal.css',
            # JS
            'dtm_compras/static/src/js/precios_modal.js',
            'dtm_compras/static/src/js/seguimiento_modal.js',
            'dtm_compras/static/src/js/proveedores_modal.js',
            'dtm_compras/static/src/js/cotizaciones.js',
            'dtm_compras/static/src/js/ahorro_modal.js',
            'dtm_compras/static/src/js/entregas_modal.js',
            'dtm_compras/static/src/js/evaluacion_modal.js',
            'dtm_compras/static/src/js/indicadores.js',
            'dtm_compras/static/src/js/comprados_modal.js',
            'dtm_compras/static/src/js/orden_compra_modal.js',
            'dtm_compras/static/src/js/revisar_ordenes_modal.js',
            'dtm_compras/static/src/js/compras.js',
            # XML
            'dtm_compras/static/src/xml/precios_modal.xml',
            'dtm_compras/static/src/xml/seguimiento_modal.xml',
            'dtm_compras/static/src/xml/proveedores_modal.xml',
            'dtm_compras/static/src/xml/cotizaciones.xml',
            'dtm_compras/static/src/xml/ahorro_modal.xml',
            'dtm_compras/static/src/xml/entregas_modal.xml',
            'dtm_compras/static/src/xml/evaluacion_modal.xml',
            'dtm_compras/static/src/xml/indicadores.xml',
            'dtm_compras/static/src/xml/comprados_modal.xml',
            'dtm_compras/static/src/xml/orden_compra_modal.xml',
            'dtm_compras/static/src/xml/revisar_ordenes_modal.xml',
            'dtm_compras/static/src/xml/compras.xml',
        ],
    },
    'license': 'LGPL-3',
}
