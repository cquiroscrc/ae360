/** @odoo-module */
import { Component, onMounted, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class EmparejarProductos extends Component {
    static template = "ae360.EmparejarProductos";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({
            fase: "cargando",
            productosActualizados: 0,
            mensajeError: "",
        });
        onMounted(() => {
            this.env.config.setDisplayName(
                this.props.action.name || _t("Emparejar productos")
            );
            this.ejecutar();
        });
    }

    get textoTituloSeccion() {
        return _t("Emparejar productos con el catálogo");
    }
    get textoExplicacion() {
        return _t(
            "Se buscan plantillas por referencia interna (y variantes) y se copia la imagen del catálogo cuando la clave coincide. Puede tardar unos segundos si hay muchos artículos."
        );
    }
    get textoEmparejando() {
        return _t("Emparejando…");
    }
    get textoNoCerrar() {
        return _t("No cierre esta pestaña hasta que termine.");
    }
    get textoTerminado() {
        return _t("Proceso terminado");
    }
    get textoContadorEtiqueta() {
        return _t(
            "Productos actualizados (vinculados al catálogo en esta pasada)"
        );
    }
    get textoAyudaCatalogo() {
        return _t(
            'Puede revisar el catálogo de imágenes: el contador «Productos» muestra cuántas plantillas usan cada imagen.'
        );
    }
    get textoRepetir() {
        return _t("Ejecutar de nuevo");
    }

    repetir() {
        this.ejecutar();
    }

    async ejecutar() {
        this.state.fase = "cargando";
        this.state.mensajeError = "";
        try {
            const res = await this.orm.call(
                "ae360.imagen.catalogo",
                "ejecutar_emparejamiento_masivo",
                []
            );
            this.state.productosActualizados =
                res?.productos_actualizados ?? 0;
            this.state.fase = "listo";
        } catch (error) {
            this.state.fase = "error";
            this.state.mensajeError =
                error?.data?.message || error?.message || String(error);
            this.notification.add(this.state.mensajeError, { type: "danger" });
        }
    }
}

registry
    .category("actions")
    .add("ae360_emparejar_productos", EmparejarProductos);
