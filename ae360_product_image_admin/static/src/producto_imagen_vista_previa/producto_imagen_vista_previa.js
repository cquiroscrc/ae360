/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";
import { imageUrl } from "@web/core/utils/urls";
import { formatFloat, formatMonetary } from "@web/views/fields/formatters";

const MODELOS_PRODUCTO = new Set(["product.template", "product.product"]);
const RUTA_PLACEHOLDER = "/web/static/img/placeholder.png";

/**
 * URL de imagen grande para la vista previa: prueba varias resoluciones y termina
 * en la misma miniatura que ya muestra el listado (evita zona en blanco en lista).
 */
function construirUrlImagenVistaPrevia(componente) {
    const registro = componente.props.record;
    const campoMiniatura = componente.props.name;
    if (!registro.data[campoMiniatura] || !componente.state.isValid) {
        return RUTA_PLACEHOLDER;
    }
    const modelo = registro.resModel;
    const resId = registro.resId ?? registro.id;
    if (!resId) {
        return componente.getUrl(campoMiniatura);
    }
    const unico = componente.rawCacheKey;
    const ordenCampos = ["image_1920", "image_512", "image_256", campoMiniatura];
    for (const campo of ordenCampos) {
        if (!registro.fields[campo]) {
            continue;
        }
        try {
            const urlGenerada = imageUrl(modelo, resId, campo, { unique: unico });
            if (urlGenerada && urlGenerada !== RUTA_PLACEHOLDER) {
                return urlGenerada;
            }
        } catch {
            // siguiente candidato
        }
    }
    try {
        const urlMiniatura = imageUrl(modelo, resId, campoMiniatura, { unique: unico });
        if (urlMiniatura) {
            return urlMiniatura;
        }
    } catch {
        // usar getUrl del widget
    }
    return componente.getUrl(campoMiniatura);
}

function etiquetaTipoProducto(valor) {
    if (!valor) {
        return "";
    }
    const mapa = {
        consu: "Almacenable",
        service: "Servicio",
        combo: "Combo",
    };
    return mapa[valor] || valor;
}

/**
 * Cantidad formateada con unidad (existencias, transito, etc.).
 */
function textoCantidadStock(registro, nombreCampo) {
    const campos = registro.fields;
    if (!campos || !campos[nombreCampo]) {
        return "";
    }
    const campo = campos[nombreCampo];
    const datos = registro.data;
    if (datos[nombreCampo] === undefined || datos[nombreCampo] === false) {
        return "";
    }
    const cantidadFmt = formatFloat(datos[nombreCampo], { field: campo });
    const uom = datos.uom_id;
    const unidad = Array.isArray(uom) && uom[1] ? uom[1] : "";
    return unidad ? `${cantidadFmt} ${unidad}` : cantidadFmt;
}

function bloqueStockProducto(registro) {
    const campos = registro.fields;
    if (!campos || !campos.qty_available || !campos.incoming_qty) {
        return { mostrar_stock: false, existencias: "", transito: "" };
    }
    const existencias = textoCantidadStock(registro, "qty_available") || "—";
    const transito = textoCantidadStock(registro, "incoming_qty") || "—";
    return { mostrar_stock: true, existencias, transito };
}

function formatearPrecioSeguro(registro, nombreCampo, datos) {
    const campo = registro.fields?.[nombreCampo];
    const valor = datos?.[nombreCampo];
    if (!campo || valor == null || valor === false) {
        return "";
    }
    try {
        if (campo.type === "monetary") {
            return formatMonetary(valor, { data: datos });
        }
        return formatFloat(valor, { field: campo });
    } catch {
        return String(valor);
    }
}

patch(ImageField.prototype, {
    get ae360VistaPreviaProducto() {
        const registro = this.props?.record;
        const modelo = registro?.resModel;
        if (!registro || !modelo) {
            return false;
        }
        if (!MODELOS_PRODUCTO.has(modelo)) {
            return false;
        }
        const nombreCampo = this.props.name;
        if (!nombreCampo.startsWith("image_")) {
            return false;
        }
        if (!registro.data[nombreCampo]) {
            return false;
        }
        const tipoVista = this.env.config?.viewType || "form";
        if (tipoVista === "form" && nombreCampo === "image_1920") {
            return false;
        }
        return true;
    },

    get ae360InfoVistaPrevia() {
        const registro = this.props?.record;
        const datos = registro?.data || {};
        if (!registro) {
            return {
                url: RUTA_PLACEHOLDER,
                nombre: "",
                referencia: "",
                codigo_barras: "",
                precio: "",
                tipo: "",
                descripcion_tecnica: "",
                mostrar_stock: false,
                existencias: "",
                transito: "",
            };
        }
        const modelo = registro.resModel;
        const urlGrande = construirUrlImagenVistaPrevia(this);
        const nombre = datos.display_name || datos.name || "";
        const referencia = datos.default_code || "";
        const codigoBarras = datos.barcode || "";
        const tipo = etiquetaTipoProducto(datos.type);
        let descripcionTecnica = "";
        let precioTexto = "";
        if (modelo === "product.template") {
            if (registro.fields?.desc_alt) {
                descripcionTecnica = datos.desc_alt || "";
            }
            precioTexto = formatearPrecioSeguro(registro, "list_price", datos);
        } else if (modelo === "product.product") {
            const plantilla = datos.product_tmpl_id;
            if (
                registro.fields?.product_tmpl_id &&
                plantilla &&
                typeof plantilla === "object" &&
                plantilla.desc_alt
            ) {
                descripcionTecnica = plantilla.desc_alt;
            }
            precioTexto = formatearPrecioSeguro(registro, "lst_price", datos);
        }
        const { mostrar_stock, existencias, transito } = bloqueStockProducto(registro);
        return {
            url: urlGrande,
            nombre,
            referencia,
            codigo_barras: codigoBarras,
            precio: precioTexto,
            tipo,
            descripcion_tecnica: descripcionTecnica,
            mostrar_stock,
            existencias,
            transito,
        };
    },

    get plantillaTooltipImagen() {
        if (this.ae360VistaPreviaProducto) {
            return "ae360.ProductoImagenVistaPrevia";
        }
        if (this.hasTooltip) {
            return this.tooltipAttributes.template;
        }
        return undefined;
    },

    get infoTooltipImagen() {
        if (this.ae360VistaPreviaProducto) {
            return JSON.stringify(this.ae360InfoVistaPrevia);
        }
        if (this.hasTooltip) {
            return this.tooltipAttributes.info;
        }
        return undefined;
    },

    get demoraTooltipImagen() {
        if (this.ae360VistaPreviaProducto) {
            return 280;
        }
        if (this.hasTooltip) {
            return this.props.zoomDelay;
        }
        return undefined;
    },

    get posicionTooltipImagen() {
        if (this.ae360VistaPreviaProducto) {
            return "right";
        }
        return undefined;
    },
});

ImageField.template = "ae360.ImageField";
