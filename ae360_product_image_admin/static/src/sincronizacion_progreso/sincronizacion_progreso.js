/** @odoo-module */
import { Component, onMounted, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const TAM_LOTE = 20;

export class SincronizacionProgreso extends Component {
    static template = "ae360.SincronizacionProgreso";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({
            fase: "preparando",
            sesionId: null,
            total: 0,
            procesados: 0,
            porcentaje: 0,
            creados: 0,
            actualizados: 0,
            omitidos: 0,
            archivoActual: "",
            ultimasImagenes: [],
            mensajeError: "",
            pausado: false,
            cancelado: false,
        });
        onMounted(() => {
            this.env.config.setDisplayName(
                this.props.action.name || _t("Sincronización desde ruta")
            );
            this.iniciar();
        });
    }

    get tituloPantalla() {
        return _t("Sincronización desde ruta");
    }
    get textoPreparando() {
        return _t("Leyendo carpetas y preparando la lista de archivos…");
    }
    get textoArchivos() {
        return _t("archivos");
    }
    get textoUltimo() {
        return _t("Último procesado");
    }
    get textoPausar() {
        return _t("Pausar");
    }
    get textoContinuar() {
        return _t("Continuar");
    }
    get textoDetener() {
        return _t("Detener");
    }
    get textoFinOk() {
        return _t("Sincronización completada.");
    }
    get textoFinCancel() {
        return _t("Sincronización detenida por el usuario.");
    }
    get textoCreados() {
        return _t("Creados");
    }
    get textoActualizados() {
        return _t("Actualizados");
    }
    get textoOmitidos() {
        return _t("Omitidos");
    }
    get textoIrCatalogo() {
        return _t("Abrir catálogo en nueva pestaña");
    }
    get textoAyudaCatalogo() {
        return _t("No cierra esta pantalla: la sincronización sigue en esta pestaña.");
    }
    get textoUltimasMiniaturas() {
        return _t("Últimas imágenes incorporadas al catálogo (hasta 10)");
    }

    obtenerIdSesion() {
        const accion = this.props.action || {};
        const id =
            accion.params?.sesion_id ??
            accion.context?.sesion_id ??
            accion.sesion_id;
        return id ? Number(id) : null;
    }

    async iniciar() {
        const idSesion = this.obtenerIdSesion();
        if (!idSesion) {
            this.state.fase = "error";
            this.state.mensajeError = _t("No se recibió el identificador de sesión.");
            return;
        }
        this.state.sesionId = idSesion;
        try {
            await this.orm.call("ae360.sincronizacion.sesion", "action_preparar", [
                [idSesion],
            ]);
        } catch (error) {
            this.state.fase = "error";
            this.state.mensajeError =
                error?.data?.message || error?.message || String(error);
            this.notification.add(this.state.mensajeError, { type: "danger" });
            return;
        }
        const preparado = await this.orm.read(
            "ae360.sincronizacion.sesion",
            [idSesion],
            ["total"]
        );
        this.state.total = preparado[0]?.total ?? 0;
        this.state.procesados = 0;
        this.state.porcentaje = this.state.total === 0 ? 100 : 0;
        this.state.fase = "ejecutando";
        this.ejecutarLotes();
    }

    aplicarRespuesta(respuesta) {
        if (!respuesta) {
            return;
        }
        this.state.procesados = respuesta.indice ?? 0;
        this.state.total = respuesta.total ?? 0;
        this.state.porcentaje = respuesta.porcentaje ?? 0;
        this.state.creados = respuesta.creados ?? 0;
        this.state.actualizados = respuesta.actualizados ?? 0;
        this.state.omitidos = respuesta.omitidos ?? 0;
        this.state.archivoActual = respuesta.archivo_actual || "";
        this.state.ultimasImagenes = Array.isArray(respuesta.ultimas_imagenes)
            ? respuesta.ultimas_imagenes
            : [];
    }

    miniaturaSrc(item) {
        const b64 = item?.miniatura;
        if (!b64 || typeof b64 !== "string") {
            return "";
        }
        const limpio = b64.replace(/\s+/g, "");
        if (!limpio.length) {
            return "";
        }
        let mime = "image/png";
        if (limpio.startsWith("/9j/")) {
            mime = "image/jpeg";
        } else if (limpio.startsWith("iVBOR")) {
            mime = "image/png";
        } else if (limpio.startsWith("R0lGOD")) {
            mime = "image/gif";
        } else if (limpio.startsWith("UklGR")) {
            mime = "image/webp";
        }
        return `data:${mime};base64,${limpio}`;
    }

    etiquetaMiniatura(item) {
        return item?.clave || item?.etiqueta || "";
    }

    async onPausar() {
        if (this.state.fase !== "ejecutando") {
            return;
        }
        this.state.pausado = true;
        this.state.fase = "pausado";
    }

    async onContinuar() {
        if (this.state.fase !== "pausado") {
            return;
        }
        this.state.pausado = false;
        this.state.fase = "ejecutando";
        this.ejecutarLotes();
    }

    async onDetener() {
        this.state.cancelado = true;
        this.state.pausado = false;
        if (this.state.sesionId) {
            try {
                await this.orm.call("ae360.sincronizacion.sesion", "action_cancelar", [
                    [this.state.sesionId],
                ]);
            } catch (error) {
                this.notification.add(
                    error?.data?.message || error?.message || String(error),
                    { type: "warning" }
                );
            }
        }
        if (this.state.fase === "pausado") {
            this.state.fase = "cancelado";
            this.notification.add(_t("Sincronización detenida."), { type: "warning" });
        }
    }

    async ejecutarLotes() {
        const idSesion = this.state.sesionId;
        if (!idSesion) {
            return;
        }
        while (!this.state.cancelado && !this.state.pausado) {
            let respuesta;
            try {
                respuesta = await this.orm.call(
                    "ae360.sincronizacion.sesion",
                    "action_procesar_lote",
                    [[idSesion]],
                    { tam_lote: TAM_LOTE }
                );
            } catch (error) {
                this.state.fase = "error";
                this.state.mensajeError =
                    error?.data?.message || error?.message || String(error);
                this.notification.add(this.state.mensajeError, { type: "danger" });
                return;
            }
            this.aplicarRespuesta(respuesta);
            if (respuesta.cancelado) {
                this.state.fase = "cancelado";
                this.notification.add(_t("Sincronización detenida."), {
                    type: "warning",
                });
                return;
            }
            if (respuesta.hecho) {
                if (this.state.cancelado) {
                    this.state.fase = "cancelado";
                    this.notification.add(_t("Sincronización detenida."), {
                        type: "warning",
                    });
                    return;
                }
                this.state.fase = "completado";
                let mensaje =
                    `${_t("Creados")}: ${respuesta.creados}, ` +
                    `${_t("actualizados")}: ${respuesta.actualizados}, ` +
                    `${_t("omitidos")}: ${respuesta.omitidos}.`;
                const vinc = respuesta.productos_emparejados || 0;
                if (vinc > 0) {
                    mensaje += ` ${_t("Productos vinculados")}: ${vinc}.`;
                }
                this.notification.add(mensaje, { type: "success" });
                return;
            }
        }
        if (
            this.state.cancelado &&
            this.state.fase !== "completado" &&
            this.state.fase !== "error"
        ) {
            this.state.fase = "cancelado";
            this.notification.add(_t("Sincronización detenida."), { type: "warning" });
        }
    }

    async onIrCatalogo() {
        let idAccion;
        try {
            idAccion = await this.orm.call(
                "ae360.imagen.catalogo",
                "obtener_id_accion_ventana_catalogo",
                []
            );
        } catch (error) {
            this.notification.add(
                error?.data?.message || error?.message || String(error),
                { type: "danger" }
            );
            return;
        }
        if (!idAccion) {
            this.notification.add(
                _t("No se encontró la acción del catálogo."),
                { type: "danger" }
            );
            return;
        }
        const u = new URL(window.location.href);
        const fragmento = u.hash && u.hash.length > 1 ? u.hash.slice(1) : "";
        const parametrosHash = new URLSearchParams(fragmento);
        parametrosHash.set("action", String(idAccion));
        u.hash = parametrosHash.toString();
        window.open(u.toString(), "_blank", "noopener,noreferrer");
    }
}

registry.category("actions").add("ae360_sincronizacion_progreso", SincronizacionProgreso);
