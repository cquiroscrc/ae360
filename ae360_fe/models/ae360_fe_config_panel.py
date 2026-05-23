# -*- coding: utf-8 -*-
"""API de lectura/escritura para la configuración FE en el dashboard (sin res.config.settings)."""

import base64
import json
import logging
from collections import Counter
from datetime import datetime, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.ae360_fe.cr_fe_services.hacienda_client import obtener_informe_monitoreo_hacienda

CAMPOS_COMPANIA_PANEL = (
    "l10n_cr_fe_habilitado",
    "l10n_cr_fe_ambiente",
    "l10n_cr_fe_usuario_atv",
    "l10n_cr_fe_contrasena_atv",
    "l10n_cr_fe_waf_cookie",
)

CAMPOS_EMISOR_COMPANIA = (
    "country_id",
    "l10n_cr_fe_cedula_tipo",
    "vat",
    "l10n_cr_fe_actividad_id",
    "l10n_cr_fe_actividad",
    "l10n_cr_fe_sucursal",
    "l10n_cr_fe_terminal",
    "l10n_cr_ubicacion_provincia_id",
    "l10n_cr_ubicacion_canton_id",
    "l10n_cr_ubicacion_distrito_id",
    "l10n_cr_barrio_id",
    "l10n_cr_provincia",
    "l10n_cr_canton",
    "l10n_cr_distrito",
    "l10n_cr_barrio",
    "l10n_cr_fe_timeout",
    "l10n_cr_fe_max_reintentos",
    "l10n_cr_fe_validar_xml_xsd",
)

_logger = logging.getLogger(__name__)


