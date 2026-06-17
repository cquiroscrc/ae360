# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import clean_context


class Ae360InvoicePaymentWizard(models.TransientModel):
    _name = "ae360.invoice.payment.wizard"
    _description = "Registrar pagos de factura (AE360)"

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Factura",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(related="move_id.company_id")
    currency_id = fields.Many2one(related="move_id.currency_id")
    partner_id = fields.Many2one(related="move_id.partner_id")

    # ── Modo del wizard: cobro (declaración) o pago (conciliación real) ───────
    modo = fields.Selection(
        selection=[
            ("cobro", "Cobro (declaración)"),
            ("pago", "Pago (cajero)"),
        ],
        string="Modo",
        default="pago",
        readonly=True,
    )

    payment_date = fields.Date(
        string="Fecha de pago",
        required=True,
        default=fields.Date.context_today,
    )
    communication = fields.Char(string="Memo")
    amount_due = fields.Monetary(
        string="Saldo pendiente",
        currency_field="currency_id",
        compute="_compute_amounts",
    )
    amount_paid = fields.Monetary(
        string="Total a registrar",
        currency_field="currency_id",
        compute="_compute_amounts",
        help="Monto que se aplicará al saldo de la factura.",
    )
    amount_remaining = fields.Monetary(
        string="Diferencia",
        currency_field="currency_id",
        compute="_compute_amounts",
    )
    amount_cash_change = fields.Monetary(
        string="Vuelto",
        currency_field="currency_id",
        compute="_compute_amounts",
    )
    register_allowed = fields.Boolean(compute="_compute_amounts")
    es_confirmacion_cajero = fields.Boolean(
        string="Confirmación cajero (Flujo 2)",
        compute="_compute_es_confirmacion_cajero",
    )
    line_ids = fields.One2many(
        comodel_name="ae360.invoice.payment.wizard.line",
        inverse_name="wizard_id",
        string="Medios de pago",
    )

    @api.depends(
        "modo",
        "move_id.ae360_cobro_state",
        "move_id.company_id.ae360_flujo_facturacion",
    )
    def _compute_es_confirmacion_cajero(self):
        for wizard in self:
            flujo = wizard.move_id.company_id.ae360_flujo_facturacion or "caja_directa"
            wizard.es_confirmacion_cajero = (
                wizard.modo == "pago"
                and flujo == "cobro_cajero"
                and wizard.move_id._ae360_permite_pago_cajero_flujo2()
            )

    @api.depends(
        "move_id",
        "move_id.amount_residual",
        "line_ids.amount",
        "line_ids.is_cash",
        "line_ids.payment_type_id",
    )
    def _compute_amounts(self):
        for wizard in self:
            breakdown = wizard._get_amounts_breakdown()
            wizard.amount_due = breakdown["due"]
            wizard.amount_paid = breakdown["applied_total"]
            wizard.amount_remaining = breakdown["remaining"]
            wizard.amount_cash_change = breakdown["cash_change_total"]
            currency = wizard.currency_id
            if not currency:
                wizard.register_allowed = False
                continue
            wizard.register_allowed = (
                not currency.is_zero(breakdown["applied_total"])
                and not breakdown["has_invalid_non_cash"]
            )

    def _get_amount_due(self):
        self.ensure_one()
        move = self.move_id
        move.invalidate_recordset(["amount_residual", "amount_residual_signed"])
        if move.currency_id:
            return abs(move.amount_residual)
        return abs(move.amount_residual_signed)

    def _get_amounts_breakdown(self):
        """Distribuye montos entre efectivo y otros medios respecto al saldo."""
        self.ensure_one()
        currency = self.currency_id
        due = self._get_amount_due()
        cash_total = sum(
            line.amount or 0.0 for line in self._ae360_payment_lines() if line.is_cash
        )
        applied_amounts = self._line_applied_amounts()
        applied_total = sum(applied_amounts)
        remaining = due - applied_total
        if currency and currency.compare_amounts(remaining, 0) < 0:
            remaining = 0.0

        cash_change_total = 0.0
        valid_lines = self._ae360_payment_lines()
        for line, applied in zip(valid_lines, applied_amounts, strict=False):
            if line.is_cash:
                cash_change_total += max(0.0, (line.amount or 0.0) - applied)

        cash_covers_due = bool(
            currency
            and not currency.is_zero(cash_total)
            and currency.compare_amounts(cash_total, due) >= 0
        )
        has_invalid_non_cash = False
        if cash_covers_due and currency:
            for line in self._ae360_payment_lines():
                if not line.is_cash and not currency.is_zero(line.amount or 0.0):
                    has_invalid_non_cash = True
                    break

        return {
            "due": due,
            "cash_total": cash_total,
            "applied_total": applied_total,
            "remaining": remaining,
            "cash_change_total": cash_change_total,
            "cash_covers_due": cash_covers_due,
            "has_invalid_non_cash": has_invalid_non_cash,
            "applied_amounts": applied_amounts,
        }

    def _line_applied_amounts(self):
        """Monto aplicado a la factura por cada línea, en orden de captura."""
        self.ensure_one()
        due = self._get_amount_due()
        remaining = due
        applied = []
        for line in self._ae360_payment_lines():
            if not self.currency_id or self.currency_id.is_zero(remaining):
                applied.append(0.0)
                continue
            line_amount = line.amount or 0.0
            line_applied = min(line_amount, remaining)
            applied.append(line_applied)
            remaining -= line_applied
        return applied

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        move = self.env["account.move"]
        if self.env.context.get("active_model") == "account.move":
            move = self.env["account.move"].browse(
                self.env.context.get("active_id")
            )
        elif self.env.context.get("active_model") == "account.move.line":
            lines = self.env["account.move.line"].browse(
                self.env.context.get("active_ids", [])
            )
            move = lines.move_id[:1]
        if not move:
            return res
        res["move_id"] = move.id
        res["communication"] = move.payment_reference or move.name or ""

        # Propagate modo from context
        ctx_modo = self.env.context.get("default_modo", "pago")
        if "modo" in fields_list:
            res.setdefault("modo", ctx_modo)
        modo = res.get("modo", ctx_modo)

        if "line_ids" in fields_list and not res.get("line_ids"):
            if modo == "pago" and move.ae360_cobro_declaracion_ids.filtered(
                lambda d: d.state == "declarado"
            ):
                # Pre-fill from existing declarations
                res["line_ids"] = self._default_lines_from_declaraciones(move)
            else:
                PaymentType = self.env["ae360.custom.payment.type"]
                PaymentType._ae360_create_default_types()
                payment_type = PaymentType._default_for_invoice(move)
                due = abs(move.amount_residual)
                if payment_type and due:
                    res["line_ids"] = [
                        (
                            0,
                            0,
                            {
                                "payment_type_id": payment_type.id,
                                "amount": due,
                                "cash_amount_received": due if payment_type.is_cash else 0.0,
                            },
                        )
                    ]
        return res

    def _default_lines_from_declaraciones(self, move):
        """Genera las líneas del wizard a partir de declaraciones de cobro existentes."""
        lines = []
        for decl in move.ae360_cobro_declaracion_ids.filtered(lambda d: d.state == "declarado"):
            lines.append(
                (
                    0,
                    0,
                    {
                        "payment_type_id": decl.payment_type_id.id,
                        "amount": decl.amount,
                        "cash_amount_received": decl.amount if decl.is_cash else 0.0,
                        "reference": decl.reference or "",
                    },
                )
            )
        return lines

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        PaymentType = self.env["ae360.custom.payment.type"]
        Line = self.env["ae360.invoice.payment.wizard.line"]
        for wizard in records:
            if wizard.line_ids or not wizard.move_id:
                continue
            # In 'pago' mode, try to pre-fill from declarations first
            move = wizard.move_id
            if wizard.modo == "pago" and move.ae360_cobro_declaracion_ids.filtered(
                lambda d: d.state == "declarado"
            ):
                for decl in move.ae360_cobro_declaracion_ids.filtered(lambda d: d.state == "declarado"):
                    monto = decl.amount or 0.0
                    if wizard.currency_id and wizard.currency_id.is_zero(monto):
                        monto = abs(move.amount_residual)
                    Line.create(
                        {
                            "wizard_id": wizard.id,
                            "payment_type_id": decl.payment_type_id.id,
                            "amount": monto,
                            "cash_amount_received": monto if decl.is_cash else 0.0,
                            "reference": decl.reference or "",
                        }
                    )
                continue
            PaymentType._ae360_create_default_types()
            payment_type = PaymentType._default_for_invoice(wizard.move_id)
            due = abs(wizard.move_id.amount_residual)
            if payment_type and due:
                Line.create(
                    {
                        "wizard_id": wizard.id,
                        "payment_type_id": payment_type.id,
                        "amount": due,
                        "cash_amount_received": due if payment_type.is_cash else 0.0,
                    }
                )
        return records

    def write(self, vals):
        return super().write(vals)

    def _ae360_purge_empty_payment_lines(self):
        orphans = self.mapped("line_ids").filtered(lambda line: not line.payment_type_id)
        if orphans:
            orphans.unlink()

    def _ae360_payment_lines(self):
        """Líneas persistidas con medio de pago (ignora filas fantasma del listado)."""
        return self.line_ids.filtered(lambda line: line.payment_type_id)

    @api.model
    def ae360_payment_type_options(self, wizard_id=False, move_id=False):
        """Opciones de medios de pago para el widget del asistente (vía servidor)."""
        PaymentType = self.env["ae360.custom.payment.type"]
        PaymentType._ae360_create_default_types()
        company = self.env.company
        if wizard_id:
            wizard = self.browse(int(wizard_id))
            if wizard.exists() and wizard.company_id:
                company = wizard.company_id
        elif move_id:
            move = self.env["account.move"].browse(int(move_id))
            if move.exists():
                company = move.company_id
        types = PaymentType.search(
            [("company_id", "=", company.id), ("active", "=", True)],
            order="sequence, name, id",
        )
        return [
            {
                "id": payment_type.id,
                "name": payment_type.name,
                "code": payment_type.code,
                "is_cash": payment_type.is_cash,
                "sequence": payment_type.sequence,
            }
            for payment_type in types
        ]

    def action_add_payment_line(self, payment_type_id=None):
        """Agrega una línea desde los botones de medios (sin dropdown)."""
        self.ensure_one()
        tipo_id = payment_type_id or self.env.context.get("payment_type_id")
        if not tipo_id:
            return True
        tipo = self.env["ae360.custom.payment.type"].browse(int(tipo_id))
        if not tipo.exists() or tipo.company_id != self.company_id:
            raise UserError(_("Medio de pago no válido para esta compañía."))
        if self._ae360_payment_lines().filtered(lambda line: line.payment_type_id == tipo):
            return True
        breakdown = self._get_amounts_breakdown()
        if self.currency_id and self.currency_id.is_zero(breakdown["due"]):
            raise UserError(_("Esta factura ya no tiene saldo pendiente por cobrar."))
        if tipo.is_cash:
            amount = (
                breakdown["due"]
                if not self._ae360_payment_lines()
                else max(breakdown["remaining"], 0.0)
            )
            if self.currency_id and self.currency_id.is_zero(amount):
                amount = breakdown["due"]
        else:
            if breakdown["cash_covers_due"]:
                raise UserError(
                    _(
                        "El efectivo ya cubre el saldo pendiente (%(due)s). "
                        "Reduzca el monto en efectivo para agregar «%(name)s»."
                    )
                    % {
                        "due": self.currency_id.format(breakdown["due"]),
                        "name": tipo.name,
                    }
                )
            amount = max(breakdown["remaining"], 0.0)
            if self.currency_id and self.currency_id.is_zero(amount):
                raise UserError(
                    _(
                        "No queda saldo por aplicar con «%(name)s». "
                        "Pendiente: %(due)s · ya aplicado: %(applied)s."
                    )
                    % {
                        "name": tipo.name,
                        "due": self.currency_id.format(breakdown["due"]),
                        "applied": self.currency_id.format(breakdown["applied_total"]),
                    }
                )
        self.write(
            {
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "payment_type_id": tipo.id,
                            "amount": amount,
                            "cash_amount_received": amount if tipo.is_cash else 0.0,
                        },
                    )
                ]
            }
        )
        return True

    def _validate_lines(self):
        self.ensure_one()
        self._ae360_purge_empty_payment_lines()
        lines = self._ae360_payment_lines()
        if not lines:
            raise UserError(_("Agregue al menos un medio de pago."))
        if not self.currency_id:
            raise UserError(_("La factura no tiene moneda definida."))
        breakdown = self._get_amounts_breakdown()
        if self.currency_id.is_zero(breakdown["due"]):
            raise UserError(_("Esta factura ya no tiene saldo pendiente por cobrar."))
        if self.currency_id.is_zero(breakdown["applied_total"]):
            raise UserError(_("El total a registrar debe ser mayor que cero."))
        if breakdown["has_invalid_non_cash"]:
            raise UserError(
                _(
                    "El efectivo ya cubre el saldo pendiente. "
                    "No puede agregar otros medios de pago."
                )
            )
        for line in lines:
            line._validate_line()

    # ─────────────────────────────────────────────────────────────────────────
    # Acción principal: ramifica según el modo
    # ─────────────────────────────────────────────────────────────────────────

    def action_register_payments(self):
        """Registra cobro/pago y abre pantalla de progreso (impresión → Hacienda)."""
        self.ensure_one()
        if self.modo == "cobro":
            move = self._action_registrar_cobro_core()
            tras_cobro_declarado = True
        else:
            move = self._action_registrar_pago_core()
            tras_cobro_declarado = False
        try:
            move._ae360_encolar_fe_tras_registro_pago(tras_cobro_declarado=tras_cobro_declarado)
        except Exception:
            pass
        return move._ae360_action_progreso_modal(
            modo=self.modo,
            tras_cobro_declarado=tras_cobro_declarado,
        )

    # ── Modo cobro: declara, emite FE, NO concilia ────────────────────────────

    def _action_registrar_cobro_core(self):
        """Flujo 2, paso 1: guarda las declaraciones (sin impresión ni FE)."""
        move = self.move_id
        self.env.cr.execute(
            "SELECT id FROM account_move WHERE id = %s FOR UPDATE",
            (move.id,),
        )
        if move.state != "posted":
            raise UserError(_("Solo puede registrar cobros en facturas publicadas."))
        if move.ae360_cobro_state != "sin_cobro":
            raise UserError(_("Esta factura ya tiene un cobro declarado."))
        move._ae360_validar_saldo_cobro()
        self._validate_lines()

        Decl = self.env["ae360.cobro.declaracion"]
        for line in self._ae360_payment_lines():
            Decl.create(
                {
                    "move_id": move.id,
                    "payment_type_id": line.payment_type_id.id,
                    "amount": line.amount or 0.0,
                    "reference": line.reference or False,
                    "declared_by_id": self.env.user.id,
                }
            )

        move.ae360_cobro_state = "cobro_registrado"
        return move

    # ── Modo pago: concilia (lógica original) ────────────────────────────────

    def _reconcile_payment(self, payment, invoice, applied_amount):
        """Concilia como el asistente nativo de Odoo (por cuenta contable)."""
        domain = [
            ("parent_state", "=", "posted"),
            (
                "account_type",
                "in",
                self.env["account.payment"]._get_valid_payment_account_types(),
            ),
            ("reconciled", "=", False),
        ]
        payment_lines = payment.move_id.line_ids.filtered_domain(domain)
        invoice_lines = invoice.line_ids.filtered_domain(domain)
        if not payment_lines or not invoice_lines:
            raise UserError(
                _(
                    "No se encontraron líneas contables para conciliar el pago "
                    "con la factura %(factura)s."
                )
                % {"factura": invoice.display_name}
            )

        currency = invoice.currency_id or invoice.company_id.currency_id
        residual_before = abs(invoice.amount_residual)

        for account in payment_lines.account_id:
            lines_to_reconcile = (payment_lines + invoice_lines).filtered_domain(
                [
                    ("account_id", "=", account.id),
                    ("reconciled", "=", False),
                ]
            )
            if lines_to_reconcile:
                lines_to_reconcile.reconcile()

        invoice.matched_payment_ids += payment
        invoice.invalidate_recordset(["amount_residual", "payment_state"])
        residual_after = abs(invoice.amount_residual)
        if currency and not currency.is_zero(applied_amount):
            if currency.compare_amounts(residual_after, residual_before) >= 0:
                raise UserError(
                    _(
                        "El pago no redujo el saldo de la factura %(factura)s. "
                        "Revise la cuenta por cobrar del cliente y el diario del medio de pago."
                    )
                    % {"factura": invoice.display_name}
                )

    def _ae360_finalize_payment_after_reconcile(self, payment, invoice):
        """Caja AE360: la conciliación ya cerró la venta; el pago queda Pagado."""
        invoice.invalidate_recordset(["payment_state", "amount_residual"])
        if invoice.payment_state == "paid" and payment.state == "in_process":
            payment.state = "paid"

    def _action_registrar_pago_core(self):
        """Flujo 2 paso 2 / Flujo 3: crea pagos reales y reconcilia (sin impresión ni FE)."""
        move = self.move_id
        self.env.cr.execute(
            "SELECT id FROM account_move WHERE id = %s FOR UPDATE",
            (move.id,),
        )
        if move.state != "posted":
            raise UserError(_("Solo puede registrar pagos en facturas publicadas."))
        move._ae360_validar_saldo_cobro()
        self._validate_lines()
        session = self.env["ae360.cash.session"]._ae360_require_open_session()

        breakdown = self._get_amounts_breakdown()
        payments = self.env["account.payment"]
        valid_lines = self._ae360_payment_lines()
        for line, applied in zip(valid_lines, breakdown["applied_amounts"], strict=False):
            if self.currency_id.is_zero(applied):
                continue
            move.invalidate_recordset(["amount_residual", "payment_state"])
            move._ae360_validar_saldo_cobro()
            journal = line.payment_type_id._resolve_journal(move.company_id)
            method_line = line.payment_type_id._resolve_payment_method_line(journal)
            memo_parts = [self.communication or move.name or ""]
            if line.reference:
                memo_parts.append(line.reference)
            payment_vals = {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": move.commercial_partner_id.id,
                "amount": applied,
                "date": self.payment_date,
                "journal_id": journal.id,
                "payment_method_line_id": method_line.id,
                "memo": " · ".join(part for part in memo_parts if part),
                "ae360_custom_payment_type_id": line.payment_type_id.id,
                "ae360_payment_reference": line.reference or False,
                "ae360_is_custom_payment": True,
                "ae360_cash_session_id": session.id,
                "ae360_collected_by_id": self.env.user.id,
            }
            if line.is_cash:
                payment_vals.update(
                    {
                        "ae360_cash_amount_received": line.amount or 0.0,
                        "ae360_cash_change": max(0.0, (line.amount or 0.0) - applied),
                    }
                )
            payment = (
                self.env["account.payment"]
                .with_context(clean_context(self.env.context), default_move_id=False)
                .create(payment_vals)
            )
            payment.action_post()
            self._reconcile_payment(payment, move, applied)
            self._ae360_finalize_payment_after_reconcile(payment, move)
            payments |= payment

        if not payments:
            raise UserError(_("No hay montos aplicables para registrar."))

        # Marcar declaraciones como pagadas (Flujo 2)
        move.ae360_cobro_declaracion_ids.filtered(
            lambda d: d.state == "declarado"
        ).action_marcar_pagado()
        move.invalidate_recordset(["payment_state", "amount_residual"])
        if move.payment_state == "paid":
            if move.ae360_cobro_state == "cobro_registrado":
                move.ae360_cobro_state = "pagado"
        elif move.ae360_cobro_state == "pagado" and move._ae360_tiene_saldo_por_cobrar():
            move.ae360_cobro_state = "cobro_registrado"

        move.invalidate_recordset(["payment_state", "amount_residual"])
        return move
