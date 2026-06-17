# -*- coding: utf-8 -*-

from odoo import api, models


class ReportSessionZ(models.AbstractModel):
    _name = "report.ae360_cash_register.report_session_z"
    _description = "Reporte Z de cierre de caja AE360"

    @api.model
    def _get_report_values(self, docids, data=None):
        sessions = self.env["ae360.cash.session"].browse(docids)
        report_data = []
        for session in sessions:
            payment_summary = []
            for payment_type, values in session._ae360_get_payment_summary().items():
                payment_summary.append(
                    {
                        "name": payment_type.name,
                        "amount": values["amount"],
                        "count": values["count"],
                    }
                )
            invoices = session._ae360_get_invoices_summary()
            report_data.append(
                {
                    "session": session,
                    "payment_summary": payment_summary,
                    "invoices": invoices,
                }
            )
        return {
            "doc_ids": docids,
            "doc_model": "ae360.cash.session",
            "docs": sessions,
            "report_data": report_data,
        }
