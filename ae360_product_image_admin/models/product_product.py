# -*- coding: utf-8 -*-
from odoo import api, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model_create_multi
    def create(self, vals_list):
        registros = super().create(vals_list)
        if not self.env.context.get("ae360_skip_catalogo_emparejar"):
            registros.mapped("product_tmpl_id")._ae360_emparejar_catalogo_tras_cambio()
        return registros

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("ae360_skip_catalogo_emparejar"):
            return res
        if "default_code" in vals:
            self.mapped("product_tmpl_id")._ae360_emparejar_catalogo_tras_cambio()
        return res
