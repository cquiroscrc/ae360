# -*- coding: utf-8 -*-


def migrate(cr, version):
    cr.execute(
        """
        UPDATE ir_module_module
           SET name = 'ae360_cash_register',
               state = CASE WHEN state = 'installed' THEN 'to upgrade' ELSE state END
         WHERE name = 'ae360_custom_payment'
        """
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
