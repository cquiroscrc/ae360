# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Ae360CashSessionCloseWizard(models.TransientModel):
    _name = "ae360.cash.session.close.wizard"
    _description = "Cerrar sesión de caja AE360"

    session_id = fields.Many2one(
        comodel_name="ae360.cash.session",
        string="Sesión",
        required=True,
        readonly=True,
    )
    currency_id = fields.Many2one(related="session_id.currency_id")
    cash_theoretical = fields.Monetary(
        related="session_id.cash_theoretical",
        currency_field="currency_id",
    )
    cash_counted = fields.Float(
        string="Efectivo contado",
        digits=(16, 2),
        required=True,
    )
    cash_difference = fields.Monetary(
        string="Diferencia",
        currency_field="currency_id",
        compute="_compute_difference",
    )
    closing_notes = fields.Text(string="Notas de cierre")
    total_payments = fields.Monetary(
        related="session_id.total_payments",
        currency_field="currency_id",
    )
    payment_count = fields.Integer(related="session_id.payment_count")

    @api.depends("cash_counted", "cash_theoretical")
    def _compute_difference(self):
        for wizard in self:
            wizard.cash_difference = (wizard.cash_counted or 0.0) - (
                wizard.cash_theoretical or 0.0
            )

    def action_close_session(self):
        self.ensure_one()
        session = self.session_id
        if session.state != "open":
            raise UserError(_("La sesión ya no está abierta."))

        company = session.company_id
        tolerance = company.ae360_cash_diff_tolerance or 0.0
        diff = abs(self.cash_difference or 0.0)
        if (
            diff > tolerance
            and not self.env.user.has_group("ae360_cash_register.group_cash_manager")
        ):
            raise UserError(
                _(
                    "La diferencia de efectivo (%(diff)s) supera la tolerancia permitida "
                    "(%(tol)s). Un supervisor debe cerrar la caja."
                )
                % {
                    "diff": session.currency_id.format(diff),
                    "tol": session.currency_id.format(tolerance),
                }
            )

        session.write(
            {
                "state": "closed",
                "cash_counted": self.cash_counted,
                "closing_notes": self.closing_notes,
                "closed_at": fields.Datetime.now(),
            }
        )
        return session.action_print_z_report()
