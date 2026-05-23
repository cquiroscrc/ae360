Carpeta contenedora de addons desarrollados por AE360.

Actualmente incluye:
- ae360
- ae360_fe
- ae360_fe_reception
- ae360_fe_pos

Nota operativa:
La ruta esperada en Odoo es /opt/odoo/custom_addons/ae360 dentro del addons_path.

Pruebas de la librería cr_fe_services (pytest, sin levantar Odoo):
  pip install -r requirements-dev.txt
  ./scripts/run_cr_fe_library_tests.sh

El addon opcional custom_home_menu mejora el branding del menú inicio; AE360 ya no lo exige.
