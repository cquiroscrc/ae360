# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Ae360CashSessionOpenWizard(models.TransientModel):
    _name = "ae360.cash.session.open.wizard"
    _description = "Abrir sesión de caja AE360"

    register_id = fields.Many2one(
        comodel_name="ae360.cash.register",
        string="Caja",
        required=True,
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    cash_opening = fields.Float(
        string="Efectivo inicial contado",
        digits=(16, 2),
        required=True,
    )
    opening_notes = fields.Text(string="Notas")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        register = self.env["ae360.cash.register"]._ae360_get_default_for_user()
        if register and "register_id" in fields_list:
            res["register_id"] = register.id
            last_session = self.env["ae360.cash.session"].search(
                [
                    ("register_id", "=", register.id),
                    ("state", "=", "closed"),
                ],
                order="closed_at desc, id desc",
                limit=1,
            )
            if last_session and "cash_opening" in fields_list:
                res["cash_opening"] = last_session.cash_counted or 0.0
        return res

    def action_open_session(self):
        self.ensure_one()
        register = self.register_id
        Session = self.env["ae360.cash.session"]
        if register.session_mode == "per_register":
            existing = Session.search(
                [
                    ("register_id", "=", register.id),
                    ("state", "=", "open"),
                ],
                limit=1,
            )
            if existing:
                raise UserError(_("Ya existe una sesión abierta para esta caja."))
        elif Session._ae360_get_open_session(register=register):
            raise UserError(_("Ya tiene una sesión de caja abierta."))

        session = self.env["ae360.cash.session"].create(
            {
                "register_id": register.id,
                "user_id": self.env.uid,
                "state": "open",
                "cash_opening": self.cash_opening,
                "opening_notes": self.opening_notes,
                "opened_at": fields.Datetime.now(),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Sesión de caja"),
            "res_model": "ae360.cash.session",
            "res_id": session.id,
            "view_mode": "form",
            "target": "current",
        }
