# -*- coding: utf-8 -*-
import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def _ae360_es_pago_caja(self):
        self.ensure_one()
        return bool(
            self.ae360_is_custom_payment
            or self.ae360_custom_payment_type_id
            or self.ae360_cash_session_id
        )

    def _ae360_force_cancel_colgado(self):
        """Cancela un pago AE360 en in_process que quedó sin cerrar la factura."""
        self.ensure_one()
        payment = self.sudo()
        if payment.state not in ("draft", "in_process"):
            return False
        account_types = payment._get_valid_payment_account_types()
        if payment.move_id:
            reconciled = payment.move_id.line_ids.filtered(
                lambda line: line.account_id.account_type in account_types and line.reconciled
            )
            if reconciled:
                reconciled.remove_move_reconcile()
            if payment.move_id.state == "posted":
                payment.move_id.button_draft()
            if payment.move_id.state != "cancel":
                payment.move_id.button_cancel()
        if payment.state in ("draft", "in_process"):
            payment.action_cancel()
        return payment.state == "canceled"

    ae360_custom_payment_type_id = fields.Many2one(
        comodel_name="ae360.custom.payment.type",
        string="Medio de pago AE360",
        copy=False,
        ondelete="set null",
    )
    ae360_payment_reference = fields.Char(
        string="Referencia de pago",
        copy=False,
    )
    ae360_cash_amount_received = fields.Monetary(
        string="Efectivo recibido",
        currency_field="currency_id",
        copy=False,
    )
    ae360_cash_change = fields.Monetary(
        string="Vuelto",
        currency_field="currency_id",
        copy=False,
    )
    ae360_is_custom_payment = fields.Boolean(
        string="Pago AE360",
        copy=False,
    )
    ae360_cash_session_id = fields.Many2one(
        comodel_name="ae360.cash.session",
        string="Sesión de caja",
        copy=False,
        ondelete="restrict",
        index=True,
    )
    ae360_collected_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Cobrado por",
        copy=False,
        default=lambda self: self.env.user,
    )
