# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    ae360_imagen_catalogo_id = fields.Many2one(
        "ae360.imagen.catalogo",
        string="Imagen de catálogo",
        ondelete="set null",
    )

    @api.model_create_multi
    def create(self, vals_list):
        registros = super().create(vals_list)
        registros._ae360_emparejar_catalogo_tras_cambio()
        return registros

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("ae360_skip_catalogo_emparejar"):
            return res
        if "ae360_imagen_catalogo_id" in vals:
            self._ae360_sincronizar_imagen_desde_catalogo()
        if any(
            clave in vals for clave in ("default_code", "product_variant_ids")
        ):
            self._ae360_emparejar_catalogo_tras_cambio()
        return res

    def _ae360_sincronizar_imagen_desde_catalogo(self):
        """Copia image_1920 desde el catálogo cuando se vincula o cambia el m2o."""
        for plantilla in self:
            if not plantilla.ae360_imagen_catalogo_id:
                continue
            plantilla.with_context(ae360_skip_catalogo_emparejar=True).write(
                {"image_1920": plantilla.ae360_imagen_catalogo_id.image_1920}
            )

    def _ae360_emparejar_catalogo_tras_cambio(self):
        """Si hay imagen en catálogo para esta referencia, vincula y copia image_1920."""
        catalogo = self.env["ae360.imagen.catalogo"]
        for plantilla in self:
            imagen = catalogo._emparejar_producto(plantilla)
            if not imagen:
                continue
            if (
                plantilla.ae360_imagen_catalogo_id == imagen
                and plantilla.image_1920
            ):
                continue
            plantilla.with_context(ae360_skip_catalogo_emparejar=True).write(
                {
                    "ae360_imagen_catalogo_id": imagen.id,
                    "image_1920": imagen.image_1920,
                }
            )

    def action_emparejar_imagen(self):
        """Busca y asigna imagen del catálogo por matching híbrido."""
        catalogo = self.env["ae360.imagen.catalogo"]
        for producto in self:
            imagen = catalogo._emparejar_producto(producto)
            if imagen:
                producto.with_context(ae360_skip_catalogo_emparejar=True).write(
                    {
                        "ae360_imagen_catalogo_id": imagen.id,
                        "image_1920": imagen.image_1920,
                    }
                )

    def action_refrescar_imagen_catalogo(self):
        """Sobreescribe image_1920 con el binario actual del catálogo vinculado."""
        for producto in self:
            if producto.ae360_imagen_catalogo_id:
                producto.with_context(ae360_skip_catalogo_emparejar=True).write(
                    {"image_1920": producto.ae360_imagen_catalogo_id.image_1920}
                )
