# -*- coding: utf-8 -*-
import base64
import hashlib
import logging
import os
import re
import unicodedata

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import clean_context

_logger = logging.getLogger(__name__)

EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
# Lotes para ir.cron._commit_progress (Odoo 19: evita timeout del planificador).
TAM_LOTE_CRON_IMAGENES = 40
MASCARAS_REFERENCIA = {
    "0": {"pattern": r"^0.{0,22}$", "label": "Formato 0 (genérico)"},
    "1": {"pattern": r"^1.{0,3} .{0,3} .{0,3} .{0,19}$", "label": "Formato 1"},
    "2": {"pattern": r"^2.{0,5} .{0,5} .{0,7}$", "label": "Formato 2"},
    "3": {"pattern": r"^3.{0,23}$", "label": "Formato 3 (continuo)"},
    "4": {"pattern": r"^4.{0,6} .{0,5} .{0,5}$", "label": "Formato 4"},
    "5": {"pattern": r"^5.{0,3} .{0,3} .{0,5}$", "label": "Formato 5 → familia 1"},
    "6": {"pattern": r"^6.{0,25}$", "label": "Formato 6 (familia+desc)"},
    "9": {"pattern": r"^9.{0,22}$", "label": "Formato 9 (genérico)"},
}


class ImagenCatalogo(models.Model):
    _name = "ae360.imagen.catalogo"
    _description = "Catálogo de imágenes de producto"
    _order = "clave_canonica"
    _rec_name = "clave_canonica"

    clave_canonica = fields.Char(
        string="Clave canónica",
        required=True,
        index=True,
        copy=False,
        help=(
            "Subcarpeta NAS (un carácter) + nombre de archivo normalizado como en "
            "product_search_mask (misma lógica que la referencia interna del artículo: "
            "acentos, mayúsculas y espacios), sin espacio entre carpeta y cuerpo. "
            "El nombre del archivo debe continuar la máscara del código (p. ej. en "
            "carpeta «1», archivo «001_398_227_P.jpg» → «1001 398 227 P»)."
        ),
    )
    nombre_archivo = fields.Char(string="Nombre de archivo")
    ruta_relativa_origen = fields.Char(
        string="Ruta relativa de origen",
        index=True,
    )
    file_hash = fields.Char(
        string="Hash SHA-256",
        size=64,
        index=True,
        readonly=True,
        copy=False,
    )
    image_1920 = fields.Image(
        string="Imagen",
        max_width=1920,
        max_height=1920,
    )
    image_128 = fields.Image(
        string="Miniatura",
        related="image_1920",
        max_width=128,
        max_height=128,
        store=True,
    )
    product_template_ids = fields.One2many(
        "product.template",
        "ae360_imagen_catalogo_id",
        string="Plantillas de producto vinculadas",
    )
    cantidad_productos = fields.Integer(
        string="Productos vinculados",
        compute="_compute_cantidad_productos",
    )

    _sql_constraints = [
        (
            "clave_canonica_unique",
            "UNIQUE(clave_canonica)",
            "Ya existe una imagen con esta clave canónica.",
        ),
    ]

    # ------------------------------------------------------------------
    # Computed
    # ------------------------------------------------------------------

    @api.depends("product_template_ids")
    def _compute_cantidad_productos(self):
        for registro in self:
            registro.cantidad_productos = len(registro.product_template_ids)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _calcular_hash(self, datos_binarios):
        """SHA-256 de datos (acepta base64-str o bytes crudos)."""
        if isinstance(datos_binarios, str):
            datos_binarios = base64.b64decode(datos_binarios)
        return hashlib.sha256(datos_binarios).hexdigest()

    @api.model
    def _normalizar_referencia_mascara(self, texto):
        """Normaliza como la referencia de artículo de Product Search Mask.

        Esta implementación replica localmente la normalización (sin acentos,
        mayúsculas y espacios colapsados) para que este módulo funcione aunque
        Product Search Mask no esté instalado en la base.
        """
        if not texto:
            return ""
        texto = texto.replace("_", " ").strip()
        if texto.startswith("[") and texto.endswith("]"):
            texto = texto[1:-1].strip()
        texto_nfkd = unicodedata.normalize("NFKD", texto)
        texto_ascii = texto_nfkd.encode("ascii", "ignore").decode("ascii")
        return re.sub(r"\s+", " ", texto_ascii).upper().strip()

    @api.model
    def _advertir_si_clave_fuera_mascara_psm(self, clave):
        """Registra advertencia si la clave no encaja en la máscara por prefijo."""
        if not clave:
            return
        primero = clave[0]
        if not primero.isdigit() or primero not in MASCARAS_REFERENCIA:
            return
        patron = MASCARAS_REFERENCIA[primero]["pattern"]
        if not re.match(patron, clave):
            _logger.debug(
                "Clave de catálogo «%s» no encaja en la máscara PSM %s (%s).",
                clave,
                MASCARAS_REFERENCIA[primero].get("label", primero),
                patron,
            )

    @api.model
    def _construir_clave_desde_ruta(self, carpeta, nombre_archivo):
        """Carpeta (1 car.) + cuerpo normalizado como referencia PSM, sin espacio intermedio."""
        base, _ = os.path.splitext(nombre_archivo)
        cuerpo = self._normalizar_referencia_mascara(base)
        clave = f"{carpeta}{cuerpo}"
        self._advertir_si_clave_fuera_mascara_psm(clave)
        return clave

    @api.model
    def obtener_id_accion_ventana_catalogo(self):
        """Id. de la acción ventana del catálogo (p. ej. abrir en otra pestaña del navegador)."""
        return self.env.ref(
            "ae360_product_image_admin.action_imagen_catalogo"
        ).id

    @api.model
    def cargar_imagenes_desde_cliente(self, archivos):
        """Recibe imágenes subidas desde el cliente (arrastre o selector).

        Cada elemento de `archivos` es un diccionario con claves:
        - `nombre`: nombre de archivo
        - `carpeta`: un carácter (subcarpeta, misma regla que en el NAS)
        - `datos`: contenido en base64 (sin prefijo data:)
        """
        creados = 0
        actualizados = 0
        omitidos = 0
        errores = []

        for item in archivos or []:
            nombre = (item or {}).get("nombre") or ""
            carpeta = (item or {}).get("carpeta") or ""
            datos_b64 = (item or {}).get("datos")
            if not nombre or not datos_b64:
                errores.append(
                    {
                        "archivo": nombre or "?",
                        "error": _("Falta nombre o datos de imagen."),
                    }
                )
                continue
            if len(carpeta) != 1 or not carpeta.isalnum():
                errores.append(
                    {
                        "archivo": nombre,
                        "error": _(
                            "La carpeta debe ser un solo carácter (0-9 o letra), "
                            "igual que la subcarpeta del almacén de imágenes."
                        ),
                    }
                )
                continue
            _, ext = os.path.splitext(nombre)
            if ext.lower() not in EXTENSIONES_IMAGEN:
                errores.append(
                    {
                        "archivo": nombre,
                        "error": _(
                            "Formato no admitido. Use: %s"
                        )
                        % ", ".join(sorted(EXTENSIONES_IMAGEN)),
                    }
                )
                continue
            try:
                datos_raw = base64.b64decode(datos_b64)
            except (TypeError, ValueError) as e:
                errores.append(
                    {
                        "archivo": nombre,
                        "error": str(e),
                    }
                )
                continue
            hash_archivo = hashlib.sha256(datos_raw).hexdigest()
            datos_b64_db = base64.b64encode(datos_raw)
            ruta = f"{carpeta}/{nombre}"
            clave = self._construir_clave_desde_ruta(carpeta, nombre)
            try:
                resultado, _ = self._upsert_imagen(
                    clave, nombre, ruta, hash_archivo, datos_b64_db
                )
            except Exception as e:
                errores.append(
                    {
                        "archivo": nombre,
                        "error": str(e),
                    }
                )
                continue
            if resultado == "creado":
                creados += 1
            elif resultado == "actualizado":
                actualizados += 1
            else:
                omitidos += 1
        return {
            "creados": creados,
            "actualizados": actualizados,
            "omitidos": omitidos,
            "errores": errores,
        }

    # ------------------------------------------------------------------
    # CRUD — cálculo automático de hash
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("image_1920") and not vals.get("file_hash"):
                vals["file_hash"] = self._calcular_hash(vals["image_1920"])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("image_1920"):
            vals["file_hash"] = self._calcular_hash(vals["image_1920"])
        return super().write(vals)

    # ------------------------------------------------------------------
    # Sincronización desde ruta montada (CIFS)
    # ------------------------------------------------------------------

    @api.model
    def _enumerar_rutas_imagenes(self, ruta_raiz):
        """Devuelve una lista de dicts con carpeta, nombre_archivo y ruta_completa."""
        if not ruta_raiz or not os.path.isdir(ruta_raiz):
            raise ValidationError(
                _("La ruta de origen no existe o no está configurada: %s") % ruta_raiz
            )
        salida = []
        for entrada_carpeta in sorted(os.listdir(ruta_raiz)):
            ruta_carpeta = os.path.join(ruta_raiz, entrada_carpeta)
            if not os.path.isdir(ruta_carpeta) or len(entrada_carpeta) != 1:
                continue

            for nombre_archivo in sorted(os.listdir(ruta_carpeta)):
                ruta_completa = os.path.join(ruta_carpeta, nombre_archivo)
                if not os.path.isfile(ruta_completa):
                    continue
                _, ext = os.path.splitext(nombre_archivo)
                if ext.lower() not in EXTENSIONES_IMAGEN:
                    continue
                salida.append(
                    {
                        "carpeta": entrada_carpeta,
                        "nombre_archivo": nombre_archivo,
                        "ruta_completa": ruta_completa,
                    }
                )
        return salida

    @api.model
    def _usa_progreso_cron_odoo19(self):
        """True si la acción servidor corre como cron con API de progreso (ir_cron_progress_id)."""
        return bool(
            self.env.context.get("cron_id")
            and self.env.context.get("ir_cron_progress_id")
        )

    @api.model
    def _cron_commit_progreso_sincro(self, procesados_en_lote, total_archivos, indice_fin_lote):
        """Informa al planificador Odoo 19 para no disparar timeout en sincronizaciones largas."""
        restante = max(total_archivos - indice_fin_lote, 0)
        self.env["ir.cron"]._commit_progress(
            processed=procesados_en_lote,
            remaining=restante,
        )

    @api.model
    def _sincronizar_desde_ruta(self, ruta_raiz=None):
        if not ruta_raiz:
            ruta_raiz = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_param("ae360_product_image_admin.ruta_origen", "")
            )
        lista = self._enumerar_rutas_imagenes(ruta_raiz)
        creados = 0
        actualizados = 0
        omitidos = 0

        usar_cron_progreso = self._usa_progreso_cron_odoo19()
        total_archivos = len(lista)

        if usar_cron_progreso and total_archivos == 0:
            self.env["ir.cron"]._commit_progress(processed=0, remaining=0)

        def procesar_item(item):
            nonlocal creados, actualizados, omitidos
            resultado = self._procesar_archivo_meta(
                item["carpeta"],
                item["nombre_archivo"],
                item["ruta_completa"],
            )["resultado"]
            if resultado == "creado":
                creados += 1
            elif resultado == "actualizado":
                actualizados += 1
            else:
                omitidos += 1

        if usar_cron_progreso:
            for i in range(0, total_archivos, TAM_LOTE_CRON_IMAGENES):
                chunk = lista[i : i + TAM_LOTE_CRON_IMAGENES]
                for item in chunk:
                    procesar_item(item)
                fin = i + len(chunk)
                self._cron_commit_progreso_sincro(len(chunk), total_archivos, fin)
        else:
            for item in lista:
                procesar_item(item)

        _logger.info(
            "Sincronización finalizada: %d creados, %d actualizados, %d omitidos.",
            creados,
            actualizados,
            omitidos,
        )
        total_cambios = creados + actualizados
        # Odoo 19: el cron hace commit al terminar la acción; el emparejamiento masivo
        # (copia de image_1920 / ir_attachment) en la misma transacción puede provocar
        # «cursor already closed». Se difiere a post-commit en una transacción nueva.
        if self.env.context.get("cron_id") and total_cambios:
            self._emparejar_diferido_postcommit(total_cambios)
            emparejados = 0
        else:
            emparejados = self._emparejar_productos_si_corresponde_tras_sincronizacion(
                total_cambios
            )
        return {
            "creados": creados,
            "actualizados": actualizados,
            "omitidos": omitidos,
            "emparejados": emparejados,
        }

    @api.model
    def _emparejar_diferido_postcommit(self, total_creados_o_actualizados):
        """Ejecuta el emparejamiento tras el commit del cron (nuevo cursor)."""
        if not total_creados_o_actualizados:
            return
        uid = self.env.uid
        registry = self.env.registry
        contexto = clean_context(dict(self.env.context))

        def callback():
            try:
                with registry.cursor() as cr:
                    env = api.Environment(cr, uid, contexto)
                    env["ae360.imagen.catalogo"]._emparejar_productos_si_corresponde_tras_sincronizacion(
                        total_creados_o_actualizados
                    )
                    cr.commit()
            except Exception:
                _logger.exception(
                    "AE360: emparejamiento diferido tras sincronización programada falló."
                )

        self.env.cr.postcommit.add(callback)

    @api.model
    def _emparejar_productos_si_corresponde_tras_sincronizacion(self, total_creados_o_actualizados):
        """Si hubo imágenes nuevas o actualizadas, vincula productos al catálogo (ajuste global).

        La sincronización solo llena ``ae360.imagen.catalogo``; el contador «Productos
        vinculados» y la foto en la ficha/kanban requieren este emparejamiento.
        """
        if not total_creados_o_actualizados:
            return 0
        activo = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "ae360_product_image_admin.emparejar_tras_sincronizacion",
                "True",
            )
        )
        if str(activo).strip().lower() not in ("1", "true", "yes"):
            return 0
        return self._emparejar_todos_los_productos()

    def _procesar_archivo(self, carpeta, nombre_archivo, ruta_completa):
        """Procesa un archivo individual; devuelve 'creado'|'actualizado'|'omitido'."""
        return self._procesar_archivo_meta(carpeta, nombre_archivo, ruta_completa)[
            "resultado"
        ]

    def _procesar_archivo_meta(self, carpeta, nombre_archivo, ruta_completa):
        """Igual que `_procesar_archivo`, con metadatos para la interfaz de sincronización."""
        ruta_relativa = f"{carpeta}/{nombre_archivo}"
        clave = self._construir_clave_desde_ruta(carpeta, nombre_archivo)

        try:
            with open(ruta_completa, "rb") as f:
                datos_raw = f.read()
        except OSError as e:
            _logger.warning("No se pudo leer %s: %s", ruta_completa, e)
            return {"resultado": "omitido", "registro_id": False}

        hash_archivo = hashlib.sha256(datos_raw).hexdigest()
        datos_b64 = base64.b64encode(datos_raw)

        estado, registro = self._upsert_imagen(
            clave, nombre_archivo, ruta_relativa, hash_archivo, datos_b64
        )
        return {
            "resultado": estado,
            "registro_id": registro.id if registro else False,
        }

    def _upsert_imagen(self, clave, nombre_archivo, ruta_relativa, hash_archivo, datos_b64):
        """Crea o actualiza un registro respetando la política de deduplicación.

        Devuelve una tupla (estado, registro | vacío) donde registro es el
        registro tocado en caso de creado o actualizado.
        """
        existente = self.search(
            [("ruta_relativa_origen", "=", ruta_relativa)], limit=1
        )
        if existente:
            if existente.file_hash == hash_archivo:
                return "omitido", self.browse()
            existente.write(
                {
                    "clave_canonica": clave,
                    "nombre_archivo": nombre_archivo,
                    "image_1920": datos_b64,
                }
            )
            return "actualizado", existente

        if self.search_count([("file_hash", "=", hash_archivo)]):
            _logger.info(
                "Hash idéntico ya existe; omitiendo %s.", ruta_relativa
            )
            return "omitido", self.browse()

        existente_clave = self.search([("clave_canonica", "=", clave)], limit=1)
        if existente_clave:
            existente_clave.write(
                {
                    "nombre_archivo": nombre_archivo,
                    "ruta_relativa_origen": ruta_relativa,
                    "image_1920": datos_b64,
                }
            )
            return "actualizado", existente_clave

        nuevo = self.create(
            {
                "clave_canonica": clave,
                "nombre_archivo": nombre_archivo,
                "ruta_relativa_origen": ruta_relativa,
                "image_1920": datos_b64,
            }
        )
        return "creado", nuevo

    # ------------------------------------------------------------------
    # Emparejamiento híbrido
    # ------------------------------------------------------------------

    @api.model
    def _codigo_referencia_desde_plantilla(self, plantilla):
        """Referencia interna en plantilla o, si falta, en cualquier variante."""
        if not plantilla:
            return ""
        codigo = (plantilla.default_code or "").strip()
        if codigo:
            return codigo
        for variante in plantilla.product_variant_ids:
            c = (variante.default_code or "").strip()
            if c:
                return c
        return ""

    @api.model
    def _buscar_catalogo_por_referencia_producto(self, referencia):
        """Localiza imagen por referencia ya normalizada como en product_search_mask.

        La clave en catálogo es «carpeta (1 carácter) + cuerpo de archivo» sin espacio,
        con ``normalize_search_text`` en el cuerpo. La referencia del producto se
        compara igual (tras quitar sufijos comerciales). Se prueba igualdad exacta y
        ``c + referencia`` por cada posible carpeta NAS.
        """
        if not (referencia or "").strip():
            return self.browse()
        ref = referencia.strip()
        resultado = self.search([("clave_canonica", "=", ref)], limit=1)
        if resultado:
            return resultado
        carpetas = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        claves_prefijadas = [f"{c}{ref}" for c in carpetas]
        return self.search([("clave_canonica", "in", claves_prefijadas)], limit=1)

    @api.model
    def _emparejar_producto(self, producto):
        """Busca imagen: misma normalización PSM que default_code, prefijos carpeta, sufijos."""
        codigo = self._codigo_referencia_desde_plantilla(producto)
        if not codigo:
            return self.browse()

        codigo_normalizado = self._normalizar_referencia_mascara(codigo)

        resultado = self._buscar_catalogo_por_referencia_producto(codigo_normalizado)
        if resultado:
            return resultado

        sufijos_raw = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "ae360_product_image_admin.sufijos_comerciales", "EU,GR,TW,ZL,JP"
            )
        )
        sufijos = {s.strip().upper() for s in sufijos_raw.split(",") if s.strip()}

        tokens = codigo_normalizado.split()
        while tokens and tokens[-1] in sufijos:
            tokens.pop()
            intento = " ".join(tokens)
            if not intento:
                break
            resultado = self._buscar_catalogo_por_referencia_producto(intento)
            if resultado:
                return resultado

        # Sufijo pegado al último token (p. ej. referencia … DGR vs imagen … D + GR)
        if tokens:
            ultimo = tokens[-1]
            for suf in sorted(sufijos, key=len, reverse=True):
                if (
                    len(suf)
                    and len(ultimo) > len(suf)
                    and ultimo.upper().endswith(suf)
                ):
                    nuevo_ultimo = ultimo[: -len(suf)].strip()
                    if not nuevo_ultimo:
                        continue
                    intento = " ".join(tokens[:-1] + [nuevo_ultimo])
                    resultado = self._buscar_catalogo_por_referencia_producto(intento)
                    if resultado:
                        return resultado

        return self.browse()

    # ------------------------------------------------------------------
    # Emparejamiento masivo
    # ------------------------------------------------------------------

    @api.model
    def _emparejar_todos_los_productos(self):
        """Recorre plantillas con referencia en plantilla o en variantes y asigna imagen."""
        productos = self.env["product.template"].search(
            [
                "|",
                ("default_code", "!=", False),
                ("product_variant_ids.default_code", "!=", False),
            ]
        )
        emparejados = 0
        for producto in productos:
            imagen = self._emparejar_producto(producto)
            if not imagen:
                continue
            if (
                producto.ae360_imagen_catalogo_id == imagen
                and producto.image_1920
            ):
                continue
            producto.with_context(ae360_skip_catalogo_emparejar=True).write(
                {
                    "ae360_imagen_catalogo_id": imagen.id,
                    "image_1920": imagen.image_1920,
                }
            )
            emparejados += 1
        _logger.info("Emparejamiento masivo: %d productos actualizados.", emparejados)
        return emparejados

    @api.model
    def ejecutar_emparejamiento_masivo(self):
        """Empareja por referencia y devuelve el conteo (JSON-RPC / pantalla cliente)."""
        total = self._emparejar_todos_los_productos()
        return {"productos_actualizados": total}

    @api.model
    def accion_emparejar_productos_y_notificar(self):
        """Ajustes de configuración: mismo emparejamiento y solo notificación flotante."""
        total = self.ejecutar_emparejamiento_masivo()["productos_actualizados"]
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Emparejamiento completado"),
                "message": _("%s productos actualizados.") % total,
                "type": "success",
                "sticky": False,
            },
        }
