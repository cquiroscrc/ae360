# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class AE360CobroDeclaracion(models.Model):
    """Declaración de cobro para el Flujo 2 (Cobro + Pago cajero).

    Registra la intención de pago del cliente (forma, monto, referencia) antes
    de que el cajero confirme la recepción física del dinero.  No genera ningún
    asiento contable; solo sirve de pre-llenado para el paso «Pago cajero».
    """

    _name = "ae360.cobro.declaracion"
    _description = "Declaración de cobro AE360 (Flujo Cobro + Pago cajero)"
    _order = "id"

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Factura",
        required=True,
        ondelete="cascade",
        readonly=True,
        index=True,
    )
    company_id = fields.Many2one(related="move_id.company_id", store=True)
    currency_id = fields.Many2one(related="move_id.currency_id", store=True)

    payment_type_id = fields.Many2one(
        comodel_name="ae360.custom.payment.type",
        string="Medio de pago",
        required=True,
        readonly=True,
    )
    is_cash = fields.Boolean(related="payment_type_id.is_cash", store=True)

    amount = fields.Monetary(
        string="Monto declarado",
        currency_field="currency_id",
        default=0.0,
    )
    reference = fields.Char(string="Comprobante / referencia")

    declared_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Declarado por",
        default=lambda self: self.env.user,
        readonly=True,
    )
    declared_date = fields.Date(
        string="Fecha declaración",
        default=fields.Date.context_today,
        readonly=True,
    )

    state = fields.Selection(
        selection=[
            ("declarado", "Declarado"),
            ("pagado", "Pagado"),
        ],
        string="Estado",
        default="declarado",
        readonly=True,
    )

    def action_marcar_pagado(self):
        for rec in self:
            if rec.state != "declarado":
                raise UserError(_("Solo se pueden marcar como pagadas declaraciones en estado 'Declarado'."))
            rec.state = "pagado"
