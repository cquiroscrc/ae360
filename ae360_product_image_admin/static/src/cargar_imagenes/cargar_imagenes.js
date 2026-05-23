/** @odoo-module */
import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const EXT = [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"];

function leerComoDataURL(archivo) {
    return new Promise((resuelto, error) => {
        const r = new FileReader();
        r.onerror = () => error(new Error("No se pudo leer el archivo"));
        r.onload = () => resuelto(r.result);
        r.readAsDataURL(archivo);
    });
}

function pesoAMensaje(tam) {
    if (tam < 1024) {
        return "" + Math.round(tam) + " B";
    }
    if (tam < 1024 * 1024) {
        return "" + Math.round(tam / 1024) + " KB";
    }
    return "" + (tam / (1024 * 1024)).toFixed(1) + " MB";
}

export class CargarImagenesArastre extends Component {
    static template = "ae360.CargarImagenesArastre";
    static props = { ...standardActionServiceProps };
    static extensionesAceptar = ".jpg,.jpeg,.png,.gif,.webp,.bmp";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.entrada = useRef("archivo");
        this.contador = 0;
        const cifras = "0123456789";
        this.state = useState({
            carpeta: cifras[0],
            carpetaOpciones: cifras.split(""),
            archivos: [],
            activa: false,
            deSubiendo: false,
        });
        onMounted(() => {
            this.env.config.setDisplayName(
                this.props.action.name || _t("Cargar con arrastre")
            );
        });
    }

    get extensionesAceptar() {
        return CargarImagenesArastre.extensionesAceptar;
    }

    get tituloZona() {
        return this.state.activa
            ? _t("Suelte para añadir al lote")
            : _t("Arrastre imágenes aquí o pulse para buscar en el disco");
    }

    get tituloLista() {
        return _t("Listo para subir (") + this.state.archivos.length + _t(")");
    }

    onSobreArrastrar(ev) {
        ev.preventDefault();
        this.state.activa = true;
    }

    onDejarZona() {
        this.state.activa = false;
    }

    onClickZona(ev) {
        if (ev.target.closest("a")) {
            return;
        }
        this.entrada.el?.click();
    }

    abrirZip() {
        this.action.doAction("ae360_product_image_admin.action_wizard_importar_imagenes");
    }

    onElegirArchivo(ev) {
        const l = ev.target?.files;
        this.anadirFicheros(l);
        ev.target.value = "";
    }

    onSoltar(ev) {
        ev.preventDefault();
        this.state.activa = false;
        this.anadirFicheros(ev.dataTransfer?.files);
    }

    anadirFicheros(lista) {
        if (!lista || !lista.length) {
            return;
        }
        for (const archivo of lista) {
            const baje = (archivo.name || "").toLowerCase();
            const pos = baje.lastIndexOf(".");
            if (pos < 0) {
                continue;
            }
            if (!EXT.includes(baje.substring(pos))) {
                continue;
            }
            this.contador += 1;
            this.state.archivos.push({
                orden: this.contador,
                file: archivo,
                nombre: archivo.name,
                pesoTexto: pesoAMensaje(archivo.size),
            });
        }
    }

    quitarArchivo(orden) {
        this.state.archivos = this.state.archivos.filter((a) => a.orden !== orden);
    }

    async subir() {
        if (!this.state.archivos.length) {
            return;
        }
        this.state.deSubiendo = true;
        const carga = [];
        const carp = this.state.carpeta;
        for (const item of this.state.archivos) {
            let datosUrl;
            try {
                datosUrl = await leerComoDataURL(item.file);
            } catch (e) {
                this.notification.add(e.message, { type: "danger" });
                this.state.deSubiendo = false;
                return;
            }
            if (item.file.size > 40 * 1024 * 1024) {
                this.notification.add(
                    _t("El archivo supera 40 MB: ") + item.nombre,
                    { type: "warning" }
                );
                continue;
            }
            const coma = String(datosUrl).indexOf(",");
            const b64 = coma < 0 ? "" : String(datosUrl).slice(coma + 1);
            carga.push({ nombre: item.nombre, datos: b64, carpeta: carp });
        }
        if (!carga.length) {
            this.state.deSubiendo = false;
            return;
        }
        const respuesta = await this.orm.call("ae360.imagen.catalogo", "cargar_imagenes_desde_cliente", [carga]);
        const cread = respuesta.creados;
        const actu = respuesta.actualizados;
        const omi = respuesta.omitidos;
        this.notification.add(
            `${_t("Creadas:")} ${cread}, ${_t("actualizadas:")} ${actu}, ${_t("omitidas:")} ${omi}. ` +
                _t("Se abre el catálogo con las miniaturas actuales."),
            { type: "success" }
        );
        if (respuesta.errores && respuesta.errores.length) {
            for (const err of respuesta.errores) {
                this.notification.add(
                    (err.archivo || "?") + ": " + (err.error || ""),
                    { type: "warning" }
                );
            }
        }
        this.state.archivos = [];
        this.state.deSubiendo = false;
        this.action.doAction("ae360_product_image_admin.action_imagen_catalogo");
    }
}

registry.category("actions").add("ae360_cargar_imagenes_arastre", CargarImagenesArastre);
