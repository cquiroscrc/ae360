# -*- coding: utf-8 -*-
import base64
import hashlib
import io
import os
import zipfile

from odoo import _, api, fields, models
from odoo.exceptions import UserError

EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}


class WizardImportarImagenes(models.TransientModel):
    _name = "ae360.wizard.importar.imagenes"
    _register = True
    _description = "Importar imágenes al catálogo"
    _rec_name = "titulo"

    @api.model
    def _default_titulo(self):
        return _("Cargador de imágenes")

    titulo = fields.Char(
        string="Título",
        default=_default_titulo,
        readonly=True,
        copy=False,
    )
    modo = fields.Selection(
        [
            ("zip", "Archivo ZIP"),
            ("ruta", "Sincronizar desde ruta (disco o carpeta CIFS)"),
        ],
        string="Modo de importación",
        default="zip",
        required=True,
    )
    archivo_zip = fields.Binary(string="Archivo ZIP")
    archivo_zip_nombre = fields.Char(string="Nombre del archivo")
    ruta_sinc = fields.Char(
        string="Ruta a sincronizar",
        help=(
            "Ruta local (p. ej. /mnt/subida_cat). Puede ajustarla para esta operación, "
            "o marque «Guardar en ajustes» para fijarla de forma global."
        ),
    )
    guardar_ruta_ajustes = fields.Boolean(
        string="Guardar ruta en Ajustes (configuración de la compañía)",
        default=False,
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ruta = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("ae360_product_image_admin.ruta_origen", "")
        )
        if "ruta_sinc" in fields_list and "ruta_sinc" not in res:
            res["ruta_sinc"] = ruta
        return res

    @api.onchange("modo")
    def _onchange_modo(self):
        if self.modo == "ruta" and not (self.ruta_sinc or "").strip():
            self.ruta_sinc = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_param("ae360_product_image_admin.ruta_origen", "")
            )

    def action_importar(self):
        """Solo importación por ZIP; la ruta va en `action_iniciar_sincronizacion`."""
        self.ensure_one()
        if self.modo != "zip":
            raise UserError(
                _(
                    "Cambie al modo «Sincronizar desde ruta» o use el botón "
                    "«Iniciar sincronización» en ese modo."
                )
            )
        resultado = self._importar_desde_zip()
        catalogo = self.env["ae360.imagen.catalogo"]
        resultado["emparejados"] = (
            catalogo._emparejar_productos_si_corresponde_tras_sincronizacion(
                resultado["creados"] + resultado["actualizados"]
            )
        )
        return self._accion_resultado(resultado)

    def action_iniciar_sincronizacion(self):
        """Lectura desde ruta: usa `ruta_sinc` o la global; puede persistir ruta en ajustes."""
        self.ensure_one()
        if self.modo != "ruta":
            raise UserError(_("Elija el modo «Sincronizar desde ruta»."))
        ruta = (self.ruta_sinc or "").strip()
        if not ruta:
            raise UserError(
                _(
                    "Escriba la ruta local a sincronizar (carpeta montada con las "
                    "subcarpetas 0–9 y las imágenes dentro)."
                )
            )
        if not os.path.isdir(ruta):
            raise UserError(
                _("Ruta inexistente o inaccesible: %s")
                % ruta
            )
        if self.guardar_ruta_ajustes:
            self.env["ir.config_parameter"].sudo().set_param(
                "ae360_product_image_admin.ruta_origen",
                ruta,
            )
        sesion = self.env["ae360.sincronizacion.sesion"].create(
            {"ruta_origen": ruta, "estado": "preparando"}
        )
        return {
            "type": "ir.actions.client",
            "tag": "ae360_sincronizacion_progreso",
            "name": _("Sincronización desde ruta"),
            "target": "current",
            "params": {"sesion_id": sesion.id},
        }

    # ------------------------------------------------------------------

    def _importar_desde_zip(self):
        if not self.archivo_zip:
            raise UserError(_("Seleccione un archivo ZIP."))

        datos = base64.b64decode(self.archivo_zip)
        buf = io.BytesIO(datos)
        if not zipfile.is_zipfile(buf):
            raise UserError(_("El archivo seleccionado no es un ZIP válido."))

        catalogo = self.env["ae360.imagen.catalogo"]
        creados = 0
        actualizados = 0
        omitidos = 0

        with zipfile.ZipFile(buf, "r") as zf:
            for entrada in zf.infolist():
                if entrada.is_dir():
                    continue

                carpeta, nombre_archivo = self._extraer_carpeta_archivo(
                    entrada.filename
                )
                if not carpeta or not nombre_archivo:
                    continue

                _, ext = os.path.splitext(nombre_archivo)
                if ext.lower() not in EXTENSIONES_IMAGEN:
                    continue

                contenido = zf.read(entrada.filename)
                hash_archivo = hashlib.sha256(contenido).hexdigest()
                datos_b64 = base64.b64encode(contenido)
                clave = catalogo._construir_clave_desde_ruta(carpeta, nombre_archivo)
                ruta_relativa = f"{carpeta}/{nombre_archivo}"

                res, _ = catalogo._upsert_imagen(
                    clave, nombre_archivo, ruta_relativa, hash_archivo, datos_b64
                )
                if res == "creado":
                    creados += 1
                elif res == "actualizado":
                    actualizados += 1
                else:
                    omitidos += 1

        return {"creados": creados, "actualizados": actualizados, "omitidos": omitidos}

    @staticmethod
    def _extraer_carpeta_archivo(ruta_zip):
        """Extrae (carpeta_1_char, nombre_archivo) de una ruta dentro del ZIP."""
        partes = ruta_zip.replace("\\", "/").split("/")
        partes = [p for p in partes if p]
        for i, parte in enumerate(partes):
            if len(parte) == 1 and i < len(partes) - 1:
                return parte, partes[i + 1]
        return None, None

    # ------------------------------------------------------------------

    def _accion_resultado(self, resultado):
        """Devuelve una acción que lleva al catálogo con notificación."""
        nombre = _(
            "Resultado — Creados: %(creados)s, "
            "Actualizados: %(actualizados)s, Omitidos: %(omitidos)s"
        ) % resultado
        emparejados = resultado.get("emparejados") or 0
        if emparejados:
            nombre += " — " + _("Productos vinculados: %s") % emparejados
        return {
            "type": "ir.actions.act_window",
            "res_model": "ae360.imagen.catalogo",
            "view_mode": "kanban,list,form",
            "name": nombre,
            "target": "current",
        }
