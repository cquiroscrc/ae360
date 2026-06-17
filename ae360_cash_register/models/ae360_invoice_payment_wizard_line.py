# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class Ae360InvoicePaymentWizardLine(models.TransientModel):
    _name = "ae360.invoice.payment.wizard.line"
    _description = "Línea de pago AE360"
    _order = "id"

    @api.model_create_multi
    def create(self, vals_list):
        """Ignora filas fantasma del list editable sin medio de pago."""
        vals_list = [vals for vals in vals_list if vals.get("payment_type_id")]
        if not vals_list:
            return self.browse()
        return super().create(vals_list)

    wizard_id = fields.Many2one(
        comodel_name="ae360.invoice.payment.wizard",
        required=True,
        ondelete="cascade",
    )
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    company_id = fields.Many2one(related="wizard_id.company_id")
    payment_type_id = fields.Many2one(
        comodel_name="ae360.custom.payment.type",
        string="Medio de pago",
        required=True,
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
    )
    amount = fields.Float(
        string="Monto",
        digits=(16, 2),
        required=True,
        help="Monto capturado para este medio. En efectivo puede superar el saldo (vuelto).",
    )
    reference = fields.Char(
        string="Comprobante",
        help="Número o código del comprobante (SINPE, autorización de tarjeta, cheque, "
        "transferencia). Obligatorio solo en los medios que lo requieran.",
    )
    reference_label = fields.Char(related="payment_type_id.reference_label")
    is_cash = fields.Boolean(related="payment_type_id.is_cash")
    requires_reference = fields.Boolean(related="payment_type_id.requires_reference")
    cash_amount_received = fields.Monetary(
        string="Efectivo recibido",
        currency_field="currency_id",
        help="Campo técnico: igual al monto en efectivo recibido del cliente.",
    )
    cash_change = fields.Monetary(
        string="Vuelto",
        currency_field="currency_id",
        compute="_compute_cash_change",
    )

    @api.depends(
        "is_cash",
        "amount",
        "wizard_id.line_ids.amount",
        "wizard_id.line_ids.is_cash",
    )
    def _compute_cash_change(self):
        for line in self:
            if not line.is_cash or not line.currency_id or not line.wizard_id:
                line.cash_change = 0.0
                continue
            applied_amounts = line.wizard_id._line_applied_amounts()
            applied = 0.0
            for wiz_line, line_applied in zip(
                line.wizard_id.line_ids, applied_amounts, strict=False
            ):
                if wiz_line == line:
                    applied = line_applied
                    break
            line.cash_change = max(0.0, (line.amount or 0.0) - applied)

    def _ae360_max_amount_allowed(self):
        """Tope para medios distintos de efectivo; efectivo no tiene tope."""
        self.ensure_one()
        if self.is_cash:
            return False
        wizard = self.wizard_id
        if not wizard or not self.currency_id:
            return 0.0
        due = wizard._get_amount_due()
        cash_total = sum(
            line.amount or 0.0
            for line in wizard.line_ids
            if line.is_cash
        )
        if self.currency_id.compare_amounts(cash_total, due) >= 0:
            return 0.0
        cash_applied = min(cash_total, due)
        other_non_cash = sum(
            line.amount or 0.0
            for line in wizard.line_ids
            if not line.is_cash and line.id != self.id
        )
        return max(0.0, due - cash_applied - other_non_cash)

    def _ae360_sync_cash_received(self):
        for line in self:
            if line.is_cash:
                line.cash_amount_received = line.amount or 0.0
            else:
                line.cash_amount_received = 0.0

    @api.onchange("payment_type_id")
    def _onchange_payment_type(self):
        warning = None
        for line in self:
            if not line.wizard_id or not line.currency_id:
                continue
            if line.is_cash:
                line._ae360_sync_cash_received()
                continue
            max_allowed = line._ae360_max_amount_allowed()
            if line.currency_id.is_zero(max_allowed):
                line.amount = 0.0
                warning = {
                    "title": _("Medio no permitido"),
                    "message": _(
                        "El efectivo ya cubre el saldo pendiente. "
                        "No puede registrar montos con otros medios de pago."
                    ),
                }
            elif line.currency_id.compare_amounts(line.amount or 0.0, max_allowed) > 0:
                line.amount = max_allowed
                warning = {
                    "title": _("Monto ajustado"),
                    "message": _(
                        "Los medios distintos de efectivo no pueden superar "
                        "el saldo pendiente."
                    ),
                }
            line._ae360_sync_cash_received()
        if warning:
            return {"warning": warning}

    @api.onchange("amount")
    def _onchange_amount(self):
        warning = None
        for line in self:
            if not line.currency_id:
                continue
            if line.is_cash:
                line._ae360_sync_cash_received()
                continue
            max_allowed = line._ae360_max_amount_allowed()
            if line.currency_id.is_zero(max_allowed) and not line.currency_id.is_zero(
                line.amount or 0.0
            ):
                line.amount = 0.0
                warning = {
                    "title": _("Monto no permitido"),
                    "message": _(
                        "El efectivo ya cubre el saldo pendiente. "
                        "No puede registrar montos con otros medios de pago."
                    ),
                }
            elif line.currency_id.compare_amounts(line.amount or 0.0, max_allowed) > 0:
                line.amount = max_allowed
                warning = {
                    "title": _("Monto ajustado"),
                    "message": _(
                        "Los medios distintos de efectivo no pueden superar "
                        "el saldo pendiente disponible (%(max)s)."
                    )
                    % {"max": line.currency_id.format(max_allowed)},
                }
            line._ae360_sync_cash_received()
        if warning:
            return {"warning": warning}

    def _validate_line(self):
        self.ensure_one()
        if not self.payment_type_id or not self.currency_id:
            return
        if self.currency_id.is_zero(self.amount):
            return
        if not self.is_cash:
            max_allowed = self._ae360_max_amount_allowed()
            if self.currency_id.compare_amounts(self.amount, max_allowed) > 0:
                raise ValidationError(
                    _(
                        "El monto de «%(name)s» supera el saldo pendiente disponible "
                        "(%(max)s)."
                    )
                    % {
                        "name": self.payment_type_id.name,
                        "max": self.currency_id.format(max_allowed),
                    }
                )
        if self.requires_reference and not (self.reference or "").strip():
            label = self.payment_type_id.reference_label or _("Comprobante")
            raise ValidationError(
                _("Indique %(label)s para el medio «%(name)s».")
                % {"label": label, "name": self.payment_type_id.name}
            )
        if self.is_cash:
            self.cash_amount_received = self.amount or 0.0
