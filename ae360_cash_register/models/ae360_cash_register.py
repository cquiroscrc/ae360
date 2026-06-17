# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class Ae360CashRegister(models.Model):
    _name = "ae360.cash.register"
    _description = "Caja física AE360"
    _order = "company_id, sequence, name, id"

    name = fields.Char(string="Nombre", required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    cash_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Diario de efectivo",
        required=True,
        domain="[('company_id', '=', company_id), ('type', '=', 'cash')]",
    )
    user_ids = fields.Many2many(
        comodel_name="res.users",
        string="Usuarios autorizados",
        help="Opcional. Si está vacío, cualquier cobrador/cajero de la compañía puede usar esta caja.",
    )
    session_mode = fields.Selection(
        selection=[
            ("per_user", "Una sesión abierta por usuario"),
            ("per_register", "Una sesión abierta por caja"),
        ],
        string="Modo de sesión",
        default="per_user",
        required=True,
    )
    session_ids = fields.One2many(
        comodel_name="ae360.cash.session",
        inverse_name="register_id",
        string="Sesiones",
    )
    open_session_id = fields.Many2one(
        comodel_name="ae360.cash.session",
        compute="_compute_open_session",
        string="Sesión abierta",
    )

    @api.depends("session_ids.state")
    def _compute_open_session(self):
        for register in self:
            register.open_session_id = register.session_ids.filtered(
                lambda session: session.state == "open"
            )[:1]

    @api.constrains("cash_journal_id", "company_id")
    def _check_journal_company(self):
        for register in self:
            if (
                register.cash_journal_id
                and register.cash_journal_id.company_id != register.company_id
            ):
                raise ValidationError(
                    _("El diario de efectivo debe pertenecer a la misma compañía que la caja.")
                )

    @api.model
    def _ae360_get_default_for_user(self, user=None, company=None):
        user = user or self.env.user
        company = company or self.env.company
        register = company.ae360_default_cash_register_id
        if register and register.company_id == company:
            return register
        return self.search([("company_id", "=", company.id), ("active", "=", True)], limit=1)
