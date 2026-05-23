# -*- coding: utf-8 -*-
"""Códigos Hacienda CR en account.tax: tipo, tarifa, condición e IVA fábrica."""

from odoo import fields, models

# Nota 8 — tipo de impuesto
_CODIGOS_IMPUESTO = [
    ("01", "01 – IVA (Impuesto al Valor Agregado)"),
    ("02", "02 – Impuesto Selectivo de Consumo"),
    ("03", "03 – Impuesto Único a los Combustibles"),
    ("04", "04 – Impuesto Específico de Bebidas Alcohólicas"),
    ("05", "05 – Impuesto Específico Bebidas sin alcohol / jabones"),
    ("06", "06 – Impuesto a los Productos de Tabaco"),
    ("07", "07 – IVA (cálculo especial)"),
    ("08", "08 – IVA Régimen de Bienes Usados (Factor)"),
    ("12", "12 – Impuesto Específico al Cemento"),
    ("99", "99 – Otros"),
]

# Nota 8.1 — tarifas IVA (aplica cuando codigo_impuesto = 01 o 07).
# Porcentajes oficiales del XML: ``ae360_fe.cr_fe_services.catalogos_fe_hacienda_cr`` (Nota 8.1).
_CODIGOS_TARIFA_IVA = [
    ("01", "01 – Tarifa 0% (Art. 32, num 1, RLIVA)"),
    ("02", "02 – Tarifa reducida 1%"),
    ("03", "03 – Tarifa reducida 2%"),
    ("04", "04 – Tarifa reducida 4%"),
    ("05", "05 – Transitorio 0%"),
    ("06", "06 – Transitorio 4%"),
    ("07", "07 – Tarifa transitoria 8%"),
    ("08", "08 – Tarifa general 13%"),
    ("09", "09 – Tarifa reducida 0.5%"),
    ("10", "10 – Tarifa exenta"),
    ("11", "11 – Tarifa 0% sin derecho a crédito"),
]

# Nota 18 — condición del impuesto (crédito IVA en compras)
_CONDICIONES_IMPUESTO = [
    ("01", "01 – Genera crédito IVA"),
    ("02", "02 – Genera crédito parcial del IVA"),
    ("03", "03 – Bienes de Capital"),
    ("04", "04 – Gasto corriente no genera crédito"),
    ("05", "05 – Proporcionalidad"),
]

# Nota 21 — IVA cobrado a nivel de fábrica
_IVA_NIVEL_FABRICA = [
    ("01", "01 – Venta de bienes con IVA a nivel de fábrica"),
    ("02", "02 – Ventas exentas a nivel de fábrica, mayorista y aduanas"),
]


class AccountTax(models.Model):
    _inherit = "account.tax"

    l10n_cr_codigo_impuesto = fields.Selection(
        _CODIGOS_IMPUESTO,
        string="Código impuesto Hacienda",
        default="01",
        help="Tipo de impuesto según Nota 8 del documento técnico de Hacienda CR.",
    )
    l10n_cr_codigo_tarifa = fields.Selection(
        _CODIGOS_TARIFA_IVA,
        string="Código tarifa IVA Hacienda",
        help="Tarifa IVA según Nota 8.1 (aplica cuando el tipo de impuesto es 01 o 07).",
    )
    l10n_cr_condicion_impuesto = fields.Selection(
        _CONDICIONES_IMPUESTO,
        string="Condición impuesto Hacienda",
        default="01",
        help="Condición del crédito IVA según Nota 18 de Hacienda CR.",
    )
    l10n_cr_iva_nivel_fabrica = fields.Selection(
        _IVA_NIVEL_FABRICA,
        string="IVA nivel de fábrica (FE)",
        help="Aplica cuando el IVA se cobra a nivel de fábrica según Nota 21 de Hacienda CR.",
    )
