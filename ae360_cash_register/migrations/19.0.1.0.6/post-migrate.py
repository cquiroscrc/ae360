# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Seed default cash registers for upgrades from ae360_custom_payment."""
    from odoo import api, SUPERUSER_ID

    env = api.Environment(cr, SUPERUSER_ID, {})
    Register = env["ae360.cash.register"].sudo()
    for company in env["res.company"].search([]):
        if company.ae360_default_cash_register_id:
            continue
        journal = env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "cash")],
            limit=1,
        )
        if not journal:
            continue
        register = Register.create(
            {
                "name": "Caja principal",
                "company_id": company.id,
                "cash_journal_id": journal.id,
            }
        )
        company.ae360_default_cash_register_id = register.id
