# -*- coding: utf-8 -*-
"""Datos de contacto y ubicación para FE Costa Rica."""

from odoo import _, api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.model
    def _selection_l10n_cr_cedula_tipo(self):
        return self.env["l10n_cr.codigo_catalogo_fe"].tuplas_selection_por_clave_familia(
            "tipo_identificacion_cr"
        )

    l10n_cr_cedula_tipo = fields.Selection(
        selection="_selection_l10n_cr_cedula_tipo",
        string="Tipo de identificación CR",
        default="02",
        help="Catálogo en Odoo: «Códigos catálogo FE» → familia tipo_identificacion_cr.",
    )
    l10n_cr_actividad_id = fields.Many2one(
        "l10n_cr.ciiu.correspondencia",
        string="Actividad económica (catálogo)",
        domain="[('active', '=', True)]",
    )
    l10n_cr_actividad = fields.Char(
        string="Código CIIU 4 (FE)",
        compute="_compute_l10n_cr_actividad_codigo",
        inverse="_inverse_l10n_cr_actividad_codigo",
        store=True,
        help="Requerido en v4.4 cuando el receptor es empresa.",
    )
    l10n_cr_ciiu_codigo_atv = fields.Char(
        related="l10n_cr_actividad_id.codigo_atv",
        string="Código ATV (CIIU3)",
        readonly=True,
    )
    l10n_cr_ciiu_nombre_atv = fields.Char(
        related="l10n_cr_actividad_id.nombre_atv",
        string="Nombre ATV",
        readonly=True,
    )
    l10n_cr_ciiu_codigo_subclase = fields.Char(
        related="l10n_cr_actividad_id.codigo_subclase_tribu",
        string="Subclase TRIBU-CR",
        readonly=True,
    )
    l10n_cr_ciiu_nombre_subclase = fields.Char(
        related="l10n_cr_actividad_id.nombre_subclase_tribu",
        string="Nombre subclase TRIBU-CR",
        readonly=True,
    )
    l10n_cr_ciiu_especialidad = fields.Char(
        related="l10n_cr_actividad_id.especialidad_tribu",
        string="Especialidad TRIBU-CR",
        readonly=True,
    )

    @api.depends("l10n_cr_actividad_id", "l10n_cr_actividad_id.codigo_ciiu4")
    def _compute_l10n_cr_actividad_codigo(self):
        for contacto in self:
            contacto.l10n_cr_actividad = (
                contacto.l10n_cr_actividad_id.codigo_ciiu4 or ""
            )

    def _inverse_l10n_cr_actividad_codigo(self):
        Catalogo = self.env["l10n_cr.ciiu.correspondencia"]
        for contacto in self:
            codigo = (contacto.l10n_cr_actividad or "").strip()
            if not codigo:
                contacto.l10n_cr_actividad_id = False
                continue
            contacto.l10n_cr_actividad_id = Catalogo.search(
                [("codigo_ciiu4", "=", codigo)], limit=1
            )

    l10n_cr_acepta_doc_electronico = fields.Boolean(
        string="Acepta documento electrónico",
        default=True,
    )
    l10n_cr_emite_doc_electronico = fields.Boolean(
        string="Emite documento electrónico",
        default=False,
    )
    l10n_cr_provincia = fields.Char(string="Código provincia")
    l10n_cr_canton = fields.Char(string="Código cantón")
    l10n_cr_distrito = fields.Char(string="Código distrito")
    l10n_cr_barrio = fields.Char(string="Código barrio")

    l10n_cr_ubicacion_provincia_id = fields.Many2one(
        "l10n_cr.ubicacion.provincia",
        string="Provincia (catálogo)",
    )
    l10n_cr_ubicacion_canton_id = fields.Many2one(
        "l10n_cr.ubicacion.canton",
        string="Cantón (catálogo)",
    )
    l10n_cr_ubicacion_distrito_id = fields.Many2one(
        "l10n_cr.ubicacion.distrito",
        string="Distrito (catálogo)",
    )
    l10n_cr_barrio_id = fields.Many2one(
        "l10n_cr.ubicacion.barrio",
        string="Barrio (catálogo)",
    )

    def action_fe_rellenar_m2o_ubicacion_y_pais_cr(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Ubicación"),
                "message": _(
                    "El rellenado automático desde códigos no está implementado en esta rama del módulo."
                ),
                "type": "info",
            },
        }
