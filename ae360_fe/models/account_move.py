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
    l10n_cr_fe_log_ultimo_envio = fields.Text(
        string="Log último envío FE",
        copy=False,
        groups="account.group_account_invoice",
        help="Resumen del último intento de emisión (pasos, éxito o error). Se sobrescribe en cada envío.",
    )
    l10n_cr_fe_xml_envio_legible = fields.Text(
        string="XML envío (formateado)",
        compute="_compute_l10n_cr_fe_vistas_legibles",
        groups="account.group_account_invoice",
    )
    l10n_cr_fe_xml_respuesta_legible = fields.Text(
        string="Respuesta Hacienda (formateada)",
        compute="_compute_l10n_cr_fe_vistas_legibles",
        groups="account.group_account_invoice",
    )
    l10n_cr_fe_respuesta_hacienda_html = fields.Html(
        string="Interpretación respuesta Hacienda",
        compute="_compute_l10n_cr_fe_vistas_legibles",
        sanitize=False,
        groups="account.group_account_invoice",
    )
    l10n_cr_fe_tiene_contenido_respuesta = fields.Boolean(
        string="Tiene respuesta Hacienda",
        compute="_compute_l10n_cr_fe_vistas_legibles",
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

    @api.depends(
        "l10n_cr_fe_xml_envio",
        "l10n_cr_fe_xml_respuesta",
        "l10n_cr_fe_mensaje_hacienda",
        "l10n_cr_fe_estado",
    )
    def _compute_l10n_cr_fe_vistas_legibles(self):
        from markupsafe import escape

        for movimiento in self:
            envio_raw = (movimiento.l10n_cr_fe_xml_envio or "").strip()
            movimiento.l10n_cr_fe_xml_envio_legible = (
                movimiento.l10n_cr_fe_formatear_xml(envio_raw) if envio_raw else ""
            )
            datos = movimiento.l10n_cr_fe_datos_respuesta_hacienda_panel()
            movimiento.l10n_cr_fe_xml_respuesta_legible = (
                datos.get("texto_respuesta_formateado")
                or datos.get("texto_respuesta")
                or ""
            )
            filas = datos.get("filas") or []
            if filas:
                filas_html = "".join(
                    "<tr>"
                    f'<th scope="row">{escape(str(fila.get("campo") or ""))}</th>'
                    f'<td>{escape(str(fila.get("valor") or "")).replace(chr(10), "<br/>")}</td>'
                    "</tr>"
                    for fila in filas
                )
                movimiento.l10n_cr_fe_respuesta_hacienda_html = (
                    '<table class="table table-sm table-striped o_fe_respuesta_hacienda_grid">'
                    f"<tbody>{filas_html}</tbody></table>"
                )
            else:
                movimiento.l10n_cr_fe_respuesta_hacienda_html = ""
            movimiento.l10n_cr_fe_tiene_contenido_respuesta = bool(
                movimiento.l10n_cr_fe_xml_respuesta_legible
                or movimiento.l10n_cr_fe_respuesta_hacienda_html
                or (movimiento.l10n_cr_fe_xml_respuesta or "").strip()
                or (movimiento.l10n_cr_fe_mensaje_hacienda or "").strip()
            )

    @api.model
    def _l10n_cr_fe_dominio_ventas_pagadas_sin_envio(self):
        """Ventas publicadas y pagadas que aún no se enviaron a Hacienda (FE habilitada)."""
        return [
            ("move_type", "in", ["out_invoice", "out_refund"]),
            ("state", "=", "posted"),
            ("payment_state", "=", "paid"),
            ("l10n_cr_fe_estado", "in", ["na", "pendiente"]),
            ("company_id.l10n_cr_fe_habilitado", "=", True),
        ]

    @api.model
    def _l10n_cr_fe_dominio_errores_hacienda_panel(self):
        """Solo comprobantes ya enviados y rechazados por Hacienda (no fallos locales)."""
        return [
            ("move_type", "in", ["out_invoice", "out_refund"]),
            ("l10n_cr_fe_estado", "=", "rechazado"),
        ]

    @api.model
    def _l10n_cr_fe_normalizar_errores_previos_a_pendiente(self):
        """Antiguos «error» sin clave FE → vuelven a pendiente (fallo antes de Hacienda)."""
        erroneos = self.search(
            [
                ("move_type", "in", ["out_invoice", "out_refund"]),
                ("l10n_cr_fe_estado", "=", "error"),
                ("l10n_cr_fe_clave", "=", False),
            ]
        )
        if erroneos:
            erroneos.write({"l10n_cr_fe_estado": "pendiente"})
        return len(erroneos)

    def _l10n_cr_fe_registrar_fallo_previo_envio(self, mensaje):
        """Validación/XML/firma local: no va a Errores; queda pendiente con el mensaje."""
        self.ensure_one()
        texto = (mensaje or "").strip()
        self.write(
            {
                "l10n_cr_fe_estado": "pendiente",
                "l10n_cr_fe_mensaje_hacienda": texto[:10000] if texto else "",
            }
        )

    def _l10n_cr_fe_persistir_log_ultimo_envio(self, resultado, origen=None):
        """Guarda en la factura el log legible del último intento de emisión."""
        self.ensure_one()
        if not isinstance(resultado, dict):
            return
        titulo_origen = (origen or _("Emisión FE")).strip()
        ahora = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        lineas = [
            _("=== %(titulo)s — %(fecha)s ===")
            % {
                "titulo": titulo_origen,
                "fecha": fields.Datetime.to_string(ahora),
            },
            _("Documento: %(name)s") % {"name": self.display_name},
        ]
        clave = (resultado.get("clave") or self.l10n_cr_fe_clave or "").strip()
        consecutivo = (resultado.get("consecutivo") or self.l10n_cr_fe_consecutivo or "").strip()
        if clave:
            lineas.append(_("Clave: %s") % clave)
        if consecutivo:
            lineas.append(_("Consecutivo: %s") % consecutivo)
        estado = (resultado.get("estado_final") or self.l10n_cr_fe_estado or "").strip()
        if estado:
            lineas.append(_("Estado FE final: %s") % estado)
        exito = bool(resultado.get("success"))
        lineas.append(_("Resultado: %s") % (_("Éxito") if exito else _("Fallo")))
        mensaje_error = (resultado.get("mensaje_error") or "").strip()
        if mensaje_error:
            lineas.append(_("Error: %s") % mensaje_error)
        elif (self.l10n_cr_fe_mensaje_hacienda or "").strip():
            lineas.append(_("Mensaje Hacienda: %s") % (self.l10n_cr_fe_mensaje_hacienda or "")[:2000])

        pasos = resultado.get("pasos") or []
        if pasos:
            lineas.append("")
            lineas.append(_("Pasos:"))
            estado_etiqueta = {
                "ok": _("OK"),
                "error": _("Error"),
                "running": _("En curso"),
            }
            for paso in pasos:
                if not isinstance(paso, dict):
                    continue
                etiqueta = (paso.get("label") or paso.get("id") or "").strip()
                est = estado_etiqueta.get(paso.get("state"), paso.get("state") or "")
                detalle = (paso.get("message") or "").strip()
                linea = f"  • [{est}] {etiqueta}"
                if detalle:
                    linea = f"{linea}: {detalle}"
                lineas.append(linea)

        self.write({"l10n_cr_fe_log_ultimo_envio": "\n".join(lineas)[:50000]})

    def _l10n_cr_fe_sin_envio_hacienda(self):
        """True si no se llegó a persistir XML de envío a Hacienda."""
        self.ensure_one()
        return not (self.l10n_cr_fe_xml_envio or "").strip()

    def _l10n_cr_fe_puede_devolver_a_cola(self):
        self.ensure_one()
        return (
            self.move_type in ("out_invoice", "out_refund")
            and self.state == "posted"
            and self.payment_state == "paid"
            and self.l10n_cr_fe_estado in ("na", "pendiente")
            and self._l10n_cr_fe_sin_envio_hacienda()
        )

    def _l10n_cr_fe_puede_reintentar_envio_manual(self):
        self.ensure_one()
        if self.l10n_cr_fe_estado in _ESTADOS_FE_BLOQUEAN_REINTENTO:
            return False
        if self.l10n_cr_fe_estado in _ESTADOS_FE_BLOQUEAN_EMISION and not self._l10n_cr_fe_sin_envio_hacienda():
            return False
        try:
            self._l10n_cr_fe_validar_envio_hacienda()
        except UserError:
            return False
        return True

    def _l10n_cr_fe_programar_emision_tras_pago(self):
        """Marca pendiente y encola emisión automática tras pago (o publicación ya pagada)."""
        candidatas = self.filtered(lambda m: m._l10n_cr_fe_es_candidata_emision_automatica())
        if not candidatas:
            return
        por_marcar = candidatas.filtered(lambda m: m.l10n_cr_fe_estado == "na")
        if por_marcar:
            por_marcar.write({"l10n_cr_fe_estado": "pendiente"})
        self.env.cr.postcommit.add(
            partial(
                type(self)._l10n_cr_fe_emitir_automatica_postcommit,
                self.env.cr.dbname,
                tuple(candidatas.ids),
            )
        )

    def _post(self, soft=True):
        publicados = super()._post(soft=soft)
        if self.env.context.get("l10n_cr_fe_sin_pdf_tras_publicar"):
            return publicados
        ventas = publicados.filtered(
            lambda m: m.state == "posted" and m.move_type in ("out_invoice", "out_refund")
        )
        ventas._l10n_cr_fe_generar_pdf_correo_tras_publicacion()
        ventas.filtered(lambda m: m.payment_state == "paid")._l10n_cr_fe_programar_emision_tras_pago()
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
        self._l10n_cr_fe_programar_emision_tras_pago()

    @api.model
    def cron_l10n_cr_fe_emitir_ventas_pagadas_pendientes(self):
        """Recupera facturas pagadas que quedaron en na/pendiente si el hook de pago no corrió."""
        facturas = self.search(self._l10n_cr_fe_dominio_ventas_pagadas_sin_envio(), limit=40, order="id asc")
        from odoo.addons.ae360_fe.cr_fe_services.factura_electronica_venta_emitir import (
            emitir_factura_electronica_venta_pagada,
        )

        for factura in facturas:
            if not factura._l10n_cr_fe_es_candidata_emision_automatica():
                continue
            try:
                emitir_factura_electronica_venta_pagada(
                    factura.with_context(l10n_cr_fe_log_origen=_("Cron FE"))
                )
            except Exception:  # noqa: BLE001
                _logger.exception(
                    "ae360_fe: cron emisión FE falló (movimiento id=%s, %s).",
                    factura.id,
                    factura.name,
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
                    emitir_factura_electronica_venta_pagada(
                    factura.with_context(l10n_cr_fe_log_origen=_("Cron FE"))
                )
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

    def _l10n_cr_fe_idioma_pdf_representacion(self):
        """Idioma del PDF FE: español CR si la compañía no está en es_*."""
        self.ensure_one()
        lang = (self.company_id.partner_id.lang or "es_CR").strip()
        if not lang.lower().startswith("es"):
            return "es_CR"
        return lang

    def _l10n_cr_fe_datos_representacion_pdf(self):
        """Datos para QWeb: consecutivo, clave, QR y estado."""
        self.ensure_one()
        from urllib.parse import quote_plus

        clave = (self.l10n_cr_fe_clave or "").strip()
        consecutivo = (self.l10n_cr_fe_consecutivo or "").strip()
        qr_valor = clave if len(clave) == 50 else (consecutivo if len(consecutivo) == 20 else "")
        qr_src = ""
        if qr_valor:
            qr_src = (
                "/report/barcode/?barcode_type=QR&value=%s&width=256&height=256&barLevel=M"
                % quote_plus(qr_valor)
            )
        estado_fe = dict(_ESTADOS_FE).get(self.l10n_cr_fe_estado or "", "")
        return {
            "clave": clave,
            "consecutivo": consecutivo,
            "qr_valor": qr_valor,
            "qr_src": qr_src,
            "estado_fe": estado_fe,
            "numero_documento_fe": consecutivo or self.name,
        }

    @api.model
    def l10n_cr_fe_formatear_xml(self, texto_xml):
        """Indenta XML para lectura en el panel FE."""
        texto = (texto_xml or "").strip()
        if not texto:
            return ""
        if "<" not in texto or ">" not in texto:
            return texto
        try:
            from lxml import etree

            raiz = etree.fromstring(texto.encode("utf-8", errors="replace"))
            return etree.tostring(
                raiz,
                pretty_print=True,
                encoding="unicode",
                xml_declaration=False,
            )
        except Exception:  # noqa: BLE001
            return texto

    @api.model
    def _l10n_cr_fe_enriquecer_valor_respuesta(self, campo, valor):
        """Traduce códigos 1/2/3 e ind-estado para el grid del panel."""
        from odoo.addons.ae360_fe.cr_fe_services.hacienda_client import (
            etiqueta_codigo_mensaje_hacienda,
            etiqueta_ind_estado_hacienda,
            normalizar_ind_estado_hacienda,
        )

        campo_txt = str(campo or "")
        campo_norm = campo_txt.lower().replace(" ", "").replace("/", "").replace("-", "").replace("_", "")
        valor_txt = str(valor if valor is not None else "").strip()
        if not valor_txt:
            return valor_txt
        if campo_norm in ("inestado", "indestado", "estado") or campo_norm.endswith("inestado"):
            if valor_txt.isdigit() or normalizar_ind_estado_hacienda(valor_txt):
                return f"{valor_txt} — {etiqueta_ind_estado_hacienda(valor_txt)}"
        if campo_norm.endswith("mensaje") and "detalle" not in campo_norm:
            if valor_txt in ("1", "2", "3"):
                return etiqueta_codigo_mensaje_hacienda(valor_txt)
        if campo_norm.endswith("estadomensaje"):
            if valor_txt in ("1", "2", "3"):
                return etiqueta_codigo_mensaje_hacienda(valor_txt)
            return f"{valor_txt} — {etiqueta_ind_estado_hacienda(valor_txt)}"
        if campo_txt.endswith("Mensaje") and valor_txt in ("1", "2", "3"):
            return etiqueta_codigo_mensaje_hacienda(valor_txt)
        if campo_txt.endswith("EstadoMensaje"):
            if valor_txt in ("1", "2", "3"):
                return etiqueta_codigo_mensaje_hacienda(valor_txt)
            return f"{valor_txt} — {etiqueta_ind_estado_hacienda(valor_txt)}"
        return valor_txt

    @api.model
    def _l10n_cr_fe_aplanar_json_respuesta(self, datos, prefijo=""):
        """Convierte JSON de respuesta Hacienda en filas {campo, valor}."""
        from odoo.addons.ae360_fe.cr_fe_services.hacienda_client import (
            etiqueta_ind_estado_hacienda,
        )

        filas = []
        if isinstance(datos, dict):
            for clave_json, valor in datos.items():
                nombre = f"{prefijo}.{clave_json}" if prefijo else str(clave_json)
                if clave_json in ("ind-estado", "indEstado", "ind_estado"):
                    valor_txt = str(valor if valor is not None else "")
                    filas.append(
                        {
                            "campo": _("Estado Hacienda (API)"),
                            "valor": f"{valor_txt} — {etiqueta_ind_estado_hacienda(valor_txt)}",
                        }
                    )
                    continue
                if clave_json in ("respuesta-xml", "respuestaXml", "respuesta_xml", "comprobanteXml"):
                    continue
                if clave_json == "indEstadoLegible":
                    filas.append({"campo": _("Estado Hacienda"), "valor": str(valor or "")})
                    continue
                if isinstance(valor, (dict, list)):
                    filas.extend(self._l10n_cr_fe_aplanar_json_respuesta(valor, nombre))
                else:
                    valor_txt = str(valor if valor is not None else "")
                    filas.append(
                        {
                            "campo": nombre,
                            "valor": self._l10n_cr_fe_enriquecer_valor_respuesta(nombre, valor_txt),
                        }
                    )
        elif isinstance(datos, list):
            for indice, item in enumerate(datos):
                filas.extend(
                    self._l10n_cr_fe_aplanar_json_respuesta(item, f"{prefijo}[{indice}]")
                )
        return filas

    @api.model
    def _l10n_cr_fe_aplanar_xml_respuesta(self, elemento, prefijo=""):
        """Aplana un nodo XML en filas {campo, valor} legibles."""
        from lxml import etree

        filas = []
        nombre = etree.QName(elemento).localname
        ruta = f"{prefijo} / {nombre}" if prefijo else nombre
        hijos = list(elemento)
        texto = (elemento.text or "").strip()
        if hijos:
            for hijo in hijos:
                filas.extend(self._l10n_cr_fe_aplanar_xml_respuesta(hijo, ruta))
        elif texto:
            filas.append(
                {
                    "campo": ruta,
                    "valor": self._l10n_cr_fe_enriquecer_valor_respuesta(ruta, texto[:4000]),
                }
            )
        elif elemento.attrib:
            attrs = ", ".join(f'{k}="{v}"' for k, v in elemento.attrib.items())
            filas.append({"campo": ruta, "valor": attrs[:4000]})
        return filas

    @api.model
    def _l10n_cr_fe_filas_desde_bloque_respuesta(self, bloque):
        """Parsea un bloque (JSON, XML o texto) de la respuesta almacenada."""
        parte = (bloque or "").strip()
        if not parte:
            return []
        if parte.startswith("{"):
            try:
                datos = json.loads(parte)
            except (TypeError, ValueError):
                return [{"campo": _("JSON"), "valor": parte[:8000]}]
            return self._l10n_cr_fe_aplanar_json_respuesta(datos)
        if parte.startswith("<") and ">" in parte:
            try:
                from lxml import etree

                raiz = etree.fromstring(parte.encode("utf-8", errors="replace"))
                return self._l10n_cr_fe_aplanar_xml_respuesta(raiz)
            except Exception:  # noqa: BLE001
                return [{"campo": _("XML"), "valor": parte[:8000]}]
        return [{"campo": _("Detalle"), "valor": parte[:8000]}]

    @api.model
    def _l10n_cr_fe_seleccionar_texto_vista_respuesta(self, bloques):
        """Elige el bloque más útil para mostrar arriba (prioriza XML)."""
        xml_bloques = []
        json_bloques = []
        otros = []
        for bloque in bloques:
            parte = (bloque or "").strip()
            if not parte:
                continue
            if parte.startswith("<") and ">" in parte:
                xml_bloques.append(parte)
            elif parte.startswith("{"):
                json_bloques.append(parte)
            else:
                otros.append(parte)
        if xml_bloques:
            return xml_bloques[-1]
        if json_bloques:
            try:
                return json.dumps(
                    json.loads(json_bloques[-1]),
                    ensure_ascii=False,
                    indent=2,
                )
            except (TypeError, ValueError):
                return json_bloques[-1]
        if otros:
            return otros[-1]
        return ""

    def l10n_cr_fe_datos_respuesta_hacienda_panel(self):
        """Texto de respuesta + filas parseadas para el modal del dashboard FE."""
        self.ensure_one()
        texto_completo = (self.l10n_cr_fe_xml_respuesta or "").strip()
        filas = []
        texto_vista = ""
        if texto_completo:
            bloques = [b.strip() for b in texto_completo.split("\n\n---\n\n") if b.strip()]
            if not bloques:
                bloques = [texto_completo]
            texto_vista = self._l10n_cr_fe_seleccionar_texto_vista_respuesta(bloques)
            vistos = set()
            for bloque in bloques:
                for fila in self._l10n_cr_fe_filas_desde_bloque_respuesta(bloque):
                    clave_fila = (fila.get("campo"), fila.get("valor"))
                    if clave_fila in vistos:
                        continue
                    vistos.add(clave_fila)
                    filas.append(fila)
        if not filas:
            estado = self.l10n_cr_fe_estado
            if estado:
                filas.append(
                    {
                        "campo": _("Estado FE"),
                        "valor": dict(_ESTADOS_FE).get(estado, estado),
                    }
                )
            mensaje = (self.l10n_cr_fe_mensaje_hacienda or "").strip()
            if mensaje:
                filas.append({"campo": _("Mensaje Hacienda"), "valor": mensaje})
        if not texto_vista:
            texto_vista = texto_completo
        texto_formateado = texto_vista
        if texto_vista.startswith("<") and ">" in texto_vista:
            texto_formateado = self.l10n_cr_fe_formatear_xml(texto_vista) or texto_vista
        return {
            "texto_respuesta": texto_vista,
            "texto_respuesta_formateado": texto_formateado or texto_vista,
            "filas": filas,
        }

    def l10n_cr_fe_resumen_respuesta_hacienda(self):
        """Lista {campo, valor} para mostrar la respuesta de Hacienda en el panel."""
        self.ensure_one()
        return self.l10n_cr_fe_datos_respuesta_hacienda_panel()["filas"]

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
        from odoo.addons.ae360_fe.cr_fe_services.hacienda_client import (
            decodificar_respuesta_xml_hacienda_b64,
            etiqueta_ind_estado_hacienda,
        )

        self.ensure_one()
        bloques = []
        xml_b64 = getattr(respuesta_hacienda, "respuesta_xml_b64", None) or ""
        xml_decodificado = decodificar_respuesta_xml_hacienda_b64(xml_b64)
        if xml_decodificado:
            bloques.append(xml_decodificado[:200000])
        ind_estado = getattr(respuesta_hacienda, "ind_estado", None) or ""
        if ind_estado:
            bloques.append(
                json.dumps(
                    {
                        "indEstado": ind_estado,
                        "indEstadoLegible": etiqueta_ind_estado_hacienda(ind_estado),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        datos_raw = getattr(respuesta_hacienda, "raw", None)
        if datos_raw is not None:
            try:
                bloques.append(json.dumps(datos_raw, ensure_ascii=False, indent=2))
            except (TypeError, ValueError):
                bloques.append(str(datos_raw))
        texto_http = getattr(respuesta_hacienda, "texto_cuerpo_http", None) or ""
        if texto_http.strip() and not datos_raw:
            bloques.append(texto_http.strip()[:200000])
        mensaje = (getattr(respuesta_hacienda, "mensaje_hacienda", None) or "").strip()
        if mensaje:
            bloques.append(mensaje)
        texto_final = "\n\n---\n\n".join(b for b in bloques if b)
        if not (texto_final or "").strip():
            texto_final = mensaje or ""
        self.l10n_cr_fe_guardar_xml_respuesta(texto_final)

    def l10n_cr_fe_nombre_archivo_hacienda(self, tipo="pdf"):
        """Nombre de archivo según Anexo v4.4 Hacienda CR (clave.pdf, clave.xml, clave_respuesta.xml)."""
        self.ensure_one()
        clave = (self.l10n_cr_fe_clave or "").strip()
        if len(clave) != 50:
            return ""
        tipo_norm = (tipo or "pdf").strip().lower()
        if tipo_norm in ("xml_respuesta", "respuesta_xml", "respuesta"):
            return f"{clave}_respuesta.xml"
        if tipo_norm == "xml":
            return f"{clave}.xml"
        if tipo_norm == "pdf":
            return f"{clave}.pdf"
        return f"{clave}.{tipo_norm.lstrip('.')}"

    def l10n_cr_fe_guardar_pdf_representacion(self, bytes_pdf):
        """Guarda el PDF de representación en el campo binario (sin adjunto ir.attachment)."""
        self.ensure_one()
        if not bytes_pdf:
            raise UserError(_("No hay datos PDF para guardar."))
        nombre = self.l10n_cr_fe_nombre_archivo_hacienda("pdf")
        if not nombre:
            nombre = f"FE-{(self.name or str(self.id)).replace('/', '-')}.pdf"
        self.write(
            {
                "l10n_cr_fe_pdf_factura_electronica": base64.b64encode(bytes_pdf),
                "l10n_cr_fe_pdf_factura_electronica_nombre": nombre,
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
        """PDF de representación: informe FE (español + QR) si hay clave; si no, informe de correo."""
        self.ensure_one()
        motor = self.env["ir.actions.report"].sudo()
        lang = self._l10n_cr_fe_idioma_pdf_representacion()
        if (self.l10n_cr_fe_clave or "").strip():
            informe = self.env.ref("ae360_fe.action_report_factura_electronica_cr")
            report_name = informe.report_name
        else:
            accion_informe = self._l10n_cr_fe_obtener_informe_pdf_envio_correo()
            report_name = accion_informe.report_name
        try:
            bytes_pdf, _tipo_mime = motor.with_context(lang=lang).with_company(
                self.company_id
            )._render_qweb_pdf(report_name, res_ids=self.ids)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("ae360_fe: error al renderizar PDF FE para move %s", self.id)
            raise UserError(_("No se pudo generar el PDF: %s") % exc) from exc
        return bytes_pdf

    def _l10n_cr_fe_generar_y_guardar_pdf_tras_emision(self):
        """Regenera el PDF con consecutivo, clave y QR tras asignar datos FE."""
        self.ensure_one()
        if not (self.l10n_cr_fe_clave or "").strip():
            return False
        bytes_pdf = self._l10n_cr_fe_generar_bytes_pdf_representacion()
        self.l10n_cr_fe_guardar_pdf_representacion(bytes_pdf)
        return True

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
                "message": _("PDF de representación FE (consecutivo, clave y QR) actualizado."),
                "type": "success",
                "sticky": False,
            },
        }

    def _l10n_cr_fe_validar_envio_hacienda(self):
        self.ensure_one()
        if self.move_type not in ("out_invoice", "out_refund"):
            raise UserError(_("Solo aplica a facturas y notas de crédito de venta."))
        if self.state != "posted":
            raise UserError(_("El documento debe estar publicado (registrado)."))
        if self.payment_state != "paid":
            raise UserError(_("El documento debe estar pagado para enviar a Hacienda."))
        if not self.company_id.l10n_cr_fe_habilitado:
            raise UserError(_("La facturación electrónica no está habilitada en la compañía."))
        if self.l10n_cr_fe_estado in _ESTADOS_FE_BLOQUEAN_REINTENTO:
            if self.l10n_cr_fe_estado == "rechazado":
                raise UserError(
                    _(
                        "No se puede reintentar: Hacienda rechazó este comprobante. "
                        "Debe anularlo o emitir un documento nuevo (sustitución), no reenviar el mismo."
                    )
                )
            raise UserError(
                _("No se puede reintentar: Hacienda ya aceptó este comprobante (total o parcial).")
            )
        if self.l10n_cr_fe_estado in _ESTADOS_FE_BLOQUEAN_EMISION:
            raise UserError(
                _("El comprobante ya tiene un envío en curso o finalizado (estado: %s).")
                % dict(_ESTADOS_FE).get(self.l10n_cr_fe_estado, self.l10n_cr_fe_estado)
            )
        if not self._l10n_cr_fe_es_candidata_emision_automatica() and self.l10n_cr_fe_estado not in (
            "contingencia",
            "pendiente",
            "na",
        ):
            raise UserError(
                _("Este documento no cumple las condiciones para emitir FE (tipo de comprobante o estado).")
            )

    def _l10n_cr_fe_marcar_pendiente_envio_si_corresponde(self):
        """Estado interno «pendiente» antes de encolar/enviar (p. ej. factura pagada en na)."""
        self.ensure_one()
        if self.l10n_cr_fe_estado == "na":
            self.write({"l10n_cr_fe_estado": "pendiente"})

    def _l10n_cr_fe_ejecutar_envio_hacienda(self):
        from odoo.addons.ae360_fe.cr_fe_services.factura_electronica_venta_emitir import (
            emitir_factura_electronica_venta_pagada,
        )

        self.ensure_one()
        self._l10n_cr_fe_validar_envio_hacienda()
        self._l10n_cr_fe_marcar_pendiente_envio_si_corresponde()
        emitir_factura_electronica_venta_pagada(self)

    def l10n_cr_fe_emitir_con_seguimiento(self):
        """Emisión con pasos y artefactos (modal del panel FE)."""
        self.ensure_one()
        from odoo.addons.ae360_fe.cr_fe_services.emision_fe_seguimiento import (
            emitir_factura_electronica_venta_pagada_con_seguimiento,
        )

        self._l10n_cr_fe_validar_envio_hacienda()
        self._l10n_cr_fe_marcar_pendiente_envio_si_corresponde()
        return emitir_factura_electronica_venta_pagada_con_seguimiento(
            self.with_context(l10n_cr_fe_log_origen=_("Panel FE (manual)"))
        )

    def action_l10n_cr_fe_devolver_a_cola(self):
        """Devuelve a «pendiente» un documento que falló antes de llegar a Hacienda."""
        devueltas = 0
        omitidas = []
        for factura in self:
            try:
                if not factura._l10n_cr_fe_puede_devolver_a_cola():
                    raise UserError(
                        _(
                            "%s: solo puede devolverse a cola si no se envió XML a Hacienda."
                        )
                        % (factura.name or factura.id)
                    )
                factura.write({"l10n_cr_fe_estado": "pendiente"})
                devueltas += 1
            except UserError as exc:
                omitidas.append(str(exc))
        mensaje = _("Devueltos a cola (pendiente): %s.") % devueltas
        if omitidas:
            mensaje += "\n" + "\n".join(omitidas[:8])
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Facturación electrónica"),
                "message": mensaje,
                "type": "warning" if omitidas else "success",
                "sticky": bool(omitidas),
            },
        }

    def action_l10n_cr_fe_marcar_pendiente_envio(self):
        """Solo corrige el estado FE a «pendiente» (sin llamar a Hacienda)."""
        return self.action_l10n_cr_fe_devolver_a_cola()

    def action_l10n_cr_fe_encolar_y_enviar(self):
        """Marca pendiente (si aplica) y envía a Hacienda los documentos seleccionados."""
        enviadas = 0
        omitidas = []
        for factura in self:
            try:
                factura._l10n_cr_fe_ejecutar_envio_hacienda()
                enviadas += 1
            except UserError as exc:
                omitidas.append("%s: %s" % (factura.name or factura.id, exc))
            except Exception as exc:  # noqa: BLE001
                _logger.exception("ae360_fe: fallo envío FE masivo (id=%s)", factura.id)
                omitidas.append("%s: %s" % (factura.name or factura.id, exc))
        mensaje = _("Enviados o encolados: %s.") % enviadas
        if omitidas:
            mensaje += "\n" + "\n".join(omitidas[:8])
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Facturación electrónica"),
                "message": mensaje,
                "type": "warning" if omitidas and not enviadas else ("warning" if omitidas else "success"),
                "sticky": bool(omitidas),
            },
        }

    def action_fe_reintentar(self):
        for factura in self:
            factura._l10n_cr_fe_ejecutar_envio_hacienda()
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
        """Consulta en Hacienda comprobantes enviados o en procesamiento."""
        pendientes = self.search(
            [
                ("l10n_cr_fe_estado", "in", ["enviado", "procesando"]),
                ("l10n_cr_fe_clave", "!=", False),
            ]
        )
        for move in pendientes:
            try:
                move._l10n_cr_fe_consultar_estado_hacienda()
            except Exception as exc:  # noqa: BLE001
                _logger.error("Error en polling FE de %s: %s", move.l10n_cr_fe_clave, exc)
        return True

    def _l10n_cr_fe_consultar_estado_hacienda(self):
        """GET recepción/{clave}: actualiza estado, mensaje y respuesta almacenada."""
        from odoo.addons.ae360_fe.cr_fe_services.hacienda_client import (
            HaciendaClient,
            mapear_ind_estado_hacienda_a_fe,
        )

        self.ensure_one()
        compania = self.company_id
        if not (self.l10n_cr_fe_clave or "").strip():
            return
        cliente = HaciendaClient(
            usuario=compania.l10n_cr_fe_usuario_atv,
            contrasena=compania.l10n_cr_fe_contrasena_atv,
            ambiente=compania.l10n_cr_fe_ambiente,
            timeout=int(compania.l10n_cr_fe_timeout or 30),
            cookie_header=compania.l10n_cr_fe_waf_cookie,
        )
        respuesta = cliente.consultar_recepcion(self.l10n_cr_fe_clave)
        self.l10n_cr_fe_aplicar_respuesta_tras_envio_hacienda(respuesta)
        ind = getattr(respuesta, "ind_estado", "") or ""
        if ind in ("no_encontrado", "timeout", "sin_conexion", "error_hacienda"):
            return
        nuevo_estado = mapear_ind_estado_hacienda_a_fe(ind) or self.l10n_cr_fe_estado
        valores = {
            "l10n_cr_fe_estado": nuevo_estado,
            "l10n_cr_fe_mensaje_hacienda": (respuesta.mensaje_hacienda or "")[:10000],
        }
        self.write(valores)

    def action_fe_reintentar_contingencia(self):
        return True
