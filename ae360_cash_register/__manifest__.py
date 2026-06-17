# -*- coding: utf-8 -*-
{
    "name": "AE360 - Cajas",
    "summary": "Cobro mixto en facturas, sesiones de caja, roles y cierres con reporte Z",
    "description": """
        Cajas AE360:
        - Pagos mixtos en facturas (efectivo, tarjeta, SINPE, cheque…)
        - Sesiones de caja con apertura y cierre
        - Roles cobrador / cajero / supervisor
        - Cola de facturas por cobrar
        - Reporte Z de cierre
    """,
    "author": "AE360",
    "website": "https://www.ae360.pro",
    "category": "Accounting/Accounting",
    "version": "19.0.1.0.43",
    "license": "LGPL-3",
    "depends": ["account", "ae360"],
    "data": [
        "security/ae360_cash_register_security.xml",
        "security/ir.model.access.csv",
        "data/ae360_cash_register_demo.xml",
        "views/ae360_custom_payment_type_views.xml",
        "views/ae360_cash_register_views.xml",
        "views/ae360_cash_session_views.xml",
        "views/ae360_invoice_payment_wizard_views.xml",
        "views/account_payment_views.xml",
        "views/account_move_views.xml",
        "views/account_move_cashier_views.xml",
        "views/res_config_settings_cleanup.xml",
        "views/menu_views.xml",
        "views/ae360_dashboard_menus.xml",
        "wizard/ae360_cash_session_open_wizard_views.xml",
        "wizard/ae360_cash_session_close_wizard_views.xml",
        "reports/report_session_z.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ae360_cash_register/static/src/xml/payment_type_buttons.xml",
            "ae360_cash_register/static/src/xml/invoices_to_validate_list.xml",
            "ae360_cash_register/static/src/js/payment_amount_field.js",
            "ae360_cash_register/static/src/js/payment_type_buttons.js",
            "ae360_cash_register/static/src/js/invoices_to_validate_list.js",
            "ae360_cash_register/static/src/js/payment_progress_pipeline.js",
            "ae360_cash_register/static/src/js/payment_progress_modal.js",
            "ae360_cash_register/static/src/js/payment_progress_service.js",
            "ae360_cash_register/static/src/js/payment_progress.js",
            "ae360_cash_register/static/src/js/account_move_form.js",
            "ae360_cash_register/static/src/xml/payment_progress.xml",
            "ae360_cash_register/static/src/scss/payment_wizard.scss",
            "ae360_cash_register/static/src/scss/payment_progress.scss",
            "ae360_cash_register/static/src/scss/invoices_to_validate_list.scss",
        ],
    },
    "post_init_hook": "post_init_hook",
    "pre_init_hook": "pre_init_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
