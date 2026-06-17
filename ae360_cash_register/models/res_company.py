# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    ae360_default_cash_register_id = fields.Many2one(
        comodel_name="ae360.cash.register",
        string="Caja AE360 por defecto",
        domain="[('company_id', '=', id)]",
    )
    ae360_cash_diff_tolerance = fields.Monetary(
        string="Tolerancia de diferencia en cierre",
        currency_field="currency_id",
        default=0.0,
        help="Diferencia máxima permitida al cerrar caja sin autorización de supervisor.",
    )
    ae360_flujo_facturacion = fields.Selection(
        selection=[
            ("estandar", "Estándar Odoo"),
            ("cobro_cajero", "Cobro + Pago cajero"),
            ("caja_directa", "AE360 Caja directa"),
        ],
        string="Flujo de facturación",
        default="caja_directa",
        required=True,
        help=(
            "Controla cómo se procesan los pagos de facturas de cliente.\n"
            "• Estándar Odoo: flujo nativo (Borrador → Confirmar → Registrar pago Odoo).\n"
            "• Cobro + Pago cajero: el vendedor declara la forma de pago (Cobro) y "
            "  emite la FE de inmediato; el cajero confirma la recepción del dinero (Pago).\n"
            "• AE360 Caja directa: wizard de cobro mixto con sesión de caja requerida, "
            "  FE se emite tras el pago."
        ),
    )
