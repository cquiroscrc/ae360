# -*- coding: utf-8 -*-
{
    "name": "AE360",
    "summary": "AE360: instalador de componentes",
    "description": """
        Instalador inicial AE360 para seleccionar qué componentes desea activar
        en una base de Odoo.

        Componentes disponibles:
        - AE360 - Búsqueda Avanzada (Paticas)
        - AE360 - Administrador de Imágenes
        - AE360 - Impresión
        - AE360 - Facturación Electrónica Costa Rica
        - AE360 - Recepción de Comprobantes Costa Rica
        - AE360 - Licenciamiento
    """,
    "author": "AE360",
    "website": "https://www.ae360.pro",
    "category": "Productivity",
    "version": "19.0.1.0.5",
    "license": "LGPL-3",
    "depends": [
        "base",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/ae360_installer_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
