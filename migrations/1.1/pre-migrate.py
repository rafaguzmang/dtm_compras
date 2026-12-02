"""1.1: proveedor_id de dtm.compras.material y dtm.compras.material.cotizacion deja de apuntar a
dtm.compras.proveedor (lista libre, con duplicados) y apunta al catálogo dtm.compras.proveedores.

Los ids de la lista vieja no existen en el catálogo, así que antes de que Odoo cambie las llaves
foráneas se vacían: el material en cotización se queda sin proveedor y se borran sus cotizaciones
(se vuelven a capturar desde el popup de proveedores). La comparación (dtm.compras.comparacion)
guarda los nombres como texto, así que no se toca.
"""


def migrate(cr, version):
    if not version:  # instalación nueva: no hay nada que limpiar
        return
    cr.execute("UPDATE dtm_compras_material SET proveedor_id = NULL WHERE proveedor_id IS NOT NULL")
    cr.execute("DELETE FROM dtm_compras_material_cotizacion")
