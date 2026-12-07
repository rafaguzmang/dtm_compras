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
        # Views
        'views/dtm_compras_realizado_views.xml',
        'views/dtm_compras_servicios_views.xml',
        'views/dtm_compras_precios_view.xml',
        'views/dtm_compras_material_view.xml',
        'views/dtm_compra_confirm_wizard.xml',
        'views/cotizaciones_view_owl.xml',
        'views/dtm_compras_comparacion_views.xml',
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
            # JS
            'dtm_compras/static/src/js/precios_modal.js',
            'dtm_compras/static/src/js/seguimiento_modal.js',
            'dtm_compras/static/src/js/proveedores_modal.js',
            'dtm_compras/static/src/js/cotizaciones.js',
            # XML
            'dtm_compras/static/src/xml/precios_modal.xml',
            'dtm_compras/static/src/xml/seguimiento_modal.xml',
            'dtm_compras/static/src/xml/proveedores_modal.xml',
            'dtm_compras/static/src/xml/cotizaciones.xml',
        ],
    },
    'license': 'LGPL-3',
}
