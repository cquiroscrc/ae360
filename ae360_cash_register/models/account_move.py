# -*- coding: utf-8 -*-
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError, AccessError

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    # ── Flujo de facturación (espejo de la compañía, para usarlo en vistas) ──
    ae360_flujo_facturacion = fields.Selection(
        related="company_id.ae360_flujo_facturacion",
        string="Flujo de facturación",
    )

    # ── Campos para el Flujo 2 (Cobro + Pago cajero) ─────────────────────────
    ae360_cobro_state = fields.Selection(
        selection=[
            ("sin_cobro", "Sin cobro"),
            ("cobro_registrado", "Cobro registrado"),
            ("pagado", "Pagado"),
        ],
        string="Estado cobro AE360",
        default="sin_cobro",
        readonly=True,
        copy=False,
        index=True,
    )
    ae360_cobro_declaracion_ids = fields.One2many(
        comodel_name="ae360.cobro.declaracion",
        inverse_name="move_id",
        string="Declaraciones de cobro",
    )
    ae360_cobro_payment_type_id = fields.Many2one(
        comodel_name="ae360.custom.payment.type",
        string="Medio de pago",
        copy=False,
        domain="[('company_id', '=', company_id), ('active', '=', True)]",
        help="Forma de pago prevista que se enviará en la factura electrónica. El cajero registrará el monto real después.",
    )
    ae360_partner_display_name = fields.Char(
        string="Nombre cliente en comprobante",
        copy=False,
        help=(
            "Nombre mostrado en el comprobante impreso sin cambiar la ficha del cliente. "
            "Útil cuando el cliente solicita un nombre comercial distinto."
        ),
    )
    ae360_partner_display_name_effective = fields.Char(
        string="Cliente (comprobante)",
        compute="_compute_ae360_partner_display_name_effective",
    )

    # ── Campos computados para visibilidad de botones ─────────────────────────
    ae360_can_collect = fields.Boolean(compute="_compute_ae360_can_collect")
    ae360_has_open_session = fields.Boolean(compute="_compute_ae360_can_collect")
    ae360_puede_cobrar_flujo2 = fields.Boolean(compute="_compute_ae360_puede_cobrar_flujo2")
    ae360_puede_pagar_cajero = fields.Boolean(compute="_compute_ae360_puede_pagar_cajero")

    # ─────────────────────────────────────────────────────────────────────────
    # Helpers internos
    # ─────────────────────────────────────────────────────────────────────────

    def _ae360_es_factura_con_intencion_pago(self):
        """Flujo 2: factura de venta que exige intención de pago al confirmar."""
        self.ensure_one()
        flujo = self.company_id.ae360_flujo_facturacion or "caja_directa"
        return (
            flujo == "cobro_cajero"
            and self.move_type in ("out_invoice", "out_receipt")
        )

    def _ae360_sincronizar_medio_pago_fe_desde_intencion(self):
        for move in self:
            if not move.ae360_cobro_payment_type_id:
                continue
            medio = move.ae360_cobro_payment_type_id._ae360_medio_pago_fe()
            if medio and "l10n_cr_medio_pago" in move._fields:
                move.l10n_cr_medio_pago = medio

    @api.onchange("ae360_cobro_payment_type_id")
    def _onchange_ae360_cobro_payment_type_id(self):
        self._ae360_sincronizar_medio_pago_fe_desde_intencion()

    def _ae360_registrar_cobro_desde_intencion(self):
        """Declara la intención de pago (sin monto) tras confirmar la factura."""
        self.ensure_one()
        if self.ae360_cobro_state != "sin_cobro" or not self.ae360_cobro_payment_type_id:
            return False
        self.env["ae360.custom.payment.type"]._ae360_create_default_types()
        if not self.ae360_cobro_declaracion_ids.filtered(lambda d: d.state == "declarado"):
            self.env["ae360.cobro.declaracion"].create(
                {
                    "move_id": self.id,
                    "payment_type_id": self.ae360_cobro_payment_type_id.id,
                    "amount": 0.0,
                    "declared_by_id": self.env.user.id,
                }
            )
        self._ae360_sincronizar_medio_pago_fe_desde_intencion()
        self.ae360_cobro_state = "cobro_registrado"
        try:
            self._ae360_encolar_fe_tras_registro_pago(tras_cobro_declarado=True)
        except Exception:
            _logger.warning(
                "AE360: no se pudo encolar FE tras registrar cobro (id=%s).",
                self.id,
                exc_info=True,
            )
        return True


    def ae360_tramite_confirmar_cobro(self):
        """Confirma la factura y registra la intención de pago (paso 1 del progreso)."""
        self.ensure_one()
        if not self._ae360_es_factura_con_intencion_pago():
            return {
                "ok": False,
                "mensaje": _("Este flujo solo aplica en Cobro + Pago cajero."),
                "tipo": "warning",
            }
        if not self.ae360_cobro_payment_type_id:
            raise UserError(
                _("Seleccione la intención de pago antes de confirmar la factura.")
            )
        self._ae360_sincronizar_medio_pago_fe_desde_intencion()
        if self.state == "draft":
            super(
                AccountMove,
                self.with_context(l10n_cr_fe_sin_pdf_tras_publicar=True),
            ).action_post()
        if self.state != "posted":
            return {
                "ok": False,
                "mensaje": _("No se pudo confirmar la factura."),
                "tipo": "danger",
            }
        if self.ae360_cobro_state == "sin_cobro":
            self._ae360_registrar_cobro_desde_intencion()
        return {
            "ok": True,
            "mensaje": _("Factura confirmada"),
            "move_name": self.name or self.display_name,
            "tipo": "success",
        }


    def _ae360_action_progreso_modal(self, modo="cobro", tras_cobro_declarado=True):
        """Abre modal de progreso (impresión); FE ya va en segundo plano."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "ae360_cash_register.PaymentProgress",
            "params": {
                "move_id": self.id,
                "modo": modo,
                "tras_cobro_declarado": tras_cobro_declarado,
                "move_name": self.name or self.display_name,
                "use_modal": True,
            },
        }

    def _ae360_action_form_con_progreso(self, modo="cobro", tras_cobro_declarado=True):
        return self._ae360_action_progreso_modal(modo=modo, tras_cobro_declarado=tras_cobro_declarado)

    def action_post(self):
        pendientes = self.filtered(lambda m: m._ae360_es_factura_con_intencion_pago())
        for move in pendientes:
            if not move.ae360_cobro_payment_type_id:
                raise UserError(
                    _("Seleccione la intención de pago antes de confirmar la factura.")
                )
            move._ae360_sincronizar_medio_pago_fe_desde_intencion()
        res = super().action_post()
        tramite = pendientes.filtered(
            lambda m: m.state == "posted" and m.ae360_cobro_state == "sin_cobro"
        )
        for move in tramite:
            move._ae360_registrar_cobro_desde_intencion()
        return res

    def _ae360_tiene_saldo_por_cobrar(self):
        """True si la factura aún admite cobro (saldo > 0 y no pagada/revertida)."""
        self.ensure_one()
        if self.state != "posted":
            return False
        if self.move_type not in ("out_invoice", "out_receipt"):
            return False
        if self.payment_state in ("paid", "reversed"):
            return False
        currency = self.currency_id or self.company_id.currency_id
        if not currency or currency.is_zero(self.amount_residual):
            return False
        return True

    def _ae360_permite_pago_cajero_flujo2(self):
        """Flujo 2 paso 2: cajero puede cobrar el saldo pendiente."""
        self.ensure_one()
        if self.ae360_cobro_state == "cobro_registrado":
            return True
        # Cobro marcado «pagado» pero quedó saldo (pago parcial o crédito aplicado).
        return (
            self.ae360_cobro_state == "pagado"
            and self._ae360_tiene_saldo_por_cobrar()
        )

    def _ae360_pagos_ae360_en_proceso(self):
        """Pagos de caja AE360 vinculados a la factura que siguen en in_process."""
        self.ensure_one()
        self.invalidate_recordset(
            ["reconciled_payment_ids", "matched_payment_ids", "amount_residual"]
        )
        pagos = self.reconciled_payment_ids.filtered(
            lambda p: p.state == "in_process" and p._ae360_es_pago_caja()
        )
        extra = self.env["account.payment"].sudo().search(
            [
                ("state", "=", "in_process"),
                ("reconciled_invoice_ids", "in", self.id),
            ]
        ).filtered(lambda p: p._ae360_es_pago_caja())
        return pagos | extra

    def _ae360_cancelar_pagos_ae360_colgados(self):
        """Cancela pagos AE360 en in_process que no cerraron el saldo (intento fallido)."""
        self.ensure_one()
        currency = self.currency_id or self.company_id.currency_id
        if not currency or currency.is_zero(self.amount_residual):
            return
        colgados = self._ae360_pagos_ae360_en_proceso()
        for payment in colgados:
            try:
                payment._ae360_force_cancel_colgado()
            except Exception:
                _logger.warning(
                    "AE360: no se pudo cancelar el pago colgado %s de %s.",
                    payment.name,
                    self.name,
                    exc_info=True,
                )
        self.invalidate_recordset(
            ["reconciled_payment_ids", "matched_payment_ids", "payment_state", "amount_residual"]
        )

    def _ae360_validar_saldo_cobro(self):
        """Impide cobrar facturas ya saldadas o con pagos AE360 sin conciliar."""
        self.ensure_one()
        self.invalidate_recordset(["payment_state", "amount_residual"])
        if not self._ae360_tiene_saldo_por_cobrar():
            raise UserError(_("Esta factura ya está pagada o no tiene saldo pendiente."))
        self._ae360_cancelar_pagos_ae360_colgados()
        en_proceso = self._ae360_pagos_ae360_en_proceso()
        if en_proceso:
            raise UserError(
                _(
                    "Hay pagos AE360 en proceso para esta factura (%(pagos)s). "
                    "Verifique la conciliación antes de registrar otro cobro."
                )
                % {"pagos": ", ".join(en_proceso.mapped("name"))}
            )

    # ─────────────────────────────────────────────────────────────────────────
    # Campos computados
    # ─────────────────────────────────────────────────────────────────────────

    @api.depends("partner_id", "ae360_partner_display_name")
    def _compute_ae360_partner_display_name_effective(self):
        for move in self:
            nombre_manual = (move.ae360_partner_display_name or "").strip()
            move.ae360_partner_display_name_effective = (
                nombre_manual or (move.partner_id.name or "").strip()
            )

    @api.depends("state", "payment_state", "move_type", "invoice_user_id", "amount_residual")
    def _compute_ae360_can_collect(self):
        """Visible para cajero/cobrador con sesión abierta (Flujo Caja directa)."""
        session_model = self.env["ae360.cash.session"]
        user = self.env.user
        is_collector = user.has_group("ae360_cash_register.group_collector")
        is_cashier = user.has_group("ae360_cash_register.group_cashier")
        open_session = bool(session_model._ae360_get_open_session(user=user))
        for move in self:
            move.ae360_has_open_session = open_session
            move.ae360_can_collect = False
            if not move._ae360_tiene_saldo_por_cobrar():
                continue
            if not (is_collector or is_cashier):
                continue
            if not open_session:
                continue
            if is_cashier:
                move.ae360_can_collect = True
                continue
            if is_collector and (
                not move.invoice_user_id or move.invoice_user_id == user
            ):
                move.ae360_can_collect = True

    @api.depends(
        "state", "payment_state", "move_type", "amount_residual",
        "ae360_cobro_state", "company_id.ae360_flujo_facturacion",
    )
    def _compute_ae360_puede_cobrar_flujo2(self):
        """Botón 'Registrar cobro' — Flujo 2: cualquier usuario con acceso a facturas."""
        can_write_move = self[:1].has_access("write")
        for move in self:
            flujo = move.company_id.ae360_flujo_facturacion or "caja_directa"
            move.ae360_puede_cobrar_flujo2 = (
                flujo == "cobro_cajero"
                and can_write_move
                and move._ae360_tiene_saldo_por_cobrar()
                and move.ae360_cobro_state == "sin_cobro"
            )

    @api.depends(
        "state", "payment_state", "move_type", "amount_residual",
        "ae360_cobro_state", "company_id.ae360_flujo_facturacion",
    )
    def _compute_ae360_puede_pagar_cajero(self):
        """Botón 'Pagar (cajero)' — Flujo 2: solo cajero con sesión y cobro registrado."""
        session_model = self.env["ae360.cash.session"]
        user = self.env.user
        is_cashier = user.has_group("ae360_cash_register.group_cashier")
        open_session = bool(session_model._ae360_get_open_session(user=user))
        for move in self:
            flujo = move.company_id.ae360_flujo_facturacion or "caja_directa"
            move.ae360_puede_pagar_cajero = (
                flujo == "cobro_cajero"
                and is_cashier
                and open_session
                and move._ae360_permite_pago_cajero_flujo2()
                and move._ae360_tiene_saldo_por_cobrar()
            )

    def _ae360_can_edit_customer_on_posted_move(self):
        """Permite editar datos visibles del cliente antes de cobro/impresión/pago."""
        self.ensure_one()
        if self.state != "posted":
            return True
        if self.move_type not in ("out_invoice", "out_refund", "out_receipt"):
            return False
        if self.payment_state != "not_paid":
            return False
        if self.ae360_cobro_state != "sin_cobro":
            return False
        if self.reconciled_payment_ids:
            return False
        return True

    def _ae360_tramitar_intencion_en_posted(self):
        """Facturas ya publicadas: solo registra la intención; el progreso lo abre el cliente."""
        for move in self:
            move._ae360_registrar_cobro_desde_intencion()

    def write(self, vals):
        """Restringe edición del nombre mostrado en comprobante en posteadas."""
        if "ae360_partner_display_name" in vals and not self.env.context.get(
            "skip_readonly_check"
        ):
            posted_moves = self.filtered(lambda move: move.state == "posted")
            if posted_moves:
                blocked_moves = posted_moves.filtered(
                    lambda move: not move._ae360_can_edit_customer_on_posted_move()
                )
                if blocked_moves:
                    raise UserError(
                        _(
                            "Solo puede cambiar el nombre mostrado del cliente en facturas "
                            "posteadas que aún no han iniciado cobro/pago. "
                            "Facturas bloqueadas: %(moves)s"
                        )
                        % {"moves": ", ".join(blocked_moves.mapped("name"))}
                    )
        res = super().write(vals)
        if "ae360_cobro_payment_type_id" in vals:
            posted = self.filtered(
                lambda m: m.state == "posted"
                and m._ae360_es_factura_con_intencion_pago()
                and m.ae360_cobro_state == "sin_cobro"
                and m.ae360_cobro_payment_type_id
            )
            if posted:
                posted._ae360_sincronizar_medio_pago_fe_desde_intencion()
                posted._ae360_tramitar_intencion_en_posted()
        return res

    # ─────────────────────────────────────────────────────────────────────────
    # Control de acceso compartido
    # ─────────────────────────────────────────────────────────────────────────

    def _ae360_check_collect_access(self):
        self.ensure_one()
        user = self.env.user
        if not user.has_group("ae360_cash_register.group_collector") and not user.has_group(
            "ae360_cash_register.group_cashier"
        ):
            raise AccessError(
                _("No tiene permiso para cobrar facturas. Solicite el rol Cobrador o Cajero.")
            )
        if user.has_group("ae360_cash_register.group_cashier"):
            return
        if self.invoice_user_id and self.invoice_user_id != user:
            raise AccessError(
                _("Solo puede cobrar sus propias facturas (vendedor asignado: %(seller)s).")
                % {"seller": self.invoice_user_id.display_name}
            )

    # ─────────────────────────────────────────────────────────────────────────
    # Acciones — Flujo 3 (AE360 Caja directa, flujo original)
    # ─────────────────────────────────────────────────────────────────────────

    def action_ae360_register_custom_payments(self):
        """Abre la pantalla de pagos mixtos AE360 (Flujo Caja directa)."""
        self.ensure_one()
        self._ae360_check_collect_access()
        self.env["ae360.cash.session"]._ae360_require_open_session()
        if self.state != "posted":
            raise UserError(_("Solo puede registrar pagos en facturas publicadas."))
        if self.move_type not in ("out_invoice", "out_refund", "out_receipt"):
            raise UserError(
                _("La pantalla de pagos AE360 aplica a facturas y recibos de cliente.")
            )
        self._ae360_cancelar_pagos_ae360_colgados()
        self._ae360_validar_saldo_cobro()
        return {
            "type": "ir.actions.act_window",
            "name": _("Registrar pagos"),
            "res_model": "ae360.invoice.payment.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "account.move",
                "active_id": self.id,
                "default_move_id": self.id,
                "default_modo": "pago",
            },
        }

    def action_ae360_collect_from_queue(self):
        """Acción desde la cola Facturas por Validar (Flujo Caja directa)."""
        return self.action_ae360_register_custom_payments()

    # ─────────────────────────────────────────────────────────────────────────
    # Acciones — Flujo 2 (Cobro + Pago cajero)
    # ─────────────────────────────────────────────────────────────────────────

    def action_ae360_cobro(self):
        """Compatibilidad: tramita intención de pago en facturas antiguas ya publicadas."""
        self.ensure_one()
        if not self.has_access("write"):
            raise AccessError(_("No tiene permiso para registrar un cobro en facturas."))
        self.check_access_rule("write")
        if not self._ae360_es_factura_con_intencion_pago():
            raise UserError(
                _("La intención de pago solo aplica en el flujo «Cobro + Pago cajero».")
            )
        if self.state != "posted":
            raise UserError(_("Solo puede tramitar cobros en facturas publicadas."))
        if not self.ae360_cobro_payment_type_id:
            raise UserError(_("Seleccione la intención de pago en la factura."))
        self._ae360_validar_saldo_cobro()
        if not self._ae360_registrar_cobro_desde_intencion():
            raise UserError(_("Esta factura ya tiene la intención de pago registrada."))
        return self._ae360_action_progreso_modal()

    def action_ae360_pago_cajero(self):
        """Flujo 2 — paso 2: cajero confirma recepción del dinero y reconcilia.

        Solo visible para cajeros con sesión abierta y cobro ya declarado.
        Abre el wizard en modo 'pago', pre-llenado con las declaraciones.
        """
        self.ensure_one()
        user = self.env.user
        if not user.has_group("ae360_cash_register.group_cashier"):
            raise AccessError(_("Solo los cajeros pueden registrar el pago final."))
        self.env["ae360.cash.session"]._ae360_require_open_session()
        if not self._ae360_permite_pago_cajero_flujo2():
            raise UserError(_("Esta factura no tiene un cobro declarado pendiente de pago."))
        if (
            self.ae360_cobro_state == "pagado"
            and self._ae360_tiene_saldo_por_cobrar()
        ):
            self.ae360_cobro_state = "cobro_registrado"
        self._ae360_cancelar_pagos_ae360_colgados()
        self._ae360_validar_saldo_cobro()
        return {
            "type": "ir.actions.act_window",
            "name": _("Confirmar Pago"),
            "res_model": "ae360.invoice.payment.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "account.move",
                "active_id": self.id,
                "default_move_id": self.id,
                "default_modo": "pago",
            },
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Cola de facturas (cashier queue) — acción auxiliar
    # ─────────────────────────────────────────────────────────────────────────

    def action_ae360_collect_from_queue_flujo2(self):
        """Desde la cola cajero en Flujo 2: va al paso que corresponda."""
        self.ensure_one()
        if self.ae360_cobro_state == "sin_cobro":
            return self.action_ae360_cobro()
        return self.action_ae360_pago_cajero()

    def action_ae360_open_invoice_form(self):
        """Abre el formulario estándar de factura (editable, con botones AE360)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "account.move",
            "res_id": self.id,
            "view_mode": "form",
            "view_id": self.env.ref("account.view_move_form").id,
            "target": "current",
            "context": dict(self.env.context),
        }

    def action_ae360_ver_lineas_factura(self):
        """Abre un popup con el detalle de líneas de la factura (solo lectura)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Artículos — %s") % self.name,
            "res_model": "account.move",
            "res_id": self.id,
            "view_mode": "form",
            "view_id": self.env.ref(
                "ae360_cash_register.view_account_move_cashier_detail_form"
            ).id,
            "target": "new",
            "flags": {"mode": "readonly"},
            "context": {"create": False, "edit": False},
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Post-registro: impresión + FE (expectativa del cliente tras cobrar/pagar)
    # ─────────────────────────────────────────────────────────────────────────

    def _ae360_fe_instalado(self):
        return bool(
            self.env["ir.module.module"].sudo().search_count(
                [("name", "=", "ae360_fe"), ("state", "=", "installed")]
            )
        )

    def _ae360_puede_emitir_fe_tras_cobro_declarado(self):
        """Flujo 2: emitir FE al declarar cobro, antes del pago del cajero."""
        self.ensure_one()
        fe_habilitado = getattr(self.company_id, "l10n_cr_fe_habilitado", False)
        return (
            self.company_id.ae360_flujo_facturacion == "cobro_cajero"
            and self.ae360_cobro_state == "cobro_registrado"
            and self.state == "posted"
            and self.move_type in ("out_invoice", "out_refund")
            and fe_habilitado
        )


    def _l10n_cr_fe_cumple_condicion_pago_emision(self):
        """Cobro declarado en flujo cajero cuenta como listo para FE (sin esperar pago)."""
        if self._ae360_puede_emitir_fe_tras_cobro_declarado():
            return True
        return super()._l10n_cr_fe_cumple_condicion_pago_emision()

    def _ae360_marcar_fe_pendiente_y_disparar_cron(self):
        """Marca pendiente y dispara cron FE sin recargar el registro de Odoo."""
        if "l10n_cr_fe_estado" in self._fields and self.l10n_cr_fe_estado == "na":
            self.write({"l10n_cr_fe_estado": "pendiente"})
        cron = self.env.ref(
            "ae360_fe.cron_fe_emitir_ventas_pagadas_pendientes",
            raise_if_not_found=False,
        )
        if cron:
            cron._trigger()

    def _ae360_automatizar_tras_registro_pago(self, tras_cobro_declarado=False):
        """Impresión directa y envío inmediato a Hacienda tras registrar cobro/pago."""
        self.ensure_one()
        self._ae360_imprimir_directo_tras_cobro()
        self._ae360_ejecutar_fe_tras_registro_pago(tras_cobro_declarado=tras_cobro_declarado)

    def _ae360_ejecutar_fe_tras_registro_pago(self, tras_cobro_declarado=False):
        """Envía a Hacienda si aplica; reutilizable desde el asistente de progreso."""
        self.ensure_one()
        if self.l10n_cr_fe_clave or self.l10n_cr_fe_estado in (
            "enviado",
            "procesando",
            "aceptado",
            "aceptado_par",
            "rechazado",
        ):
            return {
                "ok": True,
                "omitido": True,
                "mensaje": _("El comprobante ya fue enviado o está en trámite."),
                "tipo": "info",
            }

        if "l10n_cr_fe_estado" not in self._fields or not self._ae360_fe_instalado():
            return {"ok": True, "omitido": True, "mensaje": _("FE no disponible."), "tipo": "info"}

        try:
            if tras_cobro_declarado and self._ae360_puede_emitir_fe_tras_cobro_declarado():
                self.with_context(
                    ae360_fe_tras_cobro_declarado=True,
                    l10n_cr_fe_log_origen=_("Cobro AE360"),
                )._l10n_cr_fe_ejecutar_envio_hacienda()
                return {
                    "ok": True,
                    "mensaje": _("Factura enviada a Hacienda."),
                    "tipo": "success",
                }
            if (
                hasattr(self, "_l10n_cr_fe_es_candidata_emision_automatica")
                and self._l10n_cr_fe_es_candidata_emision_automatica()
            ):
                self.with_context(
                    l10n_cr_fe_log_origen=_("Pago AE360"),
                )._l10n_cr_fe_ejecutar_envio_hacienda()
                return {
                    "ok": True,
                    "mensaje": _("Factura enviada a Hacienda."),
                    "tipo": "success",
                }
            if hasattr(self, "_l10n_cr_fe_programar_emision_tras_pago"):
                self._l10n_cr_fe_programar_emision_tras_pago()
                return {
                    "ok": True,
                    "omitido": True,
                    "mensaje": _("Emisión FE programada en cola."),
                    "tipo": "info",
                }
            return {
                "ok": True,
                "omitido": True,
                "mensaje": _("No requiere envío a Hacienda en este momento."),
                "tipo": "info",
            }
        except Exception as error:
            _logger.warning(
                "AE360: envío FE automático falló para %s; se encola reintento.",
                self.name,
                exc_info=True,
            )
            if hasattr(self, "_l10n_cr_fe_programar_emision_tras_pago"):
                try:
                    self._l10n_cr_fe_programar_emision_tras_pago()
                    return {
                        "ok": False,
                        "mensaje": _(
                            "No se pudo enviar a Hacienda de inmediato; "
                            "se encoló un reintento."
                        ),
                        "tipo": "warning",
                    }
                except Exception:
                    _logger.warning(
                        "AE360: no se pudo encolar emisión FE para %s.",
                        self.name,
                        exc_info=True,
                    )
            return {
                "ok": False,
                "mensaje": str(error) or _("Error al enviar a Hacienda."),
                "tipo": "danger",
            }


    def _ae360_encolar_fe_tras_registro_pago(self, tras_cobro_declarado=False):
        """Encola envío FE en segundo plano; el vendedor no debe esperar la respuesta."""
        self.ensure_one()
        if "l10n_cr_fe_estado" not in self._fields or not self._ae360_fe_instalado():
            return {"ok": True, "omitido": True, "mensaje": _("FE no disponible."), "tipo": "info"}

        if tras_cobro_declarado and self._ae360_puede_emitir_fe_tras_cobro_declarado():
            move_ctx = self.with_context(
                ae360_fe_tras_cobro_declarado=True,
                l10n_cr_fe_log_origen=_("Cobro AE360"),
            )
            if not move_ctx._l10n_cr_fe_es_candidata_emision_automatica():
                return {
                    "ok": True,
                    "omitido": True,
                    "mensaje": _("No requiere envío a Hacienda en este momento."),
                    "tipo": "info",
                }
            self._ae360_marcar_fe_pendiente_y_disparar_cron()
            return {
                "ok": True,
                "encolado": True,
                "mensaje": _("Envío a Hacienda programado en segundo plano."),
                "tipo": "info",
            }

        if (
            hasattr(self, "_l10n_cr_fe_es_candidata_emision_automatica")
            and self._l10n_cr_fe_es_candidata_emision_automatica()
            and hasattr(self, "_l10n_cr_fe_programar_emision_tras_pago")
        ):
            self._ae360_marcar_fe_pendiente_y_disparar_cron()
            return {
                "ok": True,
                "encolado": True,
                "mensaje": _("Envío a Hacienda programado en segundo plano."),
                "tipo": "info",
            }

        return {
            "ok": True,
            "omitido": True,
            "mensaje": _("No requiere envío a Hacienda en este momento."),
            "tipo": "info",
        }

    def ae360_tramite_post_registro_imprimir(self):
        """Paso de impresión para la UI de progreso tras cobro/pago."""
        self.ensure_one()
        return self._ae360_imprimir_directo_tras_cobro(notificar=False)

    def ae360_tramite_post_registro_fe(self, tras_cobro_declarado=False):
        """Encola FE en segundo plano (no bloquea al vendedor)."""
        self.ensure_one()
        return self._ae360_encolar_fe_tras_registro_pago(
            tras_cobro_declarado=tras_cobro_declarado
        )

    def _ae360_imprimir_directo_tras_cobro(self, notificar=True):
        """Envía el ticket a la impresora por defecto sin abrir ningún diálogo."""
        self.ensure_one()
        resultado = self._ae360_imprimir_directo_tras_cobro_result()
        if notificar and resultado.get("mensaje"):
            self._ae360_notificar_resultado_impresion_cobro(
                resultado.get("titulo") or _("Impresión"),
                resultado["mensaje"],
                resultado.get("tipo", "info"),
            )
        return resultado

    def _ae360_imprimir_directo_tras_cobro_result(self):
        """Intenta imprimir y devuelve un dict para la UI de progreso."""
        self.ensure_one()

        if "ae360.impresion.wizard" not in self.env:
            return {
                "ok": True,
                "omitido": True,
                "titulo": _("Impresión omitida"),
                "mensaje": _("Módulo de impresión no instalado."),
                "tipo": "info",
            }

        ImpWizard = self.env["ae360.impresion.wizard"]
        if "ae360.print.default" not in self.env or "ae360.impresora" not in self.env:
            return {
                "ok": True,
                "omitido": True,
                "titulo": _("Impresión omitida"),
                "mensaje": _("Módulo de impresión no disponible."),
                "tipo": "info",
            }

        PrintDefault = self.env["ae360.print.default"]
        Impresora = self.env["ae360.impresora"]

        context_key = "print:facturas"
        company_id = (self.company_id or self.env.company).id
        user_id = self.env.user.id

        # 1) Preferencia guardada por este usuario (o la compañía)
        impresora = PrintDefault.sudo().get_default_printer(company_id, user_id, context_key)

        # 2) Si no hay preferencia, usar cualquier impresora activa para facturas
        if not impresora:
            impresora = Impresora.search([
                ("activa", "=", True),
                ("company_id", "=", company_id),
                ("proposito", "=", "facturas"),
            ], order="por_defecto DESC, orden_seleccion ASC, id ASC", limit=1)

        if not impresora:
            _logger.info(
                "AE360: No hay impresora configurada para facturas; "
                "se omite la impresión automática tras cobro de %s.", self.name
            )
            return {
                "ok": False,
                "omitido": True,
                "titulo": _("Impresión omitida"),
                "mensaje": _(
                    "No hay impresora configurada para facturas. "
                    "Configure una en AE360 → Impresión o use «Imprimir directo» en la factura."
                ),
                "tipo": "warning",
            }

        try:
            wizard = ImpWizard.create({
                "proposito": "facturas",
                "company_id": company_id,
                "impresora_id": impresora.id,
                "move_id": self.id,
            })
            wizard.action_imprimir()
            if wizard.estado_conexion in ("en_linea", "ok"):
                return {
                    "ok": True,
                    "titulo": _("Impresión enviada"),
                    "mensaje": _("El comprobante %(doc)s se envió a %(imp)s.")
                    % {"doc": self.name, "imp": impresora.display_name},
                    "tipo": "success",
                }
            if wizard.mensaje_resultado:
                return {
                    "ok": False,
                    "titulo": _("Impresión con incidencia"),
                    "mensaje": wizard.mensaje_resultado,
                    "tipo": "warning",
                }
            return {
                "ok": False,
                "titulo": _("Impresión con incidencia"),
                "mensaje": _("No se recibió confirmación de la impresora."),
                "tipo": "warning",
            }
        except Exception as error:
            _logger.warning(
                "AE360: No se pudo imprimir automáticamente tras cobro de %s. "
                "El cobro sí fue registrado; verifique la conexión con la impresora.",
                self.name,
                exc_info=True,
            )
            return {
                "ok": False,
                "titulo": _("Error de impresión"),
                "mensaje": str(error)
                or _(
                    "No se pudo imprimir automáticamente. "
                    "El cobro sí fue registrado; verifique la impresora."
                ),
                "tipo": "danger",
            }

    def _ae360_notificar_resultado_impresion_cobro(self, titulo, mensaje, tipo="info"):
        """Aviso no bloqueante en pantalla tras intentar imprimir al registrar cobro/pago."""
        self.ensure_one()
        if not mensaje:
            return
        self.env.user._bus_send(
            "simple_notification",
            {
                "title": titulo,
                "message": mensaje,
                "type": tipo,
                "sticky": tipo in ("danger", "warning"),
            },
        )
