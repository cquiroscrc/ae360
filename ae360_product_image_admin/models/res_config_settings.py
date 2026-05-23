# -*- coding: utf-8 -*-
from odoo import _, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ae360_imagen_ruta_origen = fields.Char(
        string="Ruta de origen de imágenes",
        config_parameter="ae360_product_image_admin.ruta_origen",
        help=(
            "Ruta local donde se monta la carpeta compartida CIFS/SMB "
            "con las imágenes (p. ej. /mnt/subida_cat)."
        ),
    )
    ae360_imagen_sufijos_comerciales = fields.Char(
        string="Sufijos comerciales a ignorar",
        config_parameter="ae360_product_image_admin.sufijos_comerciales",
        default="EU,GR,TW,ZL,JP",
        help=(
            "Sufijos separados por coma que se eliminan del código de "
            "producto al buscar imagen por fallback."
        ),
    )
    ae360_imagen_cron_activo = fields.Boolean(
        string="Sincronización nocturna automática",
        config_parameter="ae360_product_image_admin.cron_activo",
    )
    ae360_imagen_emparejar_tras_sincronizacion = fields.Boolean(
        string="Emparejar productos tras sincronizar",
        config_parameter="ae360_product_image_admin.emparejar_tras_sincronizacion",
        default=True,
        help=(
            "Si está activo y la sincronización crea o actualiza imágenes, se "
            "vinculan automáticamente las plantillas de producto por código (referencia)."
        ),
    )

    def action_sincronizar_imagenes_ahora(self):
        """Sincroniza desde la ruta configurada y muestra resultado."""
        resultado = self.env["ae360.imagen.catalogo"]._sincronizar_desde_ruta()
        mensaje = _(
            "Creados: %(creados)s — Actualizados: %(actualizados)s — "
            "Omitidos: %(omitidos)s"
        ) % resultado
        emparejados = resultado.get("emparejados") or 0
        if emparejados:
            mensaje += " — " + _("Productos vinculados: %s") % emparejados
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Sincronización completada"),
                "message": mensaje,
                "type": "success",
                "sticky": False,
            },
        }

    def action_emparejar_imagenes_productos(self):
        """Empareja todos los productos con imágenes del catálogo."""
        return self.env[
            "ae360.imagen.catalogo"
        ].accion_emparejar_productos_y_notificar()
