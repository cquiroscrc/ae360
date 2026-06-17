# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class Ae360CashSession(models.Model):
    _name = "ae360.cash.session"
    _description = "Sesión de caja AE360"
    _order = "opened_at desc, id desc"

    SESSION_STATES = [
        ("opening", "Apertura"),
        ("open", "Abierta"),
        ("closing", "En cierre"),
        ("closed", "Cerrada"),
    ]
    # Odoo 19: account.payment usa in_process/paid, no posted.
    _PAYMENT_STATES_COBRADOS = ("in_process", "paid")

    name = fields.Char(string="Referencia", readonly=True, copy=False, default="/")
    state = fields.Selection(
        selection=SESSION_STATES,
        string="Estado",
        default="opening",
        required=True,
        readonly=True,
    )
    register_id = fields.Many2one(
        comodel_name="ae360.cash.register",
        string="Caja",
        required=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(related="register_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Cajero",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
    )
    cash_journal_id = fields.Many2one(related="register_id.cash_journal_id", store=True)
    cash_opening = fields.Monetary(
        string="Efectivo inicial",
        currency_field="currency_id",
        readonly=True,
    )
    cash_theoretical = fields.Monetary(
        string="Efectivo teórico",
        currency_field="currency_id",
        compute="_compute_totals",
    )
    cash_counted = fields.Monetary(
        string="Efectivo contado",
        currency_field="currency_id",
        readonly=True,
    )
    cash_difference = fields.Monetary(
        string="Diferencia",
        currency_field="currency_id",
        compute="_compute_totals",
    )
    opened_at = fields.Datetime(string="Apertura", readonly=True)
    closed_at = fields.Datetime(string="Cierre", readonly=True)
    opening_notes = fields.Text(string="Notas de apertura", readonly=True)
    closing_notes = fields.Text(string="Notas de cierre", readonly=True)
    payment_ids = fields.One2many(
        comodel_name="account.payment",
        inverse_name="ae360_cash_session_id",
        string="Pagos",
        readonly=True,
    )
    move_ids = fields.One2many(
        comodel_name="ae360.cash.session.move",
        inverse_name="session_id",
        string="Movimientos de efectivo",
        readonly=True,
    )
    payment_count = fields.Integer(compute="_compute_totals")
    total_payments = fields.Monetary(
        string="Total cobrado",
        currency_field="currency_id",
        compute="_compute_totals",
    )

    @api.depends(
        "state",
        "cash_opening",
        "cash_counted",
        "payment_ids.amount",
        "payment_ids.ae360_cash_amount_received",
        "payment_ids.ae360_cash_change",
        "move_ids.amount",
    )
    def _compute_totals(self):
        for session in self:
            payments = session.payment_ids.filtered(
                lambda p: p.state in session._PAYMENT_STATES_COBRADOS
            )
            session.payment_count = len(payments)
            session.total_payments = sum(payments.mapped("amount"))

            cash_in = sum(
                (p.ae360_cash_amount_received or p.amount) - (p.ae360_cash_change or 0.0)
                for p in payments
                if p.ae360_custom_payment_type_id and p.ae360_custom_payment_type_id.is_cash
            )
            cash_moves = sum(session.move_ids.mapped("amount"))
            session.cash_theoretical = (
                (session.cash_opening or 0.0) + cash_in + cash_moves
            )
            if session.cash_counted:
                session.cash_difference = session.cash_counted - session.cash_theoretical
            else:
                session.cash_difference = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "ae360.cash.session"
                ) or "/"
        return super().create(vals_list)

    @api.model
    def _ae360_get_open_session(self, user=None, register=None):
        user = user or self.env.user
        register = register or self.env["ae360.cash.register"]._ae360_get_default_for_user(
            user=user
        )
        if not register:
            return self.browse()
        domain = [
            ("register_id", "=", register.id),
            ("state", "=", "open"),
        ]
        if register.session_mode == "per_user":
            domain.append(("user_id", "=", user.id))
        return self.search(domain, limit=1)

    @api.model
    def _ae360_require_open_session(self, user=None, register=None):
        session = self._ae360_get_open_session(user=user, register=register)
        if not session:
            raise UserError(
                _("Debe abrir caja antes de registrar pagos. Vaya a Cajas AE360 → Abrir caja.")
            )
        return session

    def _ae360_last_closed_session(self):
        self.ensure_one()
        return self.search(
            [
                ("register_id", "=", self.register_id.id),
                ("state", "=", "closed"),
            ],
            order="closed_at desc, id desc",
            limit=1,
        )

    def action_open_session_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Abrir caja"),
            "res_model": "ae360.cash.session.open.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_register_id": self.register_id.id
                if self.register_id
                else self.env["ae360.cash.register"]
                ._ae360_get_default_for_user()
                .id,
            },
        }

    def action_close_session_wizard(self):
        self.ensure_one()
        if self.state != "open":
            raise UserError(_("Solo puede cerrar una sesión abierta."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Cerrar caja"),
            "res_model": "ae360.cash.session.close.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_session_id": self.id},
        }

    def action_print_z_report(self):
        self.ensure_one()
        return self.env.ref(
            "ae360_cash_register.action_report_session_z"
        ).report_action(self)

    def action_view_payments(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Pagos de la sesión"),
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("ae360_cash_session_id", "=", self.id)],
        }

    @api.model
    def action_open_my_session(self):
        session = self._ae360_get_open_session()
        if session:
            return {
                "type": "ir.actions.act_window",
                "name": _("Mi sesión de caja"),
                "res_model": "ae360.cash.session",
                "res_id": session.id,
                "view_mode": "form",
                "target": "current",
            }
        register = self.env["ae360.cash.register"]._ae360_get_default_for_user()
        return {
            "type": "ir.actions.act_window",
            "name": _("Abrir caja"),
            "res_model": "ae360.cash.session.open.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_register_id": register.id if register else False},
        }

    def _ae360_get_payment_summary(self):
        self.ensure_one()
        summary = {}
        for payment in self.payment_ids.filtered(
            lambda p: p.state in self._PAYMENT_STATES_COBRADOS
        ):
            key = payment.ae360_custom_payment_type_id
            if key not in summary:
                summary[key] = {"amount": 0.0, "count": 0}
            summary[key]["amount"] += payment.amount
            summary[key]["count"] += 1
        return summary

    def _ae360_get_invoices_summary(self):
        self.ensure_one()
        invoices = {}
        for payment in self.payment_ids.filtered(
            lambda p: p.state in self._PAYMENT_STATES_COBRADOS
        ):
            for invoice in payment.reconciled_invoice_ids:
                if invoice.id not in invoices:
                    invoices[invoice.id] = {
                        "invoice": invoice,
                        "amount": 0.0,
                    }
                invoices[invoice.id]["amount"] += payment.amount
        return list(invoices.values())


class Ae360CashSessionMove(models.Model):
    _name = "ae360.cash.session.move"
    _description = "Movimiento de efectivo en sesión"
    _order = "id desc"

    session_id = fields.Many2one(
        comodel_name="ae360.cash.session",
        required=True,
        ondelete="cascade",
    )
    name = fields.Char(string="Motivo", required=True)
    amount = fields.Monetary(
        string="Monto",
        currency_field="currency_id",
        required=True,
        help="Positivo = entrada de efectivo; negativo = salida.",
    )
    currency_id = fields.Many2one(related="session_id.currency_id")
