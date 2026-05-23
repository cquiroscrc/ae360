# -*- coding: utf-8 -*-
"""Campos FE CR en líneas de factura (account.move.line)."""

from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.model
    def _selection_l10n_cr_tipo_descuento(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "nota20_tipo_descuento"
        )

    l10n_cr_tipo_descuento = fields.Selection(
        selection="_selection_l10n_cr_tipo_descuento",
        string="Tipo descuento FE",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia nota20_tipo_descuento (Nota 20).",
    )
