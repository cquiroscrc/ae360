# -*- coding: utf-8 -*-
from .hooks import pre_init_hook
from . import models


def post_init_hook(env):
    env["ae360.custom.payment.type"]._ae360_create_default_types()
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
