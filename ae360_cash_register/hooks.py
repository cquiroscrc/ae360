# -*- coding: utf-8 -*-
import json


def pre_init_hook(env):
    """Renombra ae360_custom_payment → ae360_cash_register en bases existentes."""
    cr = env.cr
    cr.execute(
        "SELECT 1 FROM ir_module_module WHERE name = %s LIMIT 1",
        ("ae360_custom_payment",),
    )
    if not cr.fetchone():
        return

    cr.execute(
        """
        SELECT id FROM ir_module_module
         WHERE name = 'ae360_cash_register' AND state = 'uninstalled'
         LIMIT 1
        """
    )
    ghost = cr.fetchone()
    if ghost:
        ghost_id = ghost[0]
        cr.execute(
            "DELETE FROM ir_module_module_dependency WHERE module_id = %s",
            (ghost_id,),
        )
        cr.execute("DELETE FROM ir_module_module WHERE id = %s", (ghost_id,))

    cr.execute(
        """
        UPDATE ir_module_module
           SET name = 'ae360_cash_register',
               state = CASE WHEN state = 'installed' THEN 'to upgrade' ELSE state END
         WHERE name = 'ae360_custom_payment'
        """
    )
    shortdesc = json.dumps({"en_US": "AE360 - Cajas", "es_CR": "AE360 - Cajas"})
    summary = json.dumps(
        {
            "en_US": "Invoice payments, cash sessions and Z reports",
            "es_CR": "Cobro en facturas, sesiones de caja y cierres",
        }
    )
    cr.execute(
        """
        UPDATE ir_module_module
           SET shortdesc = %s::jsonb,
               summary = %s::jsonb
         WHERE name = 'ae360_cash_register'
        """,
        (shortdesc, summary),
    )
    cr.execute(
        """
        UPDATE ir_model_data
           SET module = 'ae360_cash_register'
         WHERE module = 'ae360_custom_payment'
        """
    )
    cr.execute(
        """
        UPDATE ir_asset
           SET path = REPLACE(path, 'ae360_custom_payment', 'ae360_cash_register')
         WHERE path LIKE '%ae360_custom_payment%'
        """
    )
