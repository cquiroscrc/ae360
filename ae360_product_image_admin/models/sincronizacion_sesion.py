# -*- coding: utf-8 -*-
import base64
import json

from odoo import _, fields, models
from odoo.exceptions import ValidationError


def _normalizar_miniatura_base64_para_json(valor):
    """Pasa image_128 a una cadena base64 limpia.

    Odoo puede devolver str, bytes con texto base64 o bytes con binario crudo.
    Si se vuelve a codificar en base64 cuando ya lo estaba, el navegador muestra
    miniaturas rotas.
    """
    if not valor:
        return None
    if isinstance(valor, memoryview):
        valor = valor.tobytes()
    if isinstance(valor, str):
        return "".join(valor.split())
    if isinstance(valor, (bytes, bytearray)):
        raw = bytes(valor)
        try:
            texto = raw.decode("ascii")
        except UnicodeDecodeError:
            return base64.b64encode(raw).decode("ascii")
        permitidos = set(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=\n\r \t"
        )
        if len(texto) >= 12 and all(c in permitidos for c in texto):
            return "".join(
                c
                for c in texto
                if c
                in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
            )
        return base64.b64encode(raw).decode("ascii")
    return None


class SincronizacionSesion(models.TransientModel):
    _name = "ae360.sincronizacion.sesion"
    _description = "Sesión de sincronización de imágenes por lotes"
    _transient_max_hours = 24

    ruta_origen = fields.Char(string="Ruta de origen", required=True)
    estado = fields.Selection(
        [
            ("preparando", "Preparando"),
            ("listo", "Listo"),
            ("ejecutando", "Ejecutando"),
            ("completado", "Completado"),
            ("cancelado", "Cancelado"),
            ("error", "Error"),
        ],
        string="Estado",
        default="preparando",
        required=True,
    )
    lista_json = fields.Text(string="Lista de archivos (JSON)")
    indice = fields.Integer(string="Índice actual", default=0)
    total = fields.Integer(string="Total de archivos", default=0)
    creados = fields.Integer(string="Creados", default=0)
    actualizados = fields.Integer(string="Actualizados", default=0)
    omitidos = fields.Integer(string="Omitidos", default=0)
    archivo_actual = fields.Char(string="Archivo actual")
    mensaje_error = fields.Text(string="Mensaje de error")
    ultimas_imagenes_json = fields.Text(
        string="Últimas miniaturas (JSON)",
        help="Hasta 10 entradas recientes con miniatura en base64 para la pantalla de progreso.",
    )

    def action_preparar(self):
        """Enumera archivos en la ruta y guarda la lista en la sesión."""
        self.ensure_one()
        catalogo = self.env["ae360.imagen.catalogo"]
        lista = catalogo._enumerar_rutas_imagenes(self.ruta_origen)
        self.write(
            {
                "lista_json": json.dumps(lista, ensure_ascii=False),
                "total": len(lista),
                "indice": 0,
                "estado": "listo",
                "creados": 0,
                "actualizados": 0,
                "omitidos": 0,
                "archivo_actual": False,
                "mensaje_error": False,
                "ultimas_imagenes_json": "[]",
            }
        )
        return {"total": len(lista)}

    def action_cancelar(self):
        """Marca la sesión como cancelada; los lotes siguientes no procesarán."""
        self.write({"estado": "cancelado"})
        return True

    def action_procesar_lote(self, tam_lote=20):
        """Procesa hasta `tam_lote` archivos y devuelve avance para la interfaz."""
        self.ensure_one()
        tam_lote = max(1, min(int(tam_lote or 20), 500))

        if self.estado == "cancelado":
            return self._respuesta_progreso(hecho=True, cancelado=True)
        if self.estado == "completado":
            return self._respuesta_progreso(hecho=True, cancelado=False)
        if self.estado == "error":
            return self._respuesta_progreso(hecho=True, error=True)
        if self.estado == "preparando":
            raise ValidationError(
                _("La sesión aún no está preparada. Ejecute primero «preparar».")
            )

        lista = json.loads(self.lista_json or "[]")
        total = len(lista)

        if self.estado == "listo":
            self.write({"estado": "ejecutando"})

        self.invalidate_recordset()
        if self.estado == "cancelado":
            return self._respuesta_progreso(hecho=True, cancelado=True)

        catalogo = self.env["ae360.imagen.catalogo"]
        creados = self.creados
        actualizados = self.actualizados
        omitidos = self.omitidos
        indice = self.indice
        fin = min(indice + tam_lote, total)
        archivo_etiqueta = False

        buffer_miniaturas = json.loads(self.ultimas_imagenes_json or "[]")

        for pos in range(indice, fin):
            item = lista[pos]
            archivo_etiqueta = f'{item["carpeta"]}/{item["nombre_archivo"]}'
            meta = catalogo._procesar_archivo_meta(
                item["carpeta"],
                item["nombre_archivo"],
                item["ruta_completa"],
            )
            resultado = meta["resultado"]
            if resultado == "creado":
                creados += 1
            elif resultado == "actualizado":
                actualizados += 1
            else:
                omitidos += 1

            registro_id = meta.get("registro_id")
            if registro_id and resultado in ("creado", "actualizado"):
                registro = catalogo.browse(registro_id)
                registro.flush_recordset()
                miniatura_raw = registro.read(["image_128"])[0].get("image_128")
                miniatura = _normalizar_miniatura_base64_para_json(miniatura_raw)
                if miniatura:
                    buffer_miniaturas.insert(
                        0,
                        {
                            "etiqueta": archivo_etiqueta,
                            "clave": registro.clave_canonica or "",
                            "miniatura": miniatura,
                        },
                    )
                    buffer_miniaturas = buffer_miniaturas[:10]

        self.write(
            {
                "indice": fin,
                "creados": creados,
                "actualizados": actualizados,
                "omitidos": omitidos,
                "archivo_actual": archivo_etiqueta or self.archivo_actual,
                "ultimas_imagenes_json": json.dumps(
                    buffer_miniaturas, ensure_ascii=False
                ),
            }
        )
        self.invalidate_recordset()

        if self.estado == "cancelado":
            return self._respuesta_progreso(hecho=True, cancelado=True)

        if fin >= total:
            productos_emparejados = catalogo._emparejar_productos_si_corresponde_tras_sincronizacion(
                creados + actualizados
            )
            self.write({"estado": "completado"})
            return self._respuesta_progreso(
                hecho=True,
                cancelado=False,
                productos_emparejados=productos_emparejados,
            )

        return self._respuesta_progreso(hecho=False, cancelado=False)

    def _respuesta_progreso(
        self,
        hecho=False,
        cancelado=False,
        error=False,
        productos_emparejados=0,
    ):
        total = self.total or 0
        indice = self.indice or 0
        if total == 0:
            porcentaje = 100.0 if hecho else 0.0
        else:
            porcentaje = min(100.0, (indice / total) * 100.0)
        ultimas = json.loads(self.ultimas_imagenes_json or "[]")
        return {
            "hecho": bool(hecho),
            "cancelado": bool(cancelado),
            "error": bool(error),
            "total": total,
            "indice": indice,
            "porcentaje": round(porcentaje, 2),
            "creados": self.creados,
            "actualizados": self.actualizados,
            "omitidos": self.omitidos,
            "archivo_actual": self.archivo_actual or "",
            "estado": self.estado,
            "mensaje_error": self.mensaje_error or "",
            "ultimas_imagenes": ultimas,
            "productos_emparejados": int(productos_emparejados or 0),
        }
