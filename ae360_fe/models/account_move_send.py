# -*- coding: utf-8 -*-
"""Integración con el asistente de envío de facturas (mismo PDF que el correo)."""

import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class AccountMoveSend(models.AbstractModel):
    _inherit = "account.move.send"

    @api.model
    def _hook_invoice_document_after_pdf_report_render(self, invoice, invoice_data):
        super()._hook_invoice_document_after_pdf_report_render(invoice, invoice_data)
        if invoice.move_type not in ("out_invoice", "out_refund"):
            return
        adjunto_pdf = invoice_data.get("pdf_attachment_values") or {}
        bytes_pdf = adjunto_pdf.get("raw")
        if not bytes_pdf:
            return
        clave = (invoice.l10n_cr_fe_clave or "").strip()
        if len(clave) == 50:
            adjunto_pdf["name"] = f"{clave}.pdf"
            invoice_data["pdf_attachment_values"] = adjunto_pdf
        try:
            invoice.l10n_cr_fe_guardar_pdf_representacion(bytes_pdf)
        except Exception:  # noqa: BLE001
            _logger.exception(
                "ae360_fe: no se pudo copiar el PDF de correo a campos FE (move %s)", invoice.id
            )
