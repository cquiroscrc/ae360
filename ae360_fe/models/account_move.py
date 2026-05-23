# -*- coding: utf-8 -*-
"""Campos y ganchos mínimos de FE en facturas (lógica de envío en otras ramas)."""

import base64
import json
import logging
from functools import partial

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Estados internos AE360 (no son catálogo publicado de Hacienda para el XML).
_ESTADOS_FE = [
    ("na", "No aplica"),
    ("pendiente", "Pendiente"),
    ("en_cola", "En cola"),
    ("enviado", "Enviado"),
    ("procesando", "Procesando"),
    ("aceptado", "Aceptado"),
    ("aceptado_par", "Aceptado parcial"),
    ("rechazado", "Rechazado"),
    ("contingencia", "Contingencia"),
    ("error", "Error"),
]

# Emisión automática: no volver a enviar si ya hay envío en curso o aceptado.
_ESTADOS_FE_BLOQUEAN_EMISION = frozenset(
    {"aceptado", "aceptado_par", "enviado", "procesando", "rechazado"}
)
# Reintento manual: no si Hacienda aceptó o rechazó (el comprobante enviado pierde validez).
_ESTADOS_FE_BLOQUEAN_REINTENTO = frozenset({"aceptado", "aceptado_par", "rechazado"})


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.model
    def _selection_l10n_cr_tipo_transaccion(self):
        """Solo registros del catálogo Odoo «l10n_cr.tipo_transaccion_fe» (Nota 22)."""
        Catalogo = self.env["l10n_cr.tipo_transaccion_fe"]
        filas = Catalogo.search([("activo", "=", True)], order="codigo")
        return [(fila.codigo, f"{fila.codigo} – {fila.descripcion}") for fila in filas]

    @api.model
    def _selection_l10n_cr_condicion_venta(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "nota5_condicion_venta"
        )

    @api.model
    def _selection_l10n_cr_medio_pago(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia("medio_pago")

    @api.model
    def _selection_l10n_cr_codigo_referencia(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "nota9_codigo_referencia"
        )

    @api.model
    def _selection_l10n_cr_tipo_doc_referencia(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "nota10_tipo_doc_referencia"
        )

    @api.model
    def _selection_l10n_cr_tipo_exoneracion(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "nota10_1_tipo_doc_exoneracion"
        )

    @api.model
    def _selection_l10n_cr_institucion_exoneracion(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "nota23_institucion_exoneracion"
        )

    l10n_cr_fe_estado = fields.Selection(
        _ESTADOS_FE,
        string="Estado FE",
        default="na",
        copy=False,
        tracking=True,
    )
    l10n_cr_fe_clave = fields.Char(
        string="Clave numérica",
        copy=False,
        tracking=True,
    )
    l10n_cr_fe_consecutivo = fields.Char(
        string="Consecutivo",
        copy=False,
    )
    l10n_cr_fe_mensaje_hacienda = fields.Text(
        string="Mensaje de Hacienda",
        copy=False,
    )
    l10n_cr_fe_xml_envio = fields.Text(
        string="XML de envío (FE)",
        copy=False,
        groups="account.group_account_invoice",
        help="XML firmado o enviado a Hacienda (texto UTF-8 almacenado en base de datos).",
    )
    l10n_cr_fe_xml_respuesta = fields.Text(
        string="XML de respuesta (FE)",
        copy=False,
        groups="account.group_account_invoice",
        help="XML de respuesta de Hacienda u otro mensaje asociado al envío.",
    )
    l10n_cr_fe_pdf_factura_electronica = fields.Binary(
        string="PDF representación FE",
        copy=False,
        attachment=False,
        groups="account.group_account_invoice",
        help="Misma representación PDF que el envío por correo (informe por defecto de la factura).",
    )
    l10n_cr_fe_pdf_factura_electronica_nombre = fields.Char(
        string="Nombre archivo PDF FE",
        copy=False,
        groups="account.group_account_invoice",
    )
    l10n_cr_fe_fecha_envio = fields.Datetime(
        string="Fecha de envío",
        copy=False,
    )
    l10n_cr_fe_tipo_comprobante = fields.Char(
        string="Tipo comprobante",
        compute="_compute_l10n_cr_fe_tipo_comprobante",
        store=True,
    )
    l10n_cr_fe_etiqueta_estado_documentos = fields.Char(
        string="Documentos FE guardados",
        compute="_compute_l10n_cr_fe_etiqueta_estado_documentos",
        groups="account.group_account_invoice",
    )
    l10n_cr_condicion_venta = fields.Selection(
        selection="_selection_l10n_cr_condicion_venta",
        string="Condición de venta (FE)",
        default="01",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia nota5_condicion_venta (Nota 5).",
    )
    l10n_cr_tipo_transaccion = fields.Selection(
        selection="_selection_l10n_cr_tipo_transaccion",
        string="Tipo de transacción (FE)",
        default="01",
        help="Catálogo en Odoo: «Tipos de transacción (Nota 22)» (modelo l10n_cr.tipo_transaccion_fe).",
    )
    l10n_cr_medio_pago = fields.Selection(
        selection="_selection_l10n_cr_medio_pago",
        string="Medio de pago (FE)",
        default="01",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia medio_pago.",
    )
    l10n_cr_codigo_referencia = fields.Selection(
        selection="_selection_l10n_cr_codigo_referencia",
        string="Código de referencia (FE)",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia nota9_codigo_referencia (Nota 9).",
    )
    l10n_cr_tipo_doc_referencia = fields.Selection(
        selection="_selection_l10n_cr_tipo_doc_referencia",
        string="Tipo documento referenciado (FE)",
        default="01",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia nota10_tipo_doc_referencia (Nota 10).",
    )
    l10n_cr_tipo_exoneracion = fields.Selection(
        selection="_selection_l10n_cr_tipo_exoneracion",
        string="Tipo doc. exoneración (FE)",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia nota10_1_tipo_doc_exoneracion (Nota 10.1).",
    )
    l10n_cr_num_doc_exoneracion = fields.Char(
        string="Número doc. exoneración (FE)",
        help="Número del documento de exoneración o autorización emitido por la institución.",
    )
    l10n_cr_porcentaje_exoneracion = fields.Float(
        string="% exoneración (FE)",
        digits=(5, 2),
        help="Porcentaje de exoneración aplicado sobre el IVA de la línea.",
    )
    l10n_cr_institucion_exoneracion = fields.Selection(
        selection="_selection_l10n_cr_institucion_exoneracion",
        string="Institución exoneración (FE)",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia nota23_institucion_exoneracion (Nota 23).",
    )

    @api.depends("move_type", "debit_origin_id")
    def _compute_l10n_cr_fe_tipo_comprobante(self):
        for movimiento in self:
            if movimiento.move_type == "out_refund":
                movimiento.l10n_cr_fe_tipo_comprobante = "03"
            elif movimiento.move_type == "out_invoice":
                movimiento.l10n_cr_fe_tipo_comprobante = (
                    "02" if movimiento.debit_origin_id else "01"
                )
            else:
                movimiento.l10n_cr_fe_tipo_comprobante = ""

    @api.depends(
        "l10n_cr_fe_pdf_factura_electronica",
        "l10n_cr_fe_xml_envio",
        "l10n_cr_fe_xml_respuesta",
    )
    def _compute_l10n_cr_fe_etiqueta_estado_documentos(self):
        for movimiento in self:
            partes = []
            if movimiento.l10n_cr_fe_pdf_factura_electronica:
                partes.append(_("PDF (correo)"))
            if movimiento.l10n_cr_fe_xml_envio:
                partes.append(_("XML envío"))
            if movimiento.l10n_cr_fe_xml_respuesta:
                partes.append(_("Respuesta Hacienda"))
            movimiento.l10n_cr_fe_etiqueta_estado_documentos = (
                " · ".join(partes) if partes else _("Aún sin documentos FE")
            )

    def _post(self, soft=True):
        publicados = super()._post(soft=soft)
        if self.env.context.get("l10n_cr_fe_sin_pdf_tras_publicar"):
            return publicados
        ventas = publicados.filtered(
            lambda m: m.state == "posted" and m.move_type in ("out_invoice", "out_refund")
        )
        ventas._l10n_cr_fe_generar_pdf_correo_tras_publicacion()
        return publicados

    def _l10n_cr_fe_es_candidata_emision_automatica(self):
        self.ensure_one()
        if self.move_type not in ("out_invoice", "out_refund"):
            return False
        if not self.company_id.l10n_cr_fe_habilitado:
            return False
        if self.state != "posted" or self.payment_state != "paid":
            return False
        if self.l10n_cr_fe_estado in _ESTADOS_FE_BLOQUEAN_EMISION:
            return False
        tipo = (self.l10n_cr_fe_tipo_comprobante or "").strip()
        if self.move_type == "out_refund":
            return tipo == "03"
        if self.move_type == "out_invoice":
            return tipo in ("01", "02")
        return False

    def _invoice_paid_hook(self):
        super()._invoice_paid_hook()
        candidatas = self.filtered(lambda m: m._l10n_cr_fe_es_candidata_emision_automatica())
        if not candidatas:
            return
        self.env.cr.postcommit.add(
            partial(
                type(self)._l10n_cr_fe_emitir_automatica_postcommit,
                self.env.cr.dbname,
                tuple(candidatas.ids),
            )
        )

    @staticmethod
    def _l10n_cr_fe_emitir_automatica_postcommit(nombre_bd, ids_facturas):
        """Tras confirmar el pago: emisión FE en otro cursor (no bloquea la transacción del pago)."""
        from odoo import api
        from odoo.modules.registry import Registry
        from odoo.orm.utils import SUPERUSER_ID

        from odoo.addons.ae360_fe.cr_fe_services.factura_electronica_venta_emitir import (
            emitir_factura_electronica_venta_pagada,
        )

        registro = Registry.new(nombre_bd)
        with registro.cursor() as cursor_nuevo:
            entorno = api.Environment(cursor_nuevo, SUPERUSER_ID, {})
            facturas = entorno["account.move"].browse(ids_facturas).exists()
            for factura in facturas:
                if not factura._l10n_cr_fe_es_candidata_emision_automatica():
                    continue
                try:
                    emitir_factura_electronica_venta_pagada(factura)
                except Exception:  # noqa: BLE001
                    _logger.exception(
                        "ae360_fe: fallo emisión automática FE tras pago (movimiento id=%s).",
                        factura.id,
                    )
                cursor_nuevo.commit()

    def _l10n_cr_fe_generar_pdf_correo_tras_publicacion(self):
        """Al publicar la factura de venta, genera el mismo PDF que usará el correo (informe por defecto)."""
        for movimiento in self:
            try:
                bytes_pdf = movimiento._l10n_cr_fe_generar_bytes_pdf_representacion()
            except Exception as exc:  # noqa: BLE001
                _logger.warning(
                    "ae360_fe: PDF de correo no generado al publicar la factura %s: %s",
                    movimiento.name or movimiento.id,
                    exc,
                )
                continue
            try:
                movimiento.l10n_cr_fe_guardar_pdf_representacion(bytes_pdf)
            except Exception as exc:  # noqa: BLE001
                _logger.warning(
                    "ae360_fe: no se pudo guardar el PDF FE al publicar %s: %s",
                    movimiento.name or movimiento.id,
                    exc,
                )

    def l10n_cr_fe_guardar_xml_envio(self, contenido):
        """Persiste el XML enviado a Hacienda (str o bytes UTF-8).

        Debe llamarse desde el flujo de emisión apenas exista el XML firmado que se enviará
        (o use ``HaciendaClient.enviar(..., move_factura=..., xml_texto_envio_hacienda=...)``).
        """
        self.ensure_one()
        if isinstance(contenido, bytes):
            texto = contenido.decode("utf-8", errors="replace")
        else:
            texto = str(contenido or "")
        self.l10n_cr_fe_xml_envio = texto

    def l10n_cr_fe_guardar_xml_respuesta(self, contenido):
        """Persiste el XML (o texto) de respuesta de Hacienda."""
        self.ensure_one()
        if isinstance(contenido, bytes):
            texto = contenido.decode("utf-8", errors="replace")
        else:
            texto = str(contenido or "")
        self.l10n_cr_fe_xml_respuesta = texto

    def l10n_cr_fe_aplicar_respuesta_tras_envio_hacienda(self, respuesta_hacienda):
        """Guarda la respuesta apenas se reciba del API (JSON, texto o cuerpo HTTP)."""
        self.ensure_one()
        bloques = []
        texto_http = getattr(respuesta_hacienda, "texto_cuerpo_http", None) or ""
        if texto_http.strip():
            bloques.append(texto_http.strip()[:200000])
        datos_raw = getattr(respuesta_hacienda, "raw", None)
        if datos_raw is not None:
            try:
                bloques.append(json.dumps(datos_raw, ensure_ascii=False, indent=2))
            except (TypeError, ValueError):
                bloques.append(str(datos_raw))
        mensaje = (getattr(respuesta_hacienda, "mensaje_hacienda", None) or "").strip()
        if mensaje:
            bloques.append(mensaje)
        texto_final = "\n\n---\n\n".join(b for b in bloques if b)
        if not (texto_final or "").strip():
            texto_final = mensaje or ""
        self.l10n_cr_fe_guardar_xml_respuesta(texto_final)

    def l10n_cr_fe_guardar_pdf_representacion(self, bytes_pdf):
        """Guarda el PDF de representación en el campo binario (sin adjunto ir.attachment)."""
        self.ensure_one()
        if not bytes_pdf:
            raise UserError(_("No hay datos PDF para guardar."))
        nombre_seguro = (self.name or str(self.id)).replace("/", "-")
        self.write(
            {
                "l10n_cr_fe_pdf_factura_electronica": base64.b64encode(bytes_pdf),
                "l10n_cr_fe_pdf_factura_electronica_nombre": f"FE-{nombre_seguro}.pdf",
            }
        )

    def _l10n_cr_fe_obtener_informe_pdf_envio_correo(self):
        """Mismo criterio que el asistente «Enviar factura» (partner / diario / factura con pagos)."""
        self.ensure_one()
        envio = self.env["account.move.send"]
        try:
            accion_informe = envio._get_default_pdf_report_id(self)
        except Exception as exc:  # noqa: BLE001
            raise UserError(
                _("No hay informe PDF por defecto para esta factura (configuración de envío). %s") % exc
            ) from exc
        if not accion_informe or accion_informe.report_type != "qweb-pdf":
            raise UserError(_("El informe PDF de la factura no está disponible o no es QWeb-PDF."))
        return accion_informe

    def _l10n_cr_fe_generar_bytes_pdf_representacion(self):
        """PDF idéntico al que se adjunta al correo (informe por defecto de envío)."""
        self.ensure_one()
        accion_informe = self._l10n_cr_fe_obtener_informe_pdf_envio_correo()
        motor = self.env["ir.actions.report"].sudo()
        try:
            bytes_pdf, _tipo_mime = motor.with_company(self.company_id)._render_qweb_pdf(
                accion_informe.report_name,
                res_ids=self.ids,
            )
        except Exception as exc:  # noqa: BLE001
            _logger.exception("ae360_fe: error al renderizar PDF de correo para move %s", self.id)
            raise UserError(_("No se pudo generar el PDF: %s") % exc) from exc
        return bytes_pdf

    def action_l10n_cr_fe_regenerar_pdf(self):
        """Vuelve a generar y guardar el mismo PDF que usa el envío por correo."""
        for movimiento in self:
            if movimiento.move_type not in ("out_invoice", "out_refund"):
                raise UserError(
                    _("Solo aplica a facturas y notas de crédito de venta para regenerar el PDF FE.")
                )
            bytes_pdf = movimiento._l10n_cr_fe_generar_bytes_pdf_representacion()
            movimiento.l10n_cr_fe_guardar_pdf_representacion(bytes_pdf)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Facturación electrónica"),
                "message": _("PDF (mismo que el correo) actualizado en la pestaña Archivos FE."),
                "type": "success",
                "sticky": False,
            },
        }

    def action_fe_reintentar(self):
        from odoo.addons.ae360_fe.cr_fe_services.factura_electronica_venta_emitir import (
            emitir_factura_electronica_venta_pagada,
        )

        for factura in self:
            if factura.move_type not in ("out_invoice", "out_refund"):
                raise UserError(_("Solo aplica a facturas y notas de crédito de venta."))
            if factura.payment_state != "paid":
                raise UserError(_("El documento debe estar pagado para reintentar el envío a Hacienda."))
            if factura.l10n_cr_fe_estado in _ESTADOS_FE_BLOQUEAN_REINTENTO:
                if factura.l10n_cr_fe_estado == "rechazado":
                    raise UserError(
                        _(
                            "No se puede reintentar: Hacienda rechazó este comprobante. "
                            "Debe anularlo o emitir un documento nuevo (sustitución), no reenviar el mismo."
                        )
                    )
                raise UserError(
                    _("No se puede reintentar: Hacienda ya aceptó este comprobante (total o parcial).")
                )
            if not factura._l10n_cr_fe_es_candidata_emision_automatica() and factura.l10n_cr_fe_estado not in (
                "error",
                "contingencia",
                "pendiente",
                "na",
            ):
                raise UserError(
                    _("Este documento no cumple las condiciones para reemitir (tipo FE o estado actual).")
                )
            emitir_factura_electronica_venta_pagada(factura)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Facturación electrónica"),
                "message": _("Se ejecutó el envío a Hacienda. Revise estado y mensaje en la factura."),
                "type": "success",
                "sticky": False,
            },
        }

    def action_fe_polling(self):
        return True

    def action_fe_reintentar_contingencia(self):
        return True