class Ae360FeConfigPanel(models.AbstractModel):
    _name = "ae360.fe.config.panel"
    _description = "Panel configuración FE (dashboard AE360 FE)"

    def _usuario_puede_panel_fe(self):
        usuario = self.env.user
        return usuario.has_group("base.group_system") or usuario.has_group(
            "account.group_account_manager"
        ) or usuario.has_group("account.group_account_invoice")

    def _lista_paises_para_selector(self):
        return self.env["res.country"].sudo().search_read(
            [],
            ["id", "name"],
            order="name",
            limit=400,
        )

    def _valores_emisor_para_panel(self, compania):
        comp_sudo = compania.sudo()
        pais = compania.country_id
        return {
            "country_id": pais.id if pais else False,
            "l10n_cr_fe_cedula_tipo": compania.l10n_cr_fe_cedula_tipo or "02",
            "vat": (compania.vat or "").strip(),
            "l10n_cr_fe_actividad_id": compania.l10n_cr_fe_actividad_id.id
            if compania.l10n_cr_fe_actividad_id
            else False,
            "l10n_cr_fe_actividad_id_display_name": compania.l10n_cr_fe_actividad_id.display_name
            if compania.l10n_cr_fe_actividad_id
            else False,
            "l10n_cr_fe_actividad": (compania.l10n_cr_fe_actividad or "").strip(),
            "l10n_cr_fe_sucursal": int(compania.l10n_cr_fe_sucursal or 1),
            "l10n_cr_fe_terminal": int(compania.l10n_cr_fe_terminal or 1),
            "l10n_cr_ubicacion_provincia_id": compania.l10n_cr_ubicacion_provincia_id.id
            if compania.l10n_cr_ubicacion_provincia_id
            else False,
            "l10n_cr_ubicacion_provincia_id_display_name": compania.l10n_cr_ubicacion_provincia_id.display_name
            if compania.l10n_cr_ubicacion_provincia_id
            else False,
            "l10n_cr_ubicacion_canton_id": compania.l10n_cr_ubicacion_canton_id.id
            if compania.l10n_cr_ubicacion_canton_id
            else False,
            "l10n_cr_ubicacion_canton_id_display_name": compania.l10n_cr_ubicacion_canton_id.display_name
            if compania.l10n_cr_ubicacion_canton_id
            else False,
            "l10n_cr_ubicacion_distrito_id": compania.l10n_cr_ubicacion_distrito_id.id
            if compania.l10n_cr_ubicacion_distrito_id
            else False,
            "l10n_cr_ubicacion_distrito_id_display_name": compania.l10n_cr_ubicacion_distrito_id.display_name
            if compania.l10n_cr_ubicacion_distrito_id
            else False,
            "l10n_cr_barrio_id": compania.l10n_cr_barrio_id.id if compania.l10n_cr_barrio_id else False,
            "l10n_cr_barrio_id_display_name": compania.l10n_cr_barrio_id.display_name
            if compania.l10n_cr_barrio_id
            else False,
            "l10n_cr_provincia": (compania.l10n_cr_provincia or "").strip() or "1",
            "l10n_cr_canton": (compania.l10n_cr_canton or "").strip() or "01",
            "l10n_cr_distrito": (compania.l10n_cr_distrito or "").strip() or "01",
            "l10n_cr_barrio": (compania.l10n_cr_barrio or "").strip(),
            "l10n_cr_fe_timeout": int(compania.l10n_cr_fe_timeout or 10),
            "l10n_cr_fe_max_reintentos": int(compania.l10n_cr_fe_max_reintentos or 3),
            "l10n_cr_fe_validar_xml_xsd": bool(compania.l10n_cr_fe_validar_xml_xsd),
            "l10n_cr_fe_certificado_registrado": bool(compania._l10n_cr_fe_certificado_raw_para_crypto()),
            "l10n_cr_fe_certificado_tamano_bytes": compania._l10n_cr_fe_certificado_tamano_bytes(),
            "hay_pin_certificado_guardada": bool((comp_sudo.l10n_cr_fe_pin_certificado or "").strip()),
            "l10n_cr_fe_certificado_fname": (comp_sudo.l10n_cr_fe_certificado_fname or "").strip(),
            "l10n_cr_fe_cert_vencimiento": comp_sudo.l10n_cr_fe_cert_vencimiento
            and fields.Date.to_string(comp_sudo.l10n_cr_fe_cert_vencimiento)
            or "",
            "l10n_cr_fe_cert_subject": (comp_sudo.l10n_cr_fe_cert_subject or "").strip(),
            "l10n_cr_fe_cert_metadatos_servidor_ok": bool(
                comp_sudo.l10n_cr_fe_cert_vencimiento
                and (comp_sudo.l10n_cr_fe_cert_subject or "").strip()
                and not (comp_sudo.l10n_cr_fe_cert_subject or "").strip().startswith("Error:")
            ),
            "lista_paises": self._lista_paises_para_selector(),
            "lista_tipo_identificacion_cr": self.env[
                "l10n_cr.codigo_catalogo_fe"
            ].opciones_panel_por_clave_familia("tipo_identificacion_cr"),
        }

    @api.model
    def obtener_opciones_ubicacion_fe(self, provincia_id=None, canton_id=None, distrito_id=None):
        """Listas para selects en cascada (provincia → cantón → distrito → barrio)."""
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para la configuración FE del panel."))
        provincias = self.env["l10n_cr.ubicacion.provincia"].sudo().search_read(
            [],
            ["id", "nombre", "codigo"],
            order="codigo",
            limit=500,
        )
        cantones = []
        if provincia_id:
            try:
                pid = int(provincia_id)
            except (TypeError, ValueError):
                pid = 0
            if pid:
                cantones = self.env["l10n_cr.ubicacion.canton"].sudo().search_read(
                    [("provincia_id", "=", pid)],
                    ["id", "nombre", "codigo"],
                    order="codigo",
                    limit=500,
                )
        distritos = []
        if canton_id:
            try:
                cid = int(canton_id)
            except (TypeError, ValueError):
                cid = 0
            if cid:
                distritos = self.env["l10n_cr.ubicacion.distrito"].sudo().search_read(
                    [("canton_id", "=", cid)],
                    ["id", "nombre", "codigo"],
                    order="codigo",
                    limit=500,
                )
        barrios = []
        if distrito_id:
            try:
                did = int(distrito_id)
            except (TypeError, ValueError):
                did = 0
            if did:
                barrios = self.env["l10n_cr.ubicacion.barrio"].sudo().search_read(
                    [("distrito_id", "=", did)],
                    ["id", "nombre", "codigo"],
                    order="codigo",
                    limit=800,
                )
        return {
            "provincias": provincias,
            "cantones": cantones,
            "distritos": distritos,
            "barrios": barrios,
        }

    @api.model
    def obtener_valores_panel(self):
        """Devuelve valores actuales para el formulario del dashboard."""
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para la configuración FE del panel."))
        compania = self.env.company
        if compania not in self.env.companies:
            raise AccessError(_("La compañía activa no está permitida para su usuario."))
        es_sistema = self.env.user.has_group("base.group_system")
        resultado = {
            "l10n_cr_fe_habilitado": bool(compania.l10n_cr_fe_habilitado),
            "l10n_cr_fe_ambiente": compania.l10n_cr_fe_ambiente or "staging",
            "l10n_cr_fe_usuario_atv": (compania.l10n_cr_fe_usuario_atv or "").strip(),
            "muestra_catalogos_admin": False,
            "muestra_contrasena_atv_en_panel": es_sistema,
            "hay_contrasena_atv_guardada": False,
            "hay_cookie_waf_guardada": False,
            "l10n_cr_fe_contrasena_atv": "",
            "l10n_cr_fe_waf_cookie": "",
        }
        resultado.update(self._valores_emisor_para_panel(compania))
        if es_sistema:
            resultado["l10n_cr_fe_contrasena_atv"] = (compania.sudo().l10n_cr_fe_contrasena_atv or "")
            resultado["l10n_cr_fe_waf_cookie"] = (compania.sudo().l10n_cr_fe_waf_cookie or "").strip()
            resultado["hay_cookie_waf_guardada"] = bool(resultado["l10n_cr_fe_waf_cookie"])
        else:
            resultado["hay_contrasena_atv_guardada"] = bool(
                (compania.sudo().l10n_cr_fe_contrasena_atv or "").strip()
            )
        if es_sistema:
            resultado["muestra_catalogos_admin"] = True
            icp = self.env["ir.config_parameter"].sudo()
            resultado["ae360_fe_cabys_source_url"] = icp.get_param("ae360_fe.cabys_source_url") or ""
            resultado["ae360_fe_ubicacion_cr_codificacion_url"] = (
                icp.get_param("ae360_fe.ubicacion_cr_codificacion_url") or ""
            )
            timeout_raw = icp.get_param("ae360_fe.ubicacion_cr_sync_timeout", "120")
            try:
                resultado["ae360_fe_ubicacion_cr_sync_timeout"] = int(timeout_raw)
            except (TypeError, ValueError):
                resultado["ae360_fe_ubicacion_cr_sync_timeout"] = 120
            sync_raw = (icp.get_param("ae360_fe.ubicacion_cr_sync_enabled", "True") or "True").lower()
            resultado["ae360_fe_ubicacion_cr_sync_enabled"] = sync_raw in ("1", "true", "yes")
            resultado["ae360_fe_ciiu_correspondencia_url"] = (
                icp.get_param("ae360_fe.ciiu_correspondencia_url") or ""
            )
        return resultado

    def _normalizar_id_m2o(self, valor):
        if valor in (False, None, "", 0, "0"):
            return False
        try:
            return int(valor)
        except (TypeError, ValueError):
            return False

    @api.model
    def guardar_valores_panel(self, valores):
        """Persiste cambios desde el dashboard (compañía + parámetros globales si es admin)."""
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para la configuración FE del panel."))
        if not isinstance(valores, dict):
            raise AccessError(_("Datos inválidos."))
        compania = self.env.company
        if compania not in self.env.companies:
            raise AccessError(_("La compañía activa no está permitida para su usuario."))
        es_sistema = self.env.user.has_group("base.group_system")
        valores_compania = {}
        for nombre_campo in CAMPOS_COMPANIA_PANEL:
            if nombre_campo not in valores:
                continue
            if nombre_campo in ("l10n_cr_fe_contrasena_atv", "l10n_cr_fe_waf_cookie") and not es_sistema:
                continue
            if nombre_campo == "l10n_cr_fe_waf_cookie":
                valores_compania[nombre_campo] = (valores.get(nombre_campo) or "").strip() or False
                continue
            valores_compania[nombre_campo] = valores[nombre_campo]
        for nombre_campo in CAMPOS_EMISOR_COMPANIA:
            if nombre_campo not in valores:
                continue
            if nombre_campo == "country_id":
                valores_compania["country_id"] = self._normalizar_id_m2o(valores.get("country_id"))
                continue
            if nombre_campo.endswith("_id"):
                valores_compania[nombre_campo] = self._normalizar_id_m2o(valores.get(nombre_campo))
                continue
            if nombre_campo in ("l10n_cr_fe_sucursal", "l10n_cr_fe_terminal", "l10n_cr_fe_timeout", "l10n_cr_fe_max_reintentos"):
                try:
                    valores_compania[nombre_campo] = int(valores.get(nombre_campo))
                except (TypeError, ValueError):
                    continue
                continue
            if nombre_campo == "l10n_cr_fe_validar_xml_xsd":
                valores_compania[nombre_campo] = bool(valores.get(nombre_campo))
                continue
            valores_compania[nombre_campo] = valores.get(nombre_campo)

        if es_sistema:
            if valores.get("l10n_cr_fe_certificado_limpiar"):
                valores_compania["l10n_cr_fe_certificado"] = False
                valores_compania["l10n_cr_fe_certificado_fname"] = False
                valores_compania["l10n_cr_fe_pin_certificado"] = False
            else:
                b64 = (valores.get("l10n_cr_fe_certificado_base64") or "").strip()
                if b64:
                    try:
                        bytes_crudos = base64.b64decode(b64)
                    except (TypeError, ValueError, base64.binascii.Error) as exc:
                        raise AccessError(_("El certificado .p12 no es un Base64 válido.")) from exc
                    Company = self.env["res.company"]
                    bytes_norm = Company._l10n_cr_fe_normalizar_certificado_binario(bytes_crudos)
                    if not bytes_norm or not Company._l10n_cr_fe_certificado_parece_der_pkcs12(bytes_norm):
                        raise UserError(
                            _("El archivo .p12 está vacío o no se reconoce como PKCS#12 válido.")
                        )
                    pin_prueba = (
                        (valores.get("l10n_cr_fe_pin_certificado") or "").strip()
                        or (compania.sudo().l10n_cr_fe_pin_certificado or "").strip()
                    )
                    if not pin_prueba:
                        raise UserError(
                            _("Indique el PIN del certificado para guardar el archivo .p12.")
                        )
                    metadatos = Company._l10n_cr_fe_metadata_certificado_p12(
                        bytes_norm,
                        pin_prueba,
                    )
                    if not metadatos.get("ok"):
                        raise UserError(
                            metadatos.get("mensaje_error")
                            or _("No se pudo validar el .p12 con el PIN indicado.")
                        )
                    # Odoo Binary (attachment): ``datas`` debe ir en Base64; DER crudo se corrompe al guardar.
                    valores_compania["l10n_cr_fe_certificado"] = base64.b64encode(bytes_norm)
                if "l10n_cr_fe_certificado_fname" in valores:
                    valores_compania["l10n_cr_fe_certificado_fname"] = (
                        valores.get("l10n_cr_fe_certificado_fname") or ""
                    ).strip() or False
                if "l10n_cr_fe_pin_certificado" in valores:
                    pin_bruto = valores.get("l10n_cr_fe_pin_certificado")
                    if pin_bruto in (None, False):
                        pass
                    else:
                        pin_str = str(pin_bruto).strip()
                        if pin_str:
                            valores_compania["l10n_cr_fe_pin_certificado"] = pin_str

        if valores_compania:
            compania.write(valores_compania)
        if es_sistema:
            icp = self.env["ir.config_parameter"].sudo()
            if "ae360_fe_cabys_source_url" in valores:
                icp.set_param(
                    "ae360_fe.cabys_source_url",
                    (valores.get("ae360_fe_cabys_source_url") or "").strip() or "",
                )
            if "ae360_fe_ubicacion_cr_codificacion_url" in valores:
                icp.set_param(
                    "ae360_fe.ubicacion_cr_codificacion_url",
                    (valores.get("ae360_fe_ubicacion_cr_codificacion_url") or "").strip() or "",
                )
            if "ae360_fe_ubicacion_cr_sync_timeout" in valores:
                try:
                    segundos = int(valores.get("ae360_fe_ubicacion_cr_sync_timeout"))
                except (TypeError, ValueError):
                    segundos = 120
                segundos = max(5, min(segundos, 3600))
                icp.set_param("ae360_fe.ubicacion_cr_sync_timeout", repr(segundos))
            if "ae360_fe_ubicacion_cr_sync_enabled" in valores:
                marcas = valores.get("ae360_fe_ubicacion_cr_sync_enabled")
                icp.set_param(
                    "ae360_fe.ubicacion_cr_sync_enabled",
                    "True" if marcas in (True, "true", "1", 1) else "False",
                )
            if "ae360_fe_ciiu_correspondencia_url" in valores:
                icp.set_param(
                    "ae360_fe.ciiu_correspondencia_url",
                    (valores.get("ae360_fe_ciiu_correspondencia_url") or "").strip() or "",
                )
        return {"ok": True}

    @api.model
    def inspeccionar_certificado_p12_con_pin(self, pin_temporal=None, certificado_base64=None):
        """Devuelve metadatos del .p12 de la compañía activa.

        Si *pin_temporal* viene vacío, se usa el PIN ya guardado en la compañía (solo administrador).
        Si *certificado_base64* se envía, se valida ese contenido (archivo aún no guardado en la compañía).
        """
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(
                _("Solo administradores del sistema pueden consultar o validar el certificado .p12.")
            )
        compania = self.env.company
        if compania not in self.env.companies:
            raise AccessError(_("La compañía activa no está permitida para su usuario."))
        Company = self.env["res.company"]
        pin_raw = "" if pin_temporal in (None, False) else str(pin_temporal)
        pin = pin_raw.strip() or (compania.sudo().l10n_cr_fe_pin_certificado or "").strip()
        if not pin:
            raise UserError(
                _("Escriba el PIN en «PIN del certificado» o guarde el emisor con PIN para validar.")
            )
        b64 = (certificado_base64 or "").strip()
        if b64:
            try:
                bytes_crudos = base64.b64decode(b64)
            except (TypeError, ValueError, base64.binascii.Error) as exc:
                raise UserError(_("El certificado .p12 no es un Base64 válido.")) from exc
            contenido = Company._l10n_cr_fe_normalizar_certificado_binario(bytes_crudos)
            if not contenido:
                return {
                    "ok": False,
                    "mensaje": _("El archivo .p12 está vacío o no se reconoce como PKCS#12 válido."),
                }
            metadatos = Company._l10n_cr_fe_metadata_certificado_p12(contenido, pin)
        else:
            metadatos = compania.sudo().l10n_cr_fe_obtener_metadatos_p12_con_pin(pin)
        if metadatos.get("ok"):
            venc = metadatos.get("vencimiento")
            return {
                "ok": True,
                "asunto": metadatos.get("asunto") or "",
                "emisor": metadatos.get("emisor") or "",
                "vencimiento": fields.Date.to_string(venc) if venc else "",
                "numero_serie": metadatos.get("numero_serie") or "",
            }
        return {
            "ok": False,
            "mensaje": (metadatos.get("mensaje_error") or _("No se pudo leer el certificado.")).strip(),
        }

    @api.model
    def ejecutar_prueba_conexion_fe(self):
        """Delega en la compañía activa (mismo comportamiento que el botón en la ficha)."""
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para probar la conexión FE."))
        compania = self.env.company
        if compania not in self.env.companies:
            raise AccessError(_("La compañía activa no está permitida para su usuario."))
        return compania.action_fe_test_conexion()

    # --------------------------
    # Estado APIs Hacienda (sonda directa idp + api oficiales)
    # --------------------------
    @api.model
    def cron_actualizar_estado_hacienda(self):
        """Cron: refresca cache del estado de APIs FE CR (sin servicios de terceros)."""
        icp = self.env["ir.config_parameter"].sudo()
        try:
            compania = self.env.company.sudo()
            usuario_atv = (compania.l10n_cr_fe_usuario_atv or "").strip()
            contrasena_atv = (compania.l10n_cr_fe_contrasena_atv or "").strip()
            payload = obtener_informe_monitoreo_hacienda(
                timeout=12,
                usuario_atv=usuario_atv or None,
                contrasena_atv=contrasena_atv or None,
                cookie_header=(compania.l10n_cr_fe_waf_cookie or None),
            )
            icp.set_param("ae360_fe.hacienda_status_json", json.dumps(payload))
            icp.set_param("ae360_fe.hacienda_status_ok", "1")
            icp.set_param("ae360_fe.hacienda_status_last_ok", datetime.utcnow().isoformat())
        except Exception as exc:  # noqa: BLE001
            _logger.warning("ae360_fe: no se pudo actualizar estado Hacienda (%s)", exc)
            icp.set_param("ae360_fe.hacienda_status_ok", "0")
            icp.set_param("ae360_fe.hacienda_status_last_error", str(exc))
        return True

    @api.model
    def _leer_cache_estado_hacienda(self):
        icp = self.env["ir.config_parameter"].sudo()
        raw = icp.get_param("ae360_fe.hacienda_status_json")
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except Exception:  # noqa: BLE001
            return {}

    @api.model
    def obtener_estado_hacienda_dashboard(self):
        """Lista amigable para la pestaña panel."""
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para ver estado de Hacienda."))
        data = self._leer_cache_estado_hacienda()
        entornos_cache = list(data.get("entornos") or [])
        muestra_antigua = (
            not data
            or not entornos_cache
            or int(data.get("informe_version") or 0) < 2
            or not isinstance(entornos_cache[0], dict)
            or "login_atv" not in entornos_cache[0]
        )
        if muestra_antigua:
            self.cron_actualizar_estado_hacienda()
            data = self._leer_cache_estado_hacienda()
        entornos = list(data.get("entornos") or [])
        cred_ok = bool(data.get("credenciales_atv_configuradas"))
        texto_aviso = ""
        if not cred_ok:
            texto_aviso = _(
                "No hay credenciales ATV en la compañía activa. "
                "Configúrelas en la app AE360 FE, pestaña «Credenciales». "
                "La contraseña ATV solo la puede ver o guardar el administrador del sistema."
            )
        return {
            "fuente": data.get("fuente") or "directo_comprobanteselectronicos_go_cr",
            "credenciales_atv_configuradas": cred_ok,
            "texto_aviso": texto_aviso,
            "entornos": entornos,
            "url_documentacion": "https://www.hacienda.go.cr/docs",
        }

    # --------------------------
    # Pestañas nuevas dashboard
    # --------------------------
    @api.model
    def obtener_resumen_operativo_dashboard(self):
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para ver resumen operativo."))
        move_model = self.env["account.move"].sudo()
        hoy = fields.Date.context_today(self)
        base = [
            ("move_type", "in", ["out_invoice", "out_refund"]),
            ("invoice_date", "=", hoy),
        ]
        enviado = move_model.search_count(
            base
            + [
                (
                    "l10n_cr_fe_estado",
                    "in",
                    [
                        "enviado",
                        "procesando",
                        "aceptado",
                        "aceptado_par",
                        "rechazado",
                        "error",
                        "contingencia",
                    ],
                )
            ]
        )
        aceptado = move_model.search_count(base + [("l10n_cr_fe_estado", "in", ["aceptado", "aceptado_par"])])
        rechazado = move_model.search_count(base + [("l10n_cr_fe_estado", "=", "rechazado")])
        error = move_model.search_count(base + [("l10n_cr_fe_estado", "=", "error")])
        contingencia = move_model.search_count(base + [("l10n_cr_fe_estado", "=", "contingencia")])
        pendientes = move_model.search_count(
            base + [("l10n_cr_fe_estado", "in", ["pendiente", "en_cola", "enviado", "procesando"])]
        )
        tasa = round((aceptado / enviado) * 100, 2) if enviado else 0.0
        return {
            "fecha": str(hoy),
            "enviado": enviado,
            "aceptado": aceptado,
            "rechazado": rechazado,
            "error": error,
            "contingencia": contingencia,
            "pendientes": pendientes,
            "tasa_aceptacion": tasa,
        }

    @api.model
    def obtener_errores_dashboard(self):
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para ver errores FE."))
        move_model = self.env["account.move"].sudo()
        dominio_errores = [
            ("move_type", "in", ["out_invoice", "out_refund"]),
            ("l10n_cr_fe_estado", "in", ["rechazado", "error", "contingencia"]),
        ]
        filas = move_model.search_read(
            dominio_errores,
            [
                "name",
                "partner_id",
                "l10n_cr_fe_estado",
                "l10n_cr_fe_mensaje_hacienda",
                "l10n_cr_fe_fecha_envio",
                "invoice_date",
            ],
            limit=25,
            order="write_date desc",
        )
        salida_filas = []
        for fila in filas:
            salida_filas.append(
                {
                    "name": fila.get("name") or "",
                    "partner": (fila.get("partner_id") or ["", ""])[1]
                    if isinstance(fila.get("partner_id"), list)
                    else "",
                    "estado": fila.get("l10n_cr_fe_estado") or "na",
                    "mensaje": (fila.get("l10n_cr_fe_mensaje_hacienda") or "").strip(),
                    "fecha_envio": fila.get("l10n_cr_fe_fecha_envio") or fila.get("invoice_date") or "",
                }
            )

        desde = fields.Datetime.now() - timedelta(days=7)
        recientes = move_model.search_read(
            dominio_errores + [("write_date", ">=", desde)],
            ["l10n_cr_fe_estado", "l10n_cr_fe_mensaje_hacienda"],
            limit=500,
            order="write_date desc",
        )
        contador = Counter()
        for fila in recientes:
            mensaje = (fila.get("l10n_cr_fe_mensaje_hacienda") or "").strip() or _("Sin mensaje")
            if len(mensaje) > 120:
                mensaje = mensaje[:117] + "..."
            estado = fila.get("l10n_cr_fe_estado") or "na"
            contador[(mensaje, estado)] += 1
        resumen = [
            {"mensaje": mensaje, "estado": estado, "cantidad": cantidad}
            for (mensaje, estado), cantidad in contador.most_common(10)
        ]
        return {"filas": salida_filas, "resumen": resumen}

    @api.model
    def obtener_colas_dashboard(self):
        if not self._usuario_puede_panel_fe():
            raise AccessError(_("No tiene permiso para ver colas FE."))
        move_model = self.env["account.move"].sudo()
        dominio_base = [("move_type", "in", ["out_invoice", "out_refund"])]

        def contar(estado):
            return move_model.search_count(dominio_base + [("l10n_cr_fe_estado", "=", estado)])

        en_cola_items = move_model.search_read(
            dominio_base
            + [("l10n_cr_fe_estado", "in", ["pendiente", "en_cola", "procesando"])],
            [
                "name",
                "partner_id",
                "l10n_cr_fe_estado",
                "invoice_date",
                "write_date",
                "amount_total",
                "currency_id",
            ],
            limit=50,
            order="write_date asc, id asc",
        )
        items = []
        for fila in en_cola_items:
            moneda = fila.get("currency_id")
            items.append(
                {
                    "name": fila.get("name") or "",
                    "partner": (fila.get("partner_id") or ["", ""])[1]
                    if isinstance(fila.get("partner_id"), list)
                    else "",
                    "estado": fila.get("l10n_cr_fe_estado") or "na",
                    "fecha": fila.get("invoice_date") or "",
                    "actualizado": fila.get("write_date") or "",
                    "monto": fila.get("amount_total") or 0.0,
                    "moneda": moneda[1] if isinstance(moneda, list) and len(moneda) > 1 else "",
                }
            )
        return {
            "pendiente": contar("pendiente"),
            "en_cola": contar("en_cola"),
            "enviado": contar("enviado"),
            "procesando": contar("procesando"),
            "contingencia": contar("contingencia"),
            "error": contar("error"),
            "items": items,
        }
