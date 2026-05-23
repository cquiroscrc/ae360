# -*- coding: utf-8 -*-
"""Emisión FE con registro de pasos para el modal del panel."""

from __future__ import annotations

import logging
from typing import Any

from odoo import _, fields
from odoo.exceptions import UserError

from .factura_electronica_venta_emitir import (
    _ESTADOS_FE_SIN_REEMISION,
    _construir_xml_comprobante_sin_firmar,
    _solo_digitos,
    _tipo_comprobante_soportado_en_movimiento,
)
from .hacienda_client import HaciendaClient
from .xml_signer import XMLSigner

_logger = logging.getLogger(__name__)


class EmisionFeInterrumpida(Exception):
    """Fallo dentro del savepoint de emisión; revierte consecutivo y campos FE del intento."""

    def __init__(self, resultado: dict[str, Any], mensaje: str):
        self.resultado = resultado
        self.mensaje = mensaje
        super().__init__(mensaje)


def _paso(pasos: list, clave: str, etiqueta: str, estado: str, mensaje: str = "") -> None:
    pasos.append(
        {
            "id": clave,
            "label": etiqueta,
            "state": estado,
            "message": (mensaje or "").strip(),
        }
    )


def emitir_factura_electronica_venta_pagada_con_seguimiento(movimiento) -> dict[str, Any]:
    """Ejecuta la emisión y devuelve pasos + artefactos para el modal del panel."""
    movimiento.ensure_one()
    pasos: list[dict[str, str]] = []
    resultado: dict[str, Any] = {
        "success": False,
        "estado_final": movimiento.l10n_cr_fe_estado or "na",
        "pasos": pasos,
        "mensaje_error": "",
        "clave": "",
        "consecutivo": "",
        "pdf_base64": "",
        "pdf_nombre": "",
        "xml_envio": "",
        "xml_respuesta": "",
    }

    def fallar(clave: str, etiqueta: str, mensaje: str) -> dict[str, Any]:
        if pasos and pasos[-1].get("id") == clave and pasos[-1].get("state") == "running":
            pasos[-1] = {
                "id": clave,
                "label": etiqueta,
                "state": "error",
                "message": (mensaje or "").strip(),
            }
        else:
            _paso(pasos, clave, etiqueta, "error", mensaje)
        movimiento._l10n_cr_fe_registrar_fallo_previo_envio(mensaje)
        resultado["pasos"] = pasos
        resultado["estado_final"] = movimiento.l10n_cr_fe_estado
        resultado["mensaje_error"] = mensaje
        movimiento._l10n_cr_fe_persistir_log_ultimo_envio(
            resultado,
            origen=movimiento.env.context.get("l10n_cr_fe_log_origen") or _("Emisión con seguimiento"),
        )
        return resultado

    def _marcar_paso_error(clave: str, etiqueta: str, mensaje: str) -> None:
        if pasos and pasos[-1].get("id") == clave and pasos[-1].get("state") == "running":
            pasos[-1] = {
                "id": clave,
                "label": etiqueta,
                "state": "error",
                "message": (mensaje or "").strip(),
            }
        else:
            _paso(pasos, clave, etiqueta, "error", mensaje)

    def abortar_emision_transaccional(clave: str, etiqueta: str, mensaje: str) -> None:
        """Marca el paso en error y sale del savepoint (revierte consecutivo ir.sequence)."""
        _marcar_paso_error(clave, etiqueta, mensaje)
        resultado["pasos"] = pasos
        resultado["mensaje_error"] = mensaje
        raise EmisionFeInterrumpida(resultado, mensaje)

    def _completar_resultado_emision() -> dict[str, Any]:
        movimiento._l10n_cr_fe_persistir_log_ultimo_envio(
            resultado,
            origen=movimiento.env.context.get("l10n_cr_fe_log_origen") or _("Emisión con seguimiento"),
        )
        resultado["estado_final"] = movimiento.l10n_cr_fe_estado
        resultado["pasos"] = pasos
        resultado["xml_envio"] = movimiento.l10n_cr_fe_xml_envio or ""
        resultado["xml_respuesta"] = movimiento.l10n_cr_fe_xml_respuesta or ""
        if movimiento.l10n_cr_fe_pdf_factura_electronica:
            resultado["pdf_base64"] = movimiento.l10n_cr_fe_pdf_factura_electronica or ""
            resultado["pdf_nombre"] = (
                movimiento.l10n_cr_fe_pdf_factura_electronica_nombre
                or movimiento.l10n_cr_fe_nombre_archivo_hacienda("pdf")
                or "FE.pdf"
            )
        return resultado

    _paso(pasos, "validar", _("Validar documento y compañía"), "running")
    if movimiento.move_type not in ("out_invoice", "out_refund"):
        return fallar("validar", _("Validar documento y compañía"), _("Solo aplica a ventas."))
    compania = movimiento.company_id.sudo()
    if not compania.l10n_cr_fe_habilitado:
        return fallar("validar", _("Validar documento y compañía"), _("FE no habilitada en la compañía."))
    if movimiento.state != "posted" or movimiento.payment_state != "paid":
        return fallar(
            "validar",
            _("Validar documento y compañía"),
            _("El documento debe estar publicado y pagado."),
        )
    if movimiento.l10n_cr_fe_estado in _ESTADOS_FE_SIN_REEMISION:
        return fallar(
            "validar",
            _("Validar documento y compañía"),
            _("Estado FE no permite reemisión: %s") % movimiento.l10n_cr_fe_estado,
        )
    if not _tipo_comprobante_soportado_en_movimiento(movimiento):
        return fallar(
            "validar",
            _("Validar documento y compañía"),
            _("Tipo de comprobante o documento Odoo no compatible."),
        )
    errores_cfg = []
    if not (compania.vat or "").strip():
        errores_cfg.append(_("La compañía no tiene NIT/cédula."))
    if not compania.l10n_cr_fe_usuario_atv or not compania.l10n_cr_fe_contrasena_atv:
        errores_cfg.append(_("Faltan credenciales ATV en la compañía."))
    if not compania._l10n_cr_fe_certificado_raw_para_crypto() or not compania.l10n_cr_fe_pin_certificado:
        errores_cfg.append(_("Falta certificado .p12 o PIN en la compañía."))
    if errores_cfg:
        return fallar("validar", _("Validar documento y compañía"), "\n".join(errores_cfg))
    _paso(pasos, "validar", _("Validar documento y compañía"), "ok")

    movimiento.write({"l10n_cr_fe_estado": "en_cola", "l10n_cr_fe_mensaje_hacienda": ""})

    try:
        with movimiento.env.cr.savepoint():
            _paso(pasos, "xml", _("Construir XML del comprobante"), "running")
            try:
                xml_sin_firma, clave, consecutivo, fecha_emision_iso, etiqueta_raiz = (
                    _construir_xml_comprobante_sin_firmar(movimiento)
                )
                movimiento.write(
                    {
                        "l10n_cr_fe_clave": clave,
                        "l10n_cr_fe_consecutivo": consecutivo,
                    }
                )
                resultado["clave"] = clave
                resultado["consecutivo"] = consecutivo
                _paso(
                    pasos,
                    "xml",
                    _("Construir XML del comprobante"),
                    "ok",
                    _("Clave: %s · Consecutivo: %s") % (clave, consecutivo),
                )
            except UserError as exc:
                abortar_emision_transaccional(
                    "xml", _("Construir XML del comprobante"), str(exc)
                )
            except Exception as exc:  # noqa: BLE001
                _logger.exception("ae360_fe: error construyendo XML (seguimiento)")
                abortar_emision_transaccional(
                    "xml", _("Construir XML del comprobante"), str(exc)
                )

            if compania.l10n_cr_fe_validar_xml_xsd:
                _paso(pasos, "xsd", _("Validar XML (XSD / reglas Hacienda)"), "running")
                try:
                    from lxml.etree import DocumentInvalid, XMLSyntaxError

                    from odoo.addons.ae360_fe.cr_fe_services._base_validacion_hacienda_cr import (
                        ErrorValidacionReglasHacienda,
                    )
                    from odoo.addons.ae360_fe.cr_fe_services.xsd_validator import (
                        validar_reglas_hacienda_comprobante_v44,
                    )

                    contexto = movimiento.env[
                        "ae360.fe.validacion.contexto"
                    ].construir_contexto_validacion_fe_v44()
                    validar_reglas_hacienda_comprobante_v44(
                        xml_sin_firma,
                        etiqueta_raiz,
                        contexto_validacion_fe=contexto,
                    )
                    _paso(
                        pasos,
                        "xsd",
                        _("Validar XML (XSD / reglas Hacienda)"),
                        "ok",
                        _("Reglas Hacienda (pre-firma) OK."),
                    )
                except FileNotFoundError as exc:
                    abortar_emision_transaccional(
                        "xsd", _("Validar XML (XSD / reglas Hacienda)"), str(exc)
                    )
                except (DocumentInvalid, XMLSyntaxError, ValueError, ErrorValidacionReglasHacienda) as exc:
                    abortar_emision_transaccional(
                        "xsd",
                        _("Validar XML (XSD / reglas Hacienda)"),
                        _("Validación XSD / reglas Hacienda: %s") % exc,
                    )
            else:
                _paso(
                    pasos,
                    "xsd",
                    _("Validar XML (XSD / reglas Hacienda)"),
                    "ok",
                    _("Validación XSD desactivada."),
                )

            _paso(pasos, "firmar", _("Firmar XML (.p12)"), "running")
            try:
                p12_bytes = compania.env["res.company"]._l10n_cr_fe_certificado_p12_bytes(
                    compania._l10n_cr_fe_certificado_raw_para_crypto(),
                )
                firmador = XMLSigner.from_p12_bytes(
                    p12_bytes,
                    compania.l10n_cr_fe_pin_certificado,
                )
                xml_firmado = firmador.firmar(xml_sin_firma)
                xml_b64 = XMLSigner.a_base64(xml_firmado)
                _paso(pasos, "firmar", _("Firmar XML (.p12)"), "ok")
            except Exception as exc:  # noqa: BLE001
                abortar_emision_transaccional(
                    "firmar",
                    _("Firmar XML (.p12)"),
                    _("Error al firmar el XML: %s") % exc,
                )

            if compania.l10n_cr_fe_validar_xml_xsd:
                _paso(pasos, "xsd_firmado", _("Validar esquema XSD (XML firmado)"), "running")
                try:
                    from lxml.etree import DocumentInvalid, XMLSyntaxError

                    from odoo.addons.ae360_fe.cr_fe_services.xsd_validator import (
                        validar_esquema_xsd_comprobante_v44,
                    )

                    validar_esquema_xsd_comprobante_v44(
                        xml_firmado,
                        etiqueta_raiz,
                        obligatorio=True,
                    )
                    _paso(pasos, "xsd_firmado", _("Validar esquema XSD (XML firmado)"), "ok")
                except FileNotFoundError as exc:
                    abortar_emision_transaccional(
                        "xsd_firmado", _("Validar esquema XSD (XML firmado)"), str(exc)
                    )
                except (DocumentInvalid, XMLSyntaxError, ValueError) as exc:
                    abortar_emision_transaccional(
                        "xsd_firmado",
                        _("Validar esquema XSD (XML firmado)"),
                        _("Validación XSD / reglas Hacienda: %s") % exc,
                    )

            _paso(pasos, "hacienda", _("Enviar a Hacienda"), "running")
            try:
                cliente = HaciendaClient(
                    usuario=compania.l10n_cr_fe_usuario_atv,
                    contrasena=compania.l10n_cr_fe_contrasena_atv,
                    ambiente=compania.l10n_cr_fe_ambiente,
                    timeout=int(compania.l10n_cr_fe_timeout or 30),
                    cookie_header=compania.l10n_cr_fe_waf_cookie,
                )
                partner = movimiento.partner_id.commercial_partner_id
                receptor_tipo = (partner.l10n_cr_cedula_tipo or "02").strip()[:2]
                receptor_numero = _solo_digitos(partner.vat or "")
                respuesta = cliente.enviar(
                    clave=clave,
                    fecha_emision=fecha_emision_iso,
                    emisor_cedula_tipo=compania.l10n_cr_fe_cedula_tipo or "02",
                    emisor_cedula_numero=_solo_digitos(compania.vat or ""),
                    receptor_cedula_tipo=receptor_tipo,
                    receptor_cedula_numero=receptor_numero,
                    xml_b64=xml_b64,
                    move_factura=movimiento,
                    xml_texto_envio_hacienda=xml_firmado,
                )
            except Exception as exc:  # noqa: BLE001
                _logger.exception("ae360_fe: error enviando a Hacienda (seguimiento)")
                abortar_emision_transaccional("hacienda", _("Enviar a Hacienda"), str(exc))

            valores: dict[str, Any] = {
                "l10n_cr_fe_clave": clave,
                "l10n_cr_fe_consecutivo": consecutivo,
                "l10n_cr_fe_fecha_envio": fields.Datetime.now(),
            }
            from odoo.addons.ae360_fe.cr_fe_services.hacienda_client import (
                mapear_ind_estado_hacienda_a_fe,
            )

            ind = getattr(respuesta, "ind_estado", "") or ""
            estado_fe = mapear_ind_estado_hacienda_a_fe(ind)
            if respuesta.exitoso:
                valores["l10n_cr_fe_estado"] = estado_fe or "enviado"
                valores["l10n_cr_fe_mensaje_hacienda"] = (respuesta.mensaje_hacienda or "")[:10000]
                _paso(
                    pasos,
                    "hacienda",
                    _("Enviar a Hacienda"),
                    "ok",
                    (respuesta.mensaje_hacienda or _("Enviado correctamente."))[:2000],
                )
                resultado["success"] = True
            else:
                valores["l10n_cr_fe_estado"] = estado_fe or "rechazado"
                msg_rechazo = (respuesta.mensaje_hacienda or _("Rechazado por Hacienda."))[:10000]
                valores["l10n_cr_fe_mensaje_hacienda"] = msg_rechazo
                _paso(pasos, "hacienda", _("Enviar a Hacienda"), "error", msg_rechazo)
                resultado["mensaje_error"] = msg_rechazo
            movimiento.write(valores)
            movimiento.invalidate_recordset()
            _paso(pasos, "pdf", _("Generar PDF de representación"), "running")
            try:
                if movimiento._l10n_cr_fe_generar_y_guardar_pdf_tras_emision():
                    _paso(pasos, "pdf", _("Generar PDF de representación"), "ok")
                else:
                    _paso(
                        pasos,
                        "pdf",
                        _("Generar PDF de representación"),
                        "ok",
                        _("Sin clave FE; PDF no generado."),
                    )
            except Exception as exc:  # noqa: BLE001
                _logger.warning("PDF FE tras emisión: %s", exc)
                _paso(
                    pasos,
                    "pdf",
                    _("Generar PDF de representación"),
                    "ok",
                    _("Advertencia: %s") % exc,
                )
    except EmisionFeInterrumpida as exc:
        movimiento._l10n_cr_fe_registrar_fallo_previo_envio(exc.mensaje)
        exc.resultado["estado_final"] = movimiento.l10n_cr_fe_estado
        movimiento._l10n_cr_fe_persistir_log_ultimo_envio(
            exc.resultado,
            origen=movimiento.env.context.get("l10n_cr_fe_log_origen") or _("Emisión con seguimiento"),
        )
        return exc.resultado

    return _completar_resultado_emision()
