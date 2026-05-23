# Changelog — AE360

## 19.0.1.0.0

- Eliminada dependencia obligatoria de `custom_home_menu` en `ae360`.
- Imports de la librería FE vía `odoo.addons.ae360_fe.cr_fe_services` (sin `sys.modules`).
- Mejoras de robustez: validación de VAT, tipo de cambio CRC, logging con traceback.
- `l10n_cr_fe_tipo_comprobante` como `Selection`; restricción SQL en `fe.reception` (clave + compañía).
- CABYS: búsqueda por nombre sin `name_get` obsoleto.
- Pruebas: script `scripts/run_cr_fe_library_tests.sh` para pytest aislado; tests Odoo en `ae360_fe/tests/`.
- Documentación README por módulo, `requirements-dev.txt`, descripciones `static/description/`.