# -*- coding: utf-8 -*-
from odoo import _, api, models
from odoo.exceptions import AccessError


class Ae360ConfigPanelCash(models.AbstractModel):
    _inherit = "ae360.config.panel"

    @api.model
    def _usuario_puede_dashboard_ae360(self):
        user = self.env.user
        if user.has_group("ae360_cash_register.group_collector"):
            return True
        if user.has_group("ae360_cash_register.group_cashier"):
            return True
        if user.has_group("ae360_cash_register.group_cash_manager"):
            return True
        return super()._usuario_puede_dashboard_ae360()

    @api.model
    def _obtener_pestanas(self, modulos):
        pestanas = super()._obtener_pestanas(modulos)
        if modulos.get("ae360_cash_register") and not self._usuario_puede_panel():
            for pestana in pestanas:
                if pestana.get("id") == "cajas":
                    pestana["label"] = _("Cobro en caja")
        return pestanas

    @api.model
    def _roles_caja_usuario(self):
        user = self.env.user
        es_cajero = user.has_group("ae360_cash_register.group_cashier")
        es_cobrador = user.has_group("ae360_cash_register.group_collector")
        es_supervisor = user.has_group("ae360_cash_register.group_cash_manager")
        return {
            "es_cajero": es_cajero,
            "es_cobrador": es_cobrador,
            "es_supervisor_caja": es_supervisor,
            "puede_sesion_caja": es_cajero or es_cobrador or es_supervisor,
            "puede_configurar_cajas": self._usuario_puede_panel(),
        }

    @api.model
    def _datos_operacion_caja(self):
        session_model = self.env["ae360.cash.session"]
        session = session_model._ae360_get_open_session(user=self.env.user)
        return {
            "sesion_abierta": bool(session),
            "sesion_nombre": session.display_name if session else "",
            "caja_nombre": session.register_id.name if session and session.register_id else "",
        }

    @api.model
    def obtener_dashboard_inicial(self):
        data = super().obtener_dashboard_inicial()
        if not data.get("modulos", {}).get("ae360_cash_register"):
            return data
        roles = self._roles_caja_usuario()
        data.update(roles)
        data["caja_operacion"] = self._datos_operacion_caja()
        if not roles["puede_configurar_cajas"]:
            return data
        company = self.env.company
        registers = self.env["ae360.cash.register"].search(
            [("company_id", "=", company.id), ("active", "=", True)],
            order="sequence, name, id",
        )
        payment_types = self.env["ae360.custom.payment.type"].search(
            [("company_id", "=", company.id)],
            order="sequence, name, id",
        )
        data.update(
            {
                "config_cajas": {
                    "default_register_id": company.ae360_default_cash_register_id.id or False,
                    "diff_tolerance": company.ae360_cash_diff_tolerance or 0.0,
                    "flujo_facturacion": company.ae360_flujo_facturacion or "caja_directa",
                    "currency_symbol": company.currency_id.symbol or "",
                },
                "cajas_disponibles": [{"id": reg.id, "name": reg.name} for reg in registers],
                "tipos_pago": [
                    {
                        "id": tipo.id,
                        "name": tipo.name,
                        "code": tipo.code,
                        "is_cash": tipo.is_cash,
                        "requires_reference": tipo.requires_reference,
                        "active": tipo.active,
                    }
                    for tipo in payment_types
                ],
            }
        )
        return data

    @api.model
    def guardar_config_cajas(self, valores):
        if not self._usuario_puede_panel():
            raise AccessError(_("No tiene permiso para configurar cajas AE360."))
        if not isinstance(valores, dict):
            raise AccessError(_("Datos inválidos."))
        company = self.env.company
        register_id = valores.get("default_register_id") or False
        if register_id:
            register = self.env["ae360.cash.register"].browse(register_id)
            if register.company_id != company:
                raise AccessError(_("La caja seleccionada no pertenece a la compañía activa."))
        company.write(
            {
                "ae360_default_cash_register_id": register_id,
                "ae360_cash_diff_tolerance": float(valores.get("diff_tolerance") or 0.0),
                "ae360_flujo_facturacion": (valores.get("flujo_facturacion") or "caja_directa"),
            }
        )
        return True

    @api.model
    def guardar_tipo_pago(self, tipo_id, valores):
        if not self._usuario_puede_panel():
            raise AccessError(_("No tiene permiso para editar tipos de pago."))
        if not isinstance(valores, dict):
            raise AccessError(_("Datos inválidos."))
        tipo = self.env["ae360.custom.payment.type"].browse(tipo_id)
        if not tipo or tipo.company_id != self.env.company:
            raise AccessError(_("Tipo de pago no encontrado."))
        campos = {}
        if "name" in valores:
            campos["name"] = valores["name"]
        if "is_cash" in valores:
            campos["is_cash"] = bool(valores["is_cash"])
        if "requires_reference" in valores:
            campos["requires_reference"] = bool(valores["requires_reference"])
        if "active" in valores:
            campos["active"] = bool(valores["active"])
        if campos:
            tipo.write(campos)
        return True
