# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class Ae360CustomPaymentType(models.Model):
    _name = "ae360.custom.payment.type"
    _description = "Tipo de pago AE360"
    _order = "sequence, name, id"

    name = fields.Char(string="Nombre", required=True, translate=True)
    code = fields.Char(
        string="Código",
        required=True,
        help="Identificador interno (p. ej. cash, card, sinpe).",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Compañía",
        required=True,
        default=lambda self: self.env.company,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Diario contable",
        domain="[('company_id', '=', company_id), ('type', 'in', ('cash', 'bank', 'credit'))]",
        help="Diario donde se registrará el pago. Si está vacío, se usa el primero "
        "del tipo indicado en «Tipo de diario».",
    )
    journal_category = fields.Selection(
        selection=[
            ("cash", "Efectivo"),
            ("bank", "Banco"),
        ],
        string="Tipo de diario (reserva)",
        default="bank",
        required=True,
    )
    payment_method_line_id = fields.Many2one(
        comodel_name="account.payment.method.line",
        string="Método de pago Odoo",
        domain="[('journal_id', '=', journal_id), ('payment_type', '=', 'inbound')]",
        help="Opcional. Si no se indica, se usa el primer método entrante del diario.",
    )
    is_cash = fields.Boolean(
        string="Es efectivo (vuelto)",
        help="Muestra campos de efectivo recibido y vuelto en la pantalla de pagos.",
    )
    requires_reference = fields.Boolean(
        string="Requiere referencia",
        help="Obliga a capturar número de SINPE, cheque, transferencia, etc.",
    )
    reference_label = fields.Char(
        string="Etiqueta de referencia",
        default="Referencia",
        translate=True,
    )
    l10n_cr_medio_pago = fields.Selection(
        selection="_selection_l10n_cr_medio_pago",
        string="Medio de pago FE",
        help="Código Hacienda para «TipoMedioPago» al declarar cobro. Si está vacío, se infiere del código interno.",
    )

    @api.model
    def _selection_l10n_cr_medio_pago(self):
        if "l10n_cr.codigo_catalogo_fe" in self.env:
            return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia("medio_pago")
        return [
            ("01", "Efectivo"),
            ("02", "Tarjeta"),
            ("03", "Cheque"),
            ("04", "Transferencia"),
        ]

    def _ae360_medio_pago_fe(self):
        """Código «TipoMedioPago» para emisión FE tras declarar cobro."""
        self.ensure_one()
        if self.l10n_cr_medio_pago:
            return self.l10n_cr_medio_pago
        por_codigo = {
            "cash": "01",
            "card": "02",
            "check": "03",
            "sinpe": "04",
            "sinpe_mobile": "04",
            "transfer": "04",
        }
        return por_codigo.get((self.code or "").strip().lower(), "01")


    _sql_constraints = [
        (
            "code_company_uniq",
            "unique(code, company_id)",
            "El código del tipo de pago debe ser único por compañía.",
        ),
    ]

    @api.model
    def _ae360_create_default_types(self):
        """Crea tipos de pago por compañía si no existen."""
        templates = [
            ("cash", "Efectivo", True, False, "cash", "Referencia"),
            ("card", "Tarjeta", False, True, "bank", "Autorización / referencia"),
            ("sinpe", "SINPE", False, True, "bank", "N.° SINPE"),
            ("sinpe_mobile", "SINPE Móvil", False, True, "bank", "N.° SINPE Móvil"),
            ("check", "Cheque", False, True, "bank", "N.° cheque"),
            ("transfer", "Transferencia bancaria", False, True, "bank", "N.° comprobante"),
        ]
        PaymentType = self.sudo()
        for company in self.env["res.company"].search([]):
            for seq, (code, name, is_cash, req_ref, jcat, ref_label) in enumerate(
                templates, start=1
            ):
                existing = PaymentType.search(
                    [("code", "=", code), ("company_id", "=", company.id)],
                    limit=1,
                )
                if existing:
                    continue
                PaymentType.create(
                    {
                        "code": code,
                        "name": name,
                        "sequence": seq * 10,
                        "company_id": company.id,
                        "is_cash": is_cash,
                        "requires_reference": req_ref,
                        "journal_category": jcat,
                        "reference_label": ref_label,
                    }
                )
        PaymentType._ae360_assign_default_journals_all_companies()

    @api.model
    def _ae360_assign_default_journals_all_companies(self):
        for company in self.env["res.company"].search([]):
            types = self.search([("company_id", "=", company.id)])
            for payment_type in types:
                payment_type._ensure_journal(company)

    def _ensure_journal(self, company=None):
        self.ensure_one()
        company = company or self.company_id
        if self.journal_id and self.journal_id.company_id == company:
            return self.journal_id
        journal = self.env["account.journal"].search(
            [
                ("company_id", "=", company.id),
                ("type", "=", self.journal_category),
            ],
            limit=1,
        )
        if journal:
            self.journal_id = journal.id
        return journal

    def _resolve_journal(self, company=None):
        self.ensure_one()
        company = company or self.company_id
        if self.journal_id and self.journal_id.company_id == company:
            return self.journal_id
        journal = self.env["account.journal"].search(
            [
                ("company_id", "=", company.id),
                ("type", "=", self.journal_category),
            ],
            limit=1,
        )
        if not journal:
            raise UserError(
                _(
                    "No hay diario de tipo «%(tipo)s» para la compañía %(company)s. "
                    "Configure el tipo de pago «%(name)s» o cree el diario."
                )
                % {
                    "tipo": dict(self._fields["journal_category"].selection).get(
                        self.journal_category, self.journal_category
                    ),
                    "company": company.display_name,
                    "name": self.name,
                }
            )
        return journal

    def _resolve_payment_method_line(self, journal):
        self.ensure_one()
        if (
            self.payment_method_line_id
            and self.payment_method_line_id.journal_id == journal
        ):
            return self.payment_method_line_id
        line = journal.inbound_payment_method_line_ids[:1]
        if not line:
            raise UserError(
                _(
                    "El diario «%(journal)s» no tiene métodos de pago entrantes. "
                    "Revise el tipo de pago «%(name)s»."
                )
                % {"journal": journal.display_name, "name": self.name}
            )
        return line

    @api.model
    def _default_for_invoice(self, move):
        company = move.company_id
        cash = self.search(
            [
                ("company_id", "=", company.id),
                ("active", "=", True),
                ("is_cash", "=", True),
            ],
            order="sequence, id",
            limit=1,
        )
        if cash:
            return cash
        return self.search(
            [("company_id", "=", company.id), ("active", "=", True)],
            order="sequence, id",
            limit=1,
        )
