/** @odoo-module **/

/**
 * Dashboard de Facturación Electrónica CR (versión original con KPIs y tabla).
 * Restaurado desde el histórico `cr_electronic_invoice`; vive en `ae360_fe`.
 * Client action: tag `fe_cr.Dashboard` (ir.actions.client).
 */

import { Component, useState, onMounted, onWillUnmount, onWillStart } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { Many2One } from "@web/views/fields/many2one/many2one";
import { formatearXmlLegible } from "@ae360_fe/fe_xml_format/fe_xml_format";

const POLL_INTERVAL_MS = 60_000;
const XMLID_MENU_APP_FE = "ae360_fe.menu_ae360_fe_app_raiz";
const NOMBRE_MENU_APP_FE = "AE360 FE";

function fechaLocalIso() {
    const d = new Date();
    const t = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
    return t.toISOString().slice(0, 10);
}

/** Usuario con idioma español (es, es_CR, es_419, …). */
function _idiomaEsUsuario() {
    const lang = (user.lang || session.user_context?.lang || "").toLowerCase();
    return lang.startsWith("es");
}

/**
 * Texto de UI: usa español explícito si el usuario está en es_*; si no, _t() (PO / inglés).
 * Evita mezcla de idiomas cuando las traducciones JS del módulo aún no están en assets.
 */
function _tFe(en, es) {
    return _idiomaEsUsuario() ? es : _t(en);
}

const ESTADO_LABELS = {
    na: "Sin enviar",
    pendiente: "Pendiente envío",
    en_cola: "En cola",
    enviado: "Enviado",
    procesando: "Procesando",
    aceptado: "Aceptado",
    aceptado_par: "Aceptado parcial",
    rechazado: "Rechazado",
    contingencia: "Contingencia",
    error: "Error",
};

/** Opciones de pill «Estado» por tabla del dashboard (valor vacío = Todos). */
const FILTROS_ESTADO_POR_TABLA = {
    colas: ["", "pendiente", "en_cola", "enviado", "procesando", "contingencia", "error"],
    enviados: ["", "enviado", "procesando", "aceptado", "aceptado_par", "rechazado", "contingencia", "error"],
    recibidos: ["", "pendiente", "enviado", "aceptado", "aceptado_par", "rechazado", "error", "na"],
    errores: ["", "rechazado", "error"],
    errores_resumen: ["", "rechazado", "error"],
    hacienda: ["", "OK", "ERROR"],
};

function estadoInicialFiltrosTablas() {
    const vacio = { busqueda: "", estado: "" };
    return {
        colas: { ...vacio },
        enviados: { ...vacio },
        recibidos: { ...vacio },
        errores: { ...vacio },
        errores_resumen: { ...vacio },
        hacienda: { ...vacio },
    };
}

const PASOS_EMISION_PLANTILLA = [
    { id: "validar", label: "Validar documento y compañía" },
    { id: "xml", label: "Construir XML del comprobante" },
    { id: "xsd", label: "Validar XML (XSD / reglas Hacienda)" },
    { id: "firmar", label: "Firmar XML (.p12)" },
    { id: "hacienda", label: "Enviar a Hacienda" },
    { id: "pdf", label: "Generar PDF de representación" },
];

function estadoInicialModalEmision() {
    return {
        abierto: false,
        moveId: null,
        moveName: "",
        cargando: false,
        terminado: false,
        exito: false,
        pestana: "seguimiento",
        pasos: PASOS_EMISION_PLANTILLA.map((p) => ({ ...p, state: "pending", message: "" })),
        mensajeError: "",
        pdfDataUrl: "",
        tienePdf: false,
        xmlEnvio: "",
        xmlEnvioFormateado: "",
        xmlRespuesta: "",
        xmlRespuestaFormateado: "",
        respuestaResumen: [],
        tieneRespuestaHacienda: false,
    };
}

function estadoInicialModalDocumentos() {
    return {
        abierto: false,
        moveId: null,
        moveName: "",
        cargando: false,
        pestana: "pdf",
        pdfDataUrl: "",
        tienePdf: false,
        xmlEnvio: "",
        tieneXmlEnvio: false,
        xmlRespuesta: "",
        xmlRespuestaFormateado: "",
        tieneXmlRespuesta: false,
        respuestaResumen: [],
        tieneRespuestaResumen: false,
        tieneRespuestaHacienda: false,
        mensajeVacio: "",
    };
}

const ESTADO_CLASS = {
    aceptado: "badge text-bg-success",
    aceptado_par: "badge text-bg-success",
    enviado: "badge text-bg-info",
    procesando: "badge text-bg-info",
    en_cola: "badge text-bg-secondary",
    pendiente: "badge text-bg-secondary",
    rechazado: "badge text-bg-danger",
    error: "badge text-bg-danger",
    contingencia: "badge text-bg-warning",
    na: "badge text-bg-light",
};

export class FEDashboard extends Component {
    static template = "ae360_fe.FEDashboard";
    static props = { ...standardActionServiceProps };
    static components = { Many2One };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.menu = useService("menu");
        this.notification = useService("notification");
        this.fePanelM2oStrings = {
            ciiu: _tFe(
                "Economic activity (CIIU 4 FE / TRIBU-CR)",
                "Actividad económica (CIIU 4 FE / TRIBU-CR)",
            ),
            provincia: _tFe("Province", "Provincia"),
            canton: _tFe("Canton", "Cantón"),
            distrito: _tFe("District", "Distrito"),
            barrio: _tFe("Neighborhood", "Barrio"),
            feCode: _tFe("FE code:", "Código FE:"),
            search: _tFe("Search…", "Buscar…"),
        };
        this.feCertPinUi = {
            hintSaved: _tFe(
                "A PIN is already stored for this company. It is never shown again for security. " +
                    "Leave this field empty and click «Validate certificate» to use the stored PIN, " +
                    "or type a new PIN and save to replace it.",
                "Ya hay un PIN guardado para esta compañía. Por seguridad no se vuelve a mostrar. " +
                    "Deje el campo vacío y pulse «Validar certificado» para usar el PIN guardado, " +
                    "o escriba un PIN nuevo y guarde con «Guardar emisor» para reemplazarlo.",
            ),
            hintNoPin: _tFe(
                "Enter the certificate PIN and click «Save issuer» so it is stored on the server. " +
                    "Until then, you can type the PIN here and validate without saving.",
                "Escriba el PIN del certificado y pulse «Guardar emisor» para guardarlo en el servidor. " +
                    "Hasta entonces puede escribir el PIN aquí y validar sin guardar.",
            ),
        };

        this.state = useState({
            recepcionInstalado: false,
            esAdministrador: false,
            /** Puede abrir configuración FE, consecutivos, CABYS/ubicaciones desde el panel (no solo admin sistema). */
            puedeConfiguracionFe: false,
            /** Misma regla que en Python: admin sistema o responsable de contabilidad (sincronizar CABYS / ubicaciones CR). */
            puedeSincronizarFuentesExternas: false,
            sincronizacionCabysEnCurso: false,
            sincronizacionCiiuEnCurso: false,
            sincronizacionUbicacionesEnCurso: false,
            sincronizacionXsdHaciendaEnCurso: false,
            sincronizacionFormaFarmaEnCurso: false,
            /** Solo mostrar la barra interna cuando Pine/Odoo no pintan la subnav de la app. */
            mostrarMenuInterno: true,
            /** Texto de versión instalada (ir.module.module) o vacío hasta cargar */
            versionModulo: "",
            fechaSeleccion: fechaLocalIso(),
            loading: true,
            kpis: {
                enviadas_hoy: 0,
                aceptadas_hoy: 0,
                contingencia: 0,
                rechazadas: 0,
                error: 0,
                pendientes: 0,
                tasa_aceptacion: 0,
            },
            ultimosEnviados: [],
            ultimosEnviadosNota: "",
            filtrosTablas: estadoInicialFiltrosTablas(),
            ultimosRecibidos: [],
            alertas: [],
            estadoHacienda: {
                entornos: [],
                fuente: "",
                url_documentacion: "",
                texto_aviso: "",
                credenciales_atv_configuradas: false,
            },
            erroresFrecuentes: [],
            erroresResumen: [],
            estadoColas: {
                pendiente: 0,
                en_cola: 0,
                enviado: 0,
                procesando: 0,
                contingencia: 0,
                error: 0,
                items: [],
                cronEmision: {
                    activo: false,
                    intervaloTexto: "",
                    proximaEjecucion: "",
                },
            },
            colaProcesando: false,
            modalEmision: estadoInicialModalEmision(),
            modalDocumentos: estadoInicialModalDocumentos(),
            /** Formulario de configuración FE (sincronizado con compañía + ICP si admin). */
            panelConfigCargado: false,
            panelConfigGuardando: false,
            panelConfig: {
                l10n_cr_fe_habilitado: false,
                l10n_cr_fe_ambiente: "staging",
                l10n_cr_fe_usuario_atv: "",
                l10n_cr_fe_contrasena_atv: "",
                l10n_cr_fe_waf_cookie: "",
                hay_cookie_waf_guardada: false,
                muestra_contrasena_atv_en_panel: false,
                hay_contrasena_atv_guardada: false,
                muestra_catalogos_admin: false,
                ae360_fe_cabys_source_url: "",
                ae360_fe_ubicacion_cr_codificacion_url: "",
                ae360_fe_ubicacion_cr_sync_timeout: 120,
                ae360_fe_ubicacion_cr_sync_enabled: true,
                ae360_fe_ciiu_correspondencia_url: "",
                country_id: false,
                l10n_cr_fe_cedula_tipo: "02",
                vat: "",
                l10n_cr_fe_actividad_id: false,
                l10n_cr_fe_actividad_id_display_name: false,
                l10n_cr_fe_actividad: "",
                l10n_cr_fe_sucursal: 1,
                l10n_cr_fe_terminal: 1,
                l10n_cr_ubicacion_provincia_id: false,
                l10n_cr_ubicacion_provincia_id_display_name: false,
                l10n_cr_ubicacion_canton_id: false,
                l10n_cr_ubicacion_canton_id_display_name: false,
                l10n_cr_ubicacion_distrito_id: false,
                l10n_cr_ubicacion_distrito_id_display_name: false,
                l10n_cr_barrio_id: false,
                l10n_cr_barrio_id_display_name: false,
                l10n_cr_provincia: "1",
                l10n_cr_canton: "01",
                l10n_cr_distrito: "01",
                l10n_cr_barrio: "",
                l10n_cr_fe_timeout: 10,
                l10n_cr_fe_max_reintentos: 3,
                l10n_cr_fe_validar_xml_xsd: true,
                lista_paises: [],
                lista_tipo_identificacion_cr: [],
                l10n_cr_fe_certificado_registrado: false,
                l10n_cr_fe_certificado_tamano_bytes: 0,
                l10n_cr_fe_certificado_fname: "",
                l10n_cr_fe_cert_vencimiento: "",
                l10n_cr_fe_cert_subject: "",
                l10n_cr_fe_cert_metadatos_servidor_ok: false,
                l10n_cr_fe_certificado_base64: "",
                l10n_cr_fe_certificado_limpiar: false,
                l10n_cr_fe_pin_certificado: "",
                hay_pin_certificado_guardada: false,
            },
            procesandoInspeccionCertificado: false,
            ultimaInspeccionCertificadoDatos: null,
            /** Recepción (módulo ae360_fe_reception): respuesta automática por compañía. */
            panelRecepcionCargado: false,
            panelRecepcionGuardando: false,
            panelRecepcion: {
                l10n_cr_fe_habilitado: false,
                l10n_ae360_fe_reception_auto_enabled: false,
                l10n_ae360_fe_reception_auto_default_policy: "manual",
                l10n_ae360_fe_reception_auto_only_mapped_partner: true,
                l10n_ae360_fe_reception_auto_max_amount_crc: 0,
                l10n_ae360_fe_reception_auto_reason_accept: "",
                l10n_ae360_fe_reception_auto_reason_partial: "",
                l10n_ae360_fe_reception_auto_reason_reject: "",
            },
            /** Pestaña principal activa: "panel" | "errores" | "colas" | "consecutivos" | "config_fe" | "credenciales_fe" | "emisor_fe" | "recepcion_auto" | "comprobantes" | "catalogos" */
            pestanaPrincipal: "panel",
            /** Subpestaña dentro de "Comprobantes": "enviados" | "recibidos". */
            pestanaComprobantesActiva: "enviados",
            /** Subpestaña dentro de "Reception": "grid" | "automatica". */
            pestanaReceptionActiva: "grid",
            /** Catálogos FE incompletos y sin revisión inicial (alineado con session_info). */
            interfazFeCatalogosBloqueada: false,
            mensajeBloqueoCatalogosFe: "",
            /** HTML WAF devuelto por la última «Probar conexión» (pasos con cuerpo HTML). */
            pruebaHaciendaWafHtml: [],
            pruebaHaciendaWafIndice: 0,
            modalHtmlWafVisible: false,
            pruebaHaciendaVistaHtmlModo: "preview",
            pruebaHaciendaResultado: null,
            modalPruebaConexionVisible: false,
        });

        this._pollTimer = null;

        onWillStart(async () => {
            const ctx = this.props.action?.context || {};
            if (ctx.ae360_fe_version) {
                this.state.versionModulo = String(ctx.ae360_fe_version);
            }

            const cantidad = await this.orm.searchCount("ir.module.module", [
                ["name", "=", "ae360_fe_reception"],
                ["state", "=", "installed"],
            ]);
            this.state.recepcionInstalado = cantidad > 0;
            this.state.esAdministrador = await user.hasGroup("base.group_system");
            const esResponsableConta = await user.hasGroup("account.group_account_manager");
            const esFacturacion = await user.hasGroup("account.group_account_invoice");
            this.state.puedeConfiguracionFe =
                this.state.esAdministrador || esResponsableConta || esFacturacion;
            this.state.puedeSincronizarFuentesExternas =
                this.state.esAdministrador || esResponsableConta;
            try {
                const modulos = await this.orm.searchRead(
                    "ir.module.module",
                    [["name", "=", "ae360_fe"]],
                    ["latest_version", "installed_version"],
                    { limit: 1 },
                );
                if (modulos.length) {
                    const mod = modulos[0];
                    const instalada =
                        mod.installed_version ||
                        mod.latest_version ||
                        "";
                    if (instalada) {
                        this.state.versionModulo = instalada;
                    }
                }
            } catch (e) {
                console.debug("AE360 FE: no se pudo leer la versión de ae360_fe", e);
            }
            await this._cargarPanelConfig();
            await this._cargarPanelRecepcion();
            try {
                const estadoCatalogos = await this.orm.call(
                    "ae360.fe.catalogos.estado",
                    "obtener_estado_para_cliente",
                    [],
                );
                this.state.interfazFeCatalogosBloqueada = Boolean(estadoCatalogos.bloqueado);
                this.state.mensajeBloqueoCatalogosFe = estadoCatalogos.mensaje || "";
                session.ae360_fe_catalogos_bloqueado = this.state.interfazFeCatalogosBloqueada;
            } catch (e) {
                console.debug("AE360 FE: estado catálogos FE", e);
            }
        });

        onMounted(() => {
            this.env.config.setDisplayName(this.props.action.name || _t("AE360 FE"));
            this._forzarAppActualSiFalta();
            this._actualizarVisibilidadMenuInterno();
            this._cargarDatos({ silent: false });
            this._pollTimer = setInterval(() => this._cargarDatos({ silent: true }), POLL_INTERVAL_MS);
            this._keydownEscapeHandler = (ev) => this._onEscapeModales(ev);
            window.addEventListener("keydown", this._keydownEscapeHandler);
        });

        onWillUnmount(() => {
            if (this._pollTimer) {
                clearInterval(this._pollTimer);
            }
            if (this._keydownEscapeHandler) {
                window.removeEventListener("keydown", this._keydownEscapeHandler);
            }
        });
    }

    _actualizarVisibilidadMenuInterno() {
        // Pine renderiza el subnav solo si hay secciones del app (currentAppSections.length).
        // Si existe y tiene contenido, evitamos duplicar navegación dentro del dashboard.
        const evaluar = () => {
            const subnav = document.querySelector(".my_theme_subnav .o_menu_sections");
            const tieneSubnav = Boolean(subnav && subnav.children && subnav.children.length > 0);
            this.state.mostrarMenuInterno = !tieneSubnav;
        };
        // En algunos flujos el navbar termina de renderizar después de montar la acción.
        evaluar();
        setTimeout(evaluar, 0);
        setTimeout(evaluar, 250);
    }

    _forzarAppActualSiFalta() {
        // Caso típico: entrar por /odoo/action-XXXX no fija currentAppId, por lo que Pine no pinta my_theme_subnav.
        // No dependemos del xmlid: en bases migradas/copias el menú puede existir sin ir.model.data.
        try {
            const actual = this.menu.getCurrentApp();
            if (actual?.xmlid === XMLID_MENU_APP_FE || actual?.name === NOMBRE_MENU_APP_FE) {
                return;
            }
            const apps = this.menu.getApps() || [];
            const appFe =
                apps.find((app) => app.xmlid === XMLID_MENU_APP_FE) ||
                apps.find((app) => app.name === NOMBRE_MENU_APP_FE) ||
                apps.find((app) => (app.webIconData || app.webIcon || "").toString().includes("ae360_fe"));
            if (appFe) {
                this.menu.setCurrentMenu(appFe);
                // Re-evaluar subnav cuando el navbar haya reaccionado.
                setTimeout(() => this._actualizarVisibilidadMenuInterno(), 0);
                setTimeout(() => this._actualizarVisibilidadMenuInterno(), 250);
            }
        } catch (e) {
            console.debug("AE360 FE: no se pudo fijar el menú actual", e);
        }
    }

    /** Usado por la plantilla OWL (método explícito; más fiable que getter en QWeb). */
    obtenerDatosListos() {
        return this.state.loading === false;
    }

    interfazFeCatalogosRestringida() {
        return this.state.interfazFeCatalogosBloqueada === true;
    }

    abrirAsistenteInicializacionCatalogos() {
        this.action.doAction("ae360_fe.action_ae360_fe_inicializacion_catalogos_wizard");
    }


    async _cargarPanelRecepcion() {
        if (!this.state.recepcionInstalado || !this.state.puedeConfiguracionFe) {
            this.state.panelRecepcionCargado = true;
            return;
        }
        try {
            const datos = await this.orm.call("ae360.fe.reception.panel", "obtener_valores_panel_recepcion", []);
            Object.assign(this.state.panelRecepcion, datos);
        } catch (e) {
            console.error("AE360 FE: error cargando panel de recepción", e);
            this.notification.add(
                _t("No se pudo cargar la configuración de recepción (actualice el módulo ae360_fe_reception)."),
                { type: "warning" },
            );
        } finally {
            this.state.panelRecepcionCargado = true;
        }
    }

    _valoresRecepcionParaGuardar() {
        const rec = this.state.panelRecepcion;
        return {
            l10n_ae360_fe_reception_auto_enabled: Boolean(rec.l10n_ae360_fe_reception_auto_enabled),
            l10n_ae360_fe_reception_auto_default_policy: rec.l10n_ae360_fe_reception_auto_default_policy || "manual",
            l10n_ae360_fe_reception_auto_only_mapped_partner: Boolean(rec.l10n_ae360_fe_reception_auto_only_mapped_partner),
            l10n_ae360_fe_reception_auto_max_amount_crc: Number(rec.l10n_ae360_fe_reception_auto_max_amount_crc) || 0,
            l10n_ae360_fe_reception_auto_reason_accept: rec.l10n_ae360_fe_reception_auto_reason_accept ?? "",
            l10n_ae360_fe_reception_auto_reason_partial: rec.l10n_ae360_fe_reception_auto_reason_partial ?? "",
            l10n_ae360_fe_reception_auto_reason_reject: rec.l10n_ae360_fe_reception_auto_reason_reject ?? "",
        };
    }

    async guardarPanelRecepcion() {
        if (!this.state.recepcionInstalado || !this.state.puedeConfiguracionFe) {
            return;
        }
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        this.state.panelRecepcionGuardando = true;
        try {
            await this.orm.call("ae360.fe.reception.panel", "guardar_valores_panel_recepcion", [
                this._valoresRecepcionParaGuardar(),
            ]);
            this.notification.add(_t("Recepción: ajustes guardados."), { type: "success" });
            await this._cargarPanelRecepcion();
        } catch (e) {
            console.error("AE360 FE: error guardando panel de recepción", e);
            this.notification.add(_t("No se pudo guardar la configuración de recepción."), { type: "danger" });
        } finally {
            this.state.panelRecepcionGuardando = false;
        }
    }

    irASeccionRecepcionAuto() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.state.pestanaPrincipal = "recepcion_auto";
    }

    activarPestana(nombre) {
        if (this.interfazFeCatalogosRestringida() && nombre !== "panel") {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE (asistente en el menú AE360 FE)."),
                { type: "warning" },
            );
            return;
        }
        this.state.pestanaPrincipal = nombre;
    }

    esPestanaActiva(nombre) {
        return this.state.pestanaPrincipal === nombre;
    }

    activarPestanaComprobantes(nombre) {
        this.state.pestanaComprobantesActiva = nombre;
    }

    esPestanaComprobantesActiva(nombre) {
        return this.state.pestanaComprobantesActiva === nombre;
    }

    activarPestanaReception(nombre) {
        this.state.pestanaReceptionActiva = nombre;
    }

    esPestanaReceptionActiva(nombre) {
        return this.state.pestanaReceptionActiva === nombre;
    }

    alCambiarRecepcionAutoHabilitado(ev) {
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_enabled = ev.target.checked;
    }

    alCambiarRecepcionPolitica(ev) {
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_default_policy = ev.target.value;
    }

    alCambiarRecepcionSoloMapeados(ev) {
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_only_mapped_partner = ev.target.checked;
    }

    alCambiarRecepcionMontoMax(ev) {
        const parsed = parseFloat(ev.target.value);
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_max_amount_crc = Number.isFinite(parsed)
            ? parsed
            : 0;
    }

    alCambiarRecepcionMotivoAceptacion(ev) {
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_reason_accept = ev.target.value;
    }

    alCambiarRecepcionMotivoParcial(ev) {
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_reason_partial = ev.target.value;
    }

    alCambiarRecepcionMotivoRechazo(ev) {
        this.state.panelRecepcion.l10n_ae360_fe_reception_auto_reason_reject = ev.target.value;
    }

    async _cargarPanelConfig() {
        if (!this.state.puedeConfiguracionFe) {
            this.state.panelConfigCargado = true;
            return;
        }
        try {
            const datos = await this.orm.call("ae360.fe.config.panel", "obtener_valores_panel", []);
            Object.assign(this.state.panelConfig, datos);
            // El servidor nunca devuelve el PIN; vaciar para no dejar un valor obsoleto en memoria.
            this.state.panelConfig.l10n_cr_fe_pin_certificado = "";
        } catch (e) {
            console.error("AE360 FE: error cargando configuración del panel", e);
            this.notification.add(
                _t("No se pudo cargar la configuración FE del panel."),
                { type: "danger" },
            );
        } finally {
            this.state.panelConfigCargado = true;
        }
    }

    _payloadEmisorParaGuardar() {
        const p = this.state.panelConfig;
        const salida = {
            country_id: p.country_id || false,
            l10n_cr_fe_cedula_tipo: p.l10n_cr_fe_cedula_tipo || "02",
            vat: (p.vat || "").trim(),
            l10n_cr_fe_actividad_id: p.l10n_cr_fe_actividad_id || false,
            l10n_cr_fe_actividad: (p.l10n_cr_fe_actividad || "").trim(),
            l10n_cr_fe_sucursal: parseInt(p.l10n_cr_fe_sucursal, 10) || 1,
            l10n_cr_fe_terminal: parseInt(p.l10n_cr_fe_terminal, 10) || 1,
            l10n_cr_ubicacion_provincia_id: p.l10n_cr_ubicacion_provincia_id || false,
            l10n_cr_ubicacion_canton_id: p.l10n_cr_ubicacion_canton_id || false,
            l10n_cr_ubicacion_distrito_id: p.l10n_cr_ubicacion_distrito_id || false,
            l10n_cr_barrio_id: p.l10n_cr_barrio_id || false,
            l10n_cr_provincia: (p.l10n_cr_provincia || "").trim() || "1",
            l10n_cr_canton: (p.l10n_cr_canton || "").trim() || "01",
            l10n_cr_distrito: (p.l10n_cr_distrito || "").trim() || "01",
            l10n_cr_barrio: (p.l10n_cr_barrio || "").trim(),
            l10n_cr_fe_timeout: parseInt(p.l10n_cr_fe_timeout, 10) || 10,
            l10n_cr_fe_max_reintentos: parseInt(p.l10n_cr_fe_max_reintentos, 10) || 3,
            l10n_cr_fe_validar_xml_xsd: Boolean(p.l10n_cr_fe_validar_xml_xsd),
        };
        if (this.state.esAdministrador) {
            if (p.l10n_cr_fe_certificado_limpiar) {
                salida.l10n_cr_fe_certificado_limpiar = true;
            }
            const b64 = (p.l10n_cr_fe_certificado_base64 || "").trim();
            if (b64) {
                salida.l10n_cr_fe_certificado_base64 = b64;
            }
            salida.l10n_cr_fe_certificado_fname = (p.l10n_cr_fe_certificado_fname || "").trim();
            const pin = (p.l10n_cr_fe_pin_certificado || "").trim();
            if (pin) {
                salida.l10n_cr_fe_pin_certificado = pin;
            }
        }
        return salida;
    }

    async guardarPanelEmisor() {
        if (!this.state.puedeConfiguracionFe) {
            return;
        }
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        this.state.panelConfigGuardando = true;
        try {
            await this.orm.call("ae360.fe.config.panel", "guardar_valores_panel", [this._payloadEmisorParaGuardar()]);
            this.notification.add(_t("Datos del emisor guardados."), { type: "success" });
            this.state.panelConfig.l10n_cr_fe_certificado_base64 = "";
            this.state.panelConfig.l10n_cr_fe_certificado_limpiar = false;
            await this._cargarPanelConfig();
            if (this.state.esAdministrador && this.state.panelConfig.l10n_cr_fe_certificado_registrado) {
                await this.validarCertificadoP12Panel(undefined, { preferStoredPin: true });
            }
        } catch (e) {
            console.error("AE360 FE: error guardando emisor", e);
            this.notification.add(_t("No se pudo guardar la configuración del emisor."), { type: "danger" });
        } finally {
            this.state.panelConfigGuardando = false;
        }
    }

    async ejecutarPruebaConexionFe(opciones = {}) {
        if (!this.state.puedeConfiguracionFe) {
            return;
        }
        const abrirModal = opciones.abrirModal === true;
        try {
            const r = await this.orm.call("ae360.fe.config.panel", "ejecutar_prueba_conexion_fe", []);
            const htmlPasos = (r?.html_waf_pasos || []).filter((p) => (p?.html || "").trim());
            this.state.pruebaHaciendaResultado = r;
            this.state.pruebaHaciendaWafHtml = htmlPasos;
            this.state.pruebaHaciendaWafIndice = 0;
            this.state.modalPruebaConexionVisible = abrirModal;
            const tipo = this._tipoNotificacionPruebaHacienda(r);
            this.notification.add(
                _tFe(
                    "Connection test finished — see the detailed result.",
                    "Prueba de conexión finalizada — consulte el resultado detallado.",
                ),
                {
                    type: tipo,
                },
            );
            if (htmlPasos.length) {
                this.abrirModalHtmlWafPrueba(0);
            } else {
                this.state.modalHtmlWafVisible = false;
            }
        } catch (e) {
            const msg = e?.data?.message || e?.message || String(e);
            this.notification.add(msg, { type: "warning" });
        }
    }

    cerrarModalPruebaConexion() {
        this.state.modalPruebaConexionVisible = false;
    }

    abrirModalPruebaConexionResultado() {
        if (this.state.pruebaHaciendaResultado) {
            this.state.modalPruebaConexionVisible = true;
        }
    }

    _tipoNotificacionPruebaHacienda(r) {
        if (!r) {
            return "danger";
        }
        if (r.ok) {
            return "success";
        }
        if (r.oauth_token_ok) {
            return "success";
        }
        if (r.bloqueo_red) {
            return "warning";
        }
        return "danger";
    }

    etiquetaAmbienteHacienda(ambiente) {
        const mapa = {
            staging: _tFe("Staging (sandbox)", "Pruebas (sandbox)"),
            produccion: _tFe("Production", "Producción"),
        };
        return mapa[ambiente] || ambiente || "—";
    }

    tituloModalPruebaConexionHacienda() {
        return _tFe(
            "Connection test result — Hacienda",
            "Resultado — prueba de conexión con Hacienda",
        );
    }

    etiquetaModalPruebaAmbiente() {
        return _tFe("Environment", "Ambiente");
    }

    etiquetaModalPruebaTokenOAuth() {
        return _tFe("OAuth2 token", "Token OAuth2");
    }

    etiquetaModalPruebaBloqueoWaf() {
        return _tFe("WAF/HTML block", "Bloqueo WAF/HTML");
    }

    etiquetaModalPruebaBloqueoWafSospechado() {
        return _tFe("Suspected", "Sospechado");
    }

    etiquetaModalPruebaConectividadRecepcion() {
        return _tFe("Reception connectivity", "Conectividad recepción");
    }

    textoModalPruebaHttpMenor500() {
        return _tFe(
            "HTTP < 500 (does not prove credentials by itself)",
            "HTTP < 500 (no prueba credenciales por sí solo)",
        );
    }

    etiquetaModalPasosPrueba() {
        return _tFe("Test steps", "Pasos de la prueba");
    }

    etiquetaModalColumnaPaso() {
        return _tFe("Step", "Paso");
    }

    etiquetaModalColumnaEstado() {
        return _tFe("Status", "Estado");
    }

    etiquetaModalColumnaDetalle() {
        return _tFe("Detail", "Detalle");
    }

    textoModalBloqueoRedHtml() {
        return _tFe(
            "Network/HTML block (not a Hacienda JSON error).",
            "Bloqueo de red/HTML (no es error JSON de Hacienda).",
        );
    }

    etiquetaModalVerHtmlWaf() {
        return _tFe("View WAF HTML", "Ver HTML del WAF");
    }

    etiquetaModalCerrar() {
        return _tFe("Close", "Cerrar");
    }

    resumenTextoPruebaHacienda(r) {
        if (!r) {
            return "";
        }
        const codigos = {
            ok_all: _tFe(
                "All checks passed: OAuth2 token received and reception / invoices probes behaved as expected.",
                "Todas las comprobaciones pasaron: se obtuvo el token OAuth2 y las pruebas de recepción y comprobantes se comportaron como se esperaba.",
            ),
            oauth_ok_waf: _tFe(
                "OAuth2 token was obtained (ATV password accepted by the IdP), but one or more API steps returned an HTML page (WAF/proxy), not JSON from Hacienda.",
                "Se obtuvo el token OAuth2 (contraseña ATV aceptada por el IdP), pero uno o más pasos de la API devolvieron una página HTML (WAF/proxy), no JSON de Hacienda.",
            ),
            oauth_ok_partial: _tFe(
                "OAuth2 token was obtained (ATV password accepted by the IdP). One or more later probes failed; see the steps below.",
                "Se obtuvo el token OAuth2 (contraseña ATV aceptada por el IdP). Falló una o más pruebas posteriores; revise los pasos siguientes.",
            ),
            waf_no_cookie: _tFe(
                "Network block suspected: the response looks like HTML (WAF, proxy, or firewall), not JSON from Hacienda. If OAuth works from this server but API steps fail, paste the Cookie header from your browser into «Cookie WAF» on the Credentials tab and retry.",
                "Se sospecha bloqueo de red: la respuesta parece HTML (WAF, proxy o firewall), no JSON de Hacienda. Si OAuth funciona desde este servidor pero fallan los pasos de API, pegue el encabezado Cookie del navegador en «Cookie WAF» (Credenciales) y vuelva a probar.",
            ),
            waf_cookie_expired: _tFe(
                "Network block suspected: HTML response even with a configured WAF cookie. The cookie may have expired — copy a fresh Cookie header from the browser, save credentials, and retry.",
                "Se sospecha bloqueo de red: respuesta HTML aunque hay cookie WAF configurada. La cookie pudo caducar: copie un encabezado Cookie nuevo del navegador, guarde credenciales y vuelva a probar.",
            ),
            recep_no_oauth: _tFe(
                "The reception host returned HTTP < 500 (some connectivity), but no OAuth2 token was issued. Verify ATV user/password and that the environment matches the account.",
                "El host de recepción respondió con HTTP < 500 (hay algo de conectividad), pero no se emitió token OAuth2. Verifique usuario/contraseña ATV y que el ambiente coincida con la cuenta.",
            ),
            missing_credentials: _tFe(
                "Configure ATV username and password before running this test (administrator must save the ATV password).",
                "Configure usuario y contraseña ATV antes de ejecutar la prueba (el administrador debe guardar la contraseña ATV).",
            ),
            failed_generic: _tFe(
                "One or more checks failed; see the steps below for HTTP status and details.",
                "Una o más comprobaciones fallaron; revise los pasos siguientes para el estado HTTP y el detalle.",
            ),
        };
        return codigos[r.resumen_codigo] || codigos.failed_generic;
    }

    hintTextoPruebaHacienda(r) {
        if (!r?.hint_codigo) {
            return "";
        }
        const codigos = {
            waf_cookie_missing: _tFe(
                "Paste the full Cookie header from your browser (DevTools → Network) into «Cookie WAF» on the Credentials tab, save, and retry.",
                "Pegue el encabezado Cookie completo del navegador (Herramientas de desarrollo → Red) en «Cookie WAF» (Credenciales), guarde y vuelva a probar.",
            ),
            waf_cookie_expired: _tFe(
                "The saved WAF cookie may have expired. Open Hacienda/ATV in the browser, copy a fresh Cookie header, save credentials, and retry.",
                "La cookie WAF guardada pudo caducar. Abra Hacienda/ATV en el navegador, copie un encabezado Cookie nuevo, guarde credenciales y vuelva a probar.",
            ),
        };
        return codigos[r.hint_codigo] || "";
    }

    tituloPasoPruebaHacienda(key) {
        const codigos = {
            oauth_token: _tFe(
                "OAuth2 access token (password grant)",
                "Token de acceso OAuth2 (grant password)",
            ),
            recepcion_post_sin_bearer: _tFe(
                "Reception API — POST without Bearer (connectivity)",
                "API recepción — POST sin Bearer (conectividad)",
            ),
            recepcion_post_con_bearer: _tFe(
                "Reception API — POST with Bearer",
                "API recepción — POST con Bearer",
            ),
            comprobantes_get_bearer: _tFe(
                "Invoices API — GET with Bearer",
                "API comprobantes — GET con Bearer",
            ),
        };
        return codigos[key] || key || "—";
    }

    detallePasoPruebaHacienda(paso) {
        if (!paso) {
            return "";
        }
        const codigos = {
            atv_session_ok: _tFe("ATV session obtained (token).", "Sesión ATV obtenida (token)."),
            html_waf_block: _tFe(
                "HTML response (possible firewall, proxy, or WAF block). Not a normal JSON error from Hacienda.",
                "Respuesta HTML (posible firewall, proxy o bloqueo WAF). No es un error JSON normal de Hacienda.",
            ),
            api_error: _tFe("API or network error (see detail).", "Error de API o red (ver detalle)."),
        };
        if (paso.detalle_codigo && codigos[paso.detalle_codigo]) {
            return codigos[paso.detalle_codigo];
        }
        return paso.detalle || "";
    }

    etiquetaEstadoPasoPrueba(exito) {
        return exito ? _tFe("Passed", "Correcto") : _tFe("Failed", "Falló");
    }

    claseBadgeEstadoPasoPrueba(exito) {
        return exito ? "text-bg-success" : "text-bg-danger";
    }

    claseAlertaPruebaConexion(r) {
        if (!r) {
            return "alert-secondary";
        }
        if (r.ok) {
            return "alert-success";
        }
        if (r.oauth_token_ok && !r.bloqueo_red) {
            return "alert-warning";
        }
        if (r.oauth_token_ok) {
            return "alert-warning";
        }
        if (r.bloqueo_red) {
            return "alert-warning";
        }
        return "alert-danger";
    }

    etiquetaOpcionPasoWaf(paso, indice) {
        const titulo = this.tituloPasoPruebaHacienda(paso?.key);
        return `${indice + 1}. ${titulo} (HTTP ${paso?.http ?? "—"})`;
    }

    etiquetaSiNo(valor) {
        return valor ? _tFe("Yes", "Sí") : _tFe("No", "No");
    }

    pasoHtmlWafActual() {
        const pasos = this.state.pruebaHaciendaWafHtml || [];
        if (!pasos.length) {
            return null;
        }
        const idx = Math.min(
            Math.max(0, this.state.pruebaHaciendaWafIndice || 0),
            pasos.length - 1,
        );
        return pasos[idx];
    }

    abrirModalHtmlWafPrueba(indice = 0) {
        if (!(this.state.pruebaHaciendaWafHtml || []).length) {
            return;
        }
        this.state.pruebaHaciendaWafIndice = indice;
        this.state.pruebaHaciendaVistaHtmlModo = "preview";
        this.state.modalHtmlWafVisible = true;
    }

    abrirModalHtmlWafDesdePaso(paso) {
        const pasos = this.state.pruebaHaciendaWafHtml || [];
        const key = paso?.key;
        let indice = pasos.findIndex((p) => p.key === key);
        if (indice < 0) {
            indice = 0;
        }
        this.abrirModalHtmlWafPrueba(indice);
    }

    cerrarModalHtmlWafPrueba() {
        this.state.modalHtmlWafVisible = false;
    }

    alCambiarPasoHtmlWaf(ev) {
        const idx = parseInt(ev.target.value, 10);
        this.state.pruebaHaciendaWafIndice = Number.isFinite(idx) ? idx : 0;
    }

    alternarVistaHtmlWaf(modo) {
        this.state.pruebaHaciendaVistaHtmlModo = modo === "source" ? "source" : "preview";
    }

    alCambiarEmisorPais(ev) {
        const v = parseInt(ev.target.value, 10);
        this.state.panelConfig.country_id = Number.isFinite(v) ? v : false;
    }

    alCambiarEmisorCedulaTipo(ev) {
        this.state.panelConfig.l10n_cr_fe_cedula_tipo = ev.target.value;
    }

    alCambiarEmisorVat(ev) {
        this.state.panelConfig.vat = ev.target.value;
    }

    alCambiarEmisorSucursal(ev) {
        const n = parseInt(ev.target.value, 10);
        this.state.panelConfig.l10n_cr_fe_sucursal = Number.isFinite(n) ? n : 1;
    }

    alCambiarEmisorTerminal(ev) {
        const n = parseInt(ev.target.value, 10);
        this.state.panelConfig.l10n_cr_fe_terminal = Number.isFinite(n) ? n : 1;
    }

    alCambiarEmisorTimeout(ev) {
        const n = parseInt(ev.target.value, 10);
        this.state.panelConfig.l10n_cr_fe_timeout = Number.isFinite(n) ? n : 10;
    }

    alCambiarEmisorReintentos(ev) {
        const n = parseInt(ev.target.value, 10);
        this.state.panelConfig.l10n_cr_fe_max_reintentos = Number.isFinite(n) ? n : 3;
    }

    alCambiarEmisorValidarXsd(ev) {
        this.state.panelConfig.l10n_cr_fe_validar_xml_xsd = ev.target.checked;
    }

    alCambiarEmisorLimpiarCert(ev) {
        this.state.panelConfig.l10n_cr_fe_certificado_limpiar = ev.target.checked;
    }

    alCambiarEmisorNombreCert(ev) {
        this.state.panelConfig.l10n_cr_fe_certificado_fname = ev.target.value;
    }

    alCambiarEmisorPinCert(ev) {
        this.state.panelConfig.l10n_cr_fe_pin_certificado = ev.target.value;
    }

    /**
     * Estado del .p12 en servidor (el &lt;input type="file"&gt; del navegador no puede mostrar
     * el nombre remoto; siempre dirá «ningún archivo seleccionado» hasta que elija uno nuevo).
     */
    etiquetaArchivoP12EnServidor() {
        const fname = (this.state.panelConfig.l10n_cr_fe_certificado_fname || "").trim();
        if (!this.state.panelConfig?.l10n_cr_fe_certificado_registrado) {
            if (fname) {
                return _tFe(
                    "Reference name «%s» is saved but the certificate binary is missing on the server. Upload the .p12 again and click «Save issuer».",
                    "Hay nombre de referencia «%s» pero falta el binario del certificado en el servidor. Vuelva a subir el .p12 y pulse «Guardar emisor».",
                ).replace("%s", fname);
            }
            return _tFe(
                "No certificate is stored on the server. Choose a .p12 file and click «Save issuer».",
                "No hay certificado guardado en el servidor. Elija un archivo .p12 y pulse «Guardar emisor».",
            );
        }
        const tam = Number(this.state.panelConfig.l10n_cr_fe_certificado_tamano_bytes) || 0;
        const tamKb = tam > 0 ? ` (${Math.round(tam / 102.4) / 10} KB)` : "";
        if (fname) {
            return _tFe(
                "Certificate on server: %s%size. The file selector above only shows a newly chosen file, not the stored one.",
                "Certificado en servidor: %s%size. El selector de archivo de arriba solo muestra un archivo recién elegido, no el guardado.",
            )
                .replace("%s", fname)
                .replace("%size", tamKb);
        }
        return _tFe(
            "A certificate binary is stored on the server (reference filename is empty).",
            "Hay un certificado guardado en el servidor (falta el nombre de referencia).",
        );
    }

    claseTextoArchivoP12EnServidor() {
        const fname = (this.state.panelConfig.l10n_cr_fe_certificado_fname || "").trim();
        if (!this.state.panelConfig?.l10n_cr_fe_certificado_registrado) {
            return fname ? "text-danger" : "text-muted";
        }
        const insp = this.state.ultimaInspeccionCertificadoDatos;
        if (insp && !insp.ok) {
            return "text-warning";
        }
        return "text-success";
    }

    _esFalloPinOCertificadoPkcs12(mensaje) {
        const s = String(mensaje || "").toLowerCase();
        return (
            s.includes("pkcs12") ||
            s.includes("deserialize") ||
            s.includes("invalid password") ||
            s.includes("contraseña") ||
            s.includes("pin")
        );
    }

    async _inspeccionarCertificadoP12Rpc(pinTemporal) {
        const b64 = (this.state.panelConfig.l10n_cr_fe_certificado_base64 || "").trim();
        const pinArg = pinTemporal === null || pinTemporal === undefined ? false : pinTemporal;
        const args = b64 ? [pinArg, b64] : [pinArg];
        return this.orm.call(
            "ae360.fe.config.panel",
            "inspeccionar_certificado_p12_con_pin",
            args,
        );
    }

    /**
     * Valida el .p12 (servidor o archivo pendiente en el formulario).
     * Con el botón «Validar certificado» se prioriza el PIN guardado en la compañía.
     * @param {string|null|undefined} [pinExplicito]
     * @param {{ preferStoredPin?: boolean }} [opciones]
     */
    async validarCertificadoP12Panel(pinExplicito, opciones = {}) {
        if (!this.state.esAdministrador) {
            return;
        }
        const pinForm = (this.state.panelConfig.l10n_cr_fe_pin_certificado || "").trim();
        const hayPinGuardado = Boolean(this.state.panelConfig.hay_pin_certificado_guardada);
        const preferStoredPin = Boolean(opciones.preferStoredPin);
        const pinCampo =
            pinExplicito !== undefined && pinExplicito !== null
                ? String(pinExplicito).trim()
                : pinForm;

        const intentosPin = [];
        if (preferStoredPin && hayPinGuardado) {
            intentosPin.push(false);
            if (pinCampo) {
                intentosPin.push(pinCampo);
            }
        } else if (pinCampo) {
            intentosPin.push(pinCampo);
            if (hayPinGuardado && pinCampo !== false) {
                intentosPin.push(false);
            }
        } else {
            intentosPin.push(false);
        }

        this.state.procesandoInspeccionCertificado = true;
        this.state.ultimaInspeccionCertificadoDatos = null;
        try {
            let resultado = { ok: false, mensaje: "" };
            let retriedWithStoredPin = false;
            for (let i = 0; i < intentosPin.length; i++) {
                const pinArg = intentosPin[i];
                resultado = await this._inspeccionarCertificadoP12Rpc(pinArg);
                if (resultado.ok) {
                    if (i > 0 && pinArg === false) {
                        retriedWithStoredPin = true;
                    }
                    break;
                }
                if (i < intentosPin.length - 1 && this._esFalloPinOCertificadoPkcs12(resultado.mensaje)) {
                    if (pinArg !== false) {
                        retriedWithStoredPin = true;
                    }
                    continue;
                }
                break;
            }
            if (resultado.ok && retriedWithStoredPin) {
                this.state.panelConfig.l10n_cr_fe_pin_certificado = "";
            }
            if (resultado.ok) {
                this.state.ultimaInspeccionCertificadoDatos = resultado;
                this.notification.add(_t("Certificate validated successfully."), { type: "success" });
            } else {
                const mensaje = resultado.mensaje || _t("Could not read the certificate.");
                this.state.ultimaInspeccionCertificadoDatos = { ok: false, mensaje };
                this.notification.add(mensaje, { type: "danger" });
            }
        } catch (e) {
            console.error("AE360 FE: inspección certificado", e);
            const msg =
                e?.data?.message ||
                e?.message ||
                (typeof e?.data?.arguments?.[0] === "string" ? e.data.arguments[0] : "") ||
                _t("Error validating certificate.");
            const texto = String(msg);
            this.state.ultimaInspeccionCertificadoDatos = { ok: false, mensaje: texto };
            this.notification.add(texto, { type: "danger" });
        } finally {
            this.state.procesandoInspeccionCertificado = false;
        }
    }

    alSeleccionarCertificadoP12(ev) {
        const archivo = ev.target.files && ev.target.files[0];
        ev.target.value = "";
        if (!archivo || !this.state.esAdministrador) {
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            const res = String(reader.result || "");
            const idx = res.indexOf("base64,");
            this.state.panelConfig.l10n_cr_fe_certificado_base64 =
                idx >= 0 ? res.slice(idx + 7) : res;
            if (!this.state.panelConfig.l10n_cr_fe_certificado_fname) {
                this.state.panelConfig.l10n_cr_fe_certificado_fname = archivo.name || "";
            }
            const pinForm = (this.state.panelConfig.l10n_cr_fe_pin_certificado || "").trim();
            if (pinForm) {
                void this.validarCertificadoP12Panel(pinForm);
            }
        };
        reader.readAsDataURL(archivo);
    }

    _valoresPanelParaGuardar() {
        const panel = this.state.panelConfig;
        const salida = {
            l10n_cr_fe_habilitado: Boolean(panel.l10n_cr_fe_habilitado),
            l10n_cr_fe_ambiente: panel.l10n_cr_fe_ambiente || "staging",
            l10n_cr_fe_usuario_atv: (panel.l10n_cr_fe_usuario_atv || "").trim(),
        };
        if (this.state.esAdministrador) {
            salida.l10n_cr_fe_contrasena_atv = panel.l10n_cr_fe_contrasena_atv ?? "";
            salida.l10n_cr_fe_waf_cookie = (panel.l10n_cr_fe_waf_cookie || "").trim();
        }
        if (panel.muestra_catalogos_admin) {
            salida.ae360_fe_cabys_source_url = panel.ae360_fe_cabys_source_url ?? "";
            salida.ae360_fe_ubicacion_cr_codificacion_url =
                panel.ae360_fe_ubicacion_cr_codificacion_url ?? "";
            salida.ae360_fe_ubicacion_cr_sync_timeout = panel.ae360_fe_ubicacion_cr_sync_timeout;
            salida.ae360_fe_ubicacion_cr_sync_enabled = Boolean(panel.ae360_fe_ubicacion_cr_sync_enabled);
            salida.ae360_fe_ciiu_correspondencia_url = panel.ae360_fe_ciiu_correspondencia_url ?? "";
        }
        return salida;
    }

    async guardarPanelConfig() {
        if (!this.state.puedeConfiguracionFe) {
            return;
        }
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        this.state.panelConfigGuardando = true;
        try {
            await this.orm.call("ae360.fe.config.panel", "guardar_valores_panel", [
                this._valoresPanelParaGuardar(),
            ]);
            this.notification.add(_t("Configuración guardada."), { type: "success" });
            await this._cargarPanelConfig();
        } catch (e) {
            console.error("AE360 FE: error guardando configuración del panel", e);
            this.notification.add(_t("No se pudo guardar la configuración."), { type: "danger" });
        } finally {
            this.state.panelConfigGuardando = false;
        }
    }

    irASeccionConfigFe() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.state.pestanaPrincipal = "config_fe";
    }

    alCambiarPanelHabilitado(ev) {
        this.state.panelConfig.l10n_cr_fe_habilitado = ev.target.checked;
    }

    alCambiarPanelAmbiente(ev) {
        this.state.panelConfig.l10n_cr_fe_ambiente = ev.target.value;
    }

    alCambiarPanelUsuarioAtv(ev) {
        this.state.panelConfig.l10n_cr_fe_usuario_atv = ev.target.value;
    }

    alCambiarPanelContrasenaAtv(ev) {
        this.state.panelConfig.l10n_cr_fe_contrasena_atv = ev.target.value;
    }

    alCambiarPanelWafCookie(ev) {
        this.state.panelConfig.l10n_cr_fe_waf_cookie = ev.target.value;
    }

    async guardarPanelCredenciales() {
        await this.guardarPanelConfig();
    }

    irASeccionEmisorFe() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.state.pestanaPrincipal = "emisor_fe";
    }

    alCambiarPanelUrlCabys(ev) {
        this.state.panelConfig.ae360_fe_cabys_source_url = ev.target.value;
    }

    alCambiarPanelUrlUbicacion(ev) {
        this.state.panelConfig.ae360_fe_ubicacion_cr_codificacion_url = ev.target.value;
    }

    alCambiarPanelUrlCiiu(ev) {
        this.state.panelConfig.ae360_fe_ciiu_correspondencia_url = ev.target.value;
    }

    alCambiarPanelTimeoutUbicacion(ev) {
        const parsed = parseInt(ev.target.value, 10);
        this.state.panelConfig.ae360_fe_ubicacion_cr_sync_timeout = Number.isFinite(parsed)
            ? parsed
            : 120;
    }

    alCambiarPanelSyncUbicacion(ev) {
        this.state.panelConfig.ae360_fe_ubicacion_cr_sync_enabled = ev.target.checked;
    }

    async _cargarDatos({ silent } = {}) {
        try {
            const [
                kpis,
                ultimosEnviados,
                ultimosRecibidos,
                estadoHacienda,
                erroresPayload,
                estadoColas,
            ] = await Promise.all([
                this._cargarKPIs(),
                this._cargarUltimosEnviados(),
                this._cargarUltimosRecibidos(),
                this.orm.call("ae360.fe.config.panel", "obtener_estado_hacienda_dashboard", []),
                this.orm.call("ae360.fe.config.panel", "obtener_errores_dashboard", []),
                this.orm.call("ae360.fe.config.panel", "obtener_colas_dashboard", []),
            ]);
            this.state.kpis = kpis;
            this.state.ultimosEnviados = ultimosEnviados;
            this.state.ultimosRecibidos = ultimosRecibidos;
            this.state.estadoHacienda = estadoHacienda || {
                entornos: [],
                fuente: "",
                url_documentacion: "",
                texto_aviso: "",
                credenciales_atv_configuradas: false,
            };
            this.state.erroresFrecuentes = erroresPayload?.filas || erroresPayload || [];
            this.state.erroresResumen = erroresPayload?.resumen || [];
            if (estadoColas && typeof estadoColas === "object") {
                const cron = estadoColas.cron_emision || {};
                this.state.estadoColas = {
                    pendiente: estadoColas.pendiente || 0,
                    en_cola: estadoColas.en_cola || 0,
                    enviado: estadoColas.enviado || 0,
                    procesando: estadoColas.procesando || 0,
                    contingencia: estadoColas.contingencia || 0,
                    error: estadoColas.error || 0,
                    items: estadoColas.items || [],
                    cronEmision: {
                        activo: !!cron.activo,
                        intervaloTexto: cron.intervalo_texto || "",
                        proximaEjecucion: cron.proxima_ejecucion || "",
                    },
                };
            }
            this.state.alertas = this._calcularAlertas(kpis);
        } catch (e) {
            console.error("AE360 FE Dashboard: error cargando datos", e);
            if (!silent) {
                this.notification.add(
                    _t("No se pudieron cargar los datos del panel FE. Intente de nuevo."),
                    { type: "danger" },
                );
            }
        } finally {
            this.state.loading = false;
        }
    }

    async _cargarKPIs() {
        const fecha = this.state.fechaSeleccion || fechaLocalIso();
        return this.orm.call("ae360.fe.config.panel", "obtener_kpis_dashboard_fecha", [fecha]);
    }

    async _cargarUltimosEnviados() {
        const fecha = this.state.fechaSeleccion || fechaLocalIso();
        const payload = await this.orm.call(
            "ae360.fe.config.panel",
            "obtener_ultimos_enviados_dashboard",
            [fecha, 25]
        );
        this.state.ultimosEnviadosNota = payload.usando_todos_los_envios
            ? _t("Sin envíos en la fecha consultada; se muestran los últimos envíos a Hacienda.")
            : "";
        return payload.items || [];
    }

    async _cargarUltimosRecibidos() {
        const fecha = this.state.fechaSeleccion || fechaLocalIso();
        return this.orm.searchRead(
            "account.move",
            [
                ["move_type", "in", ["in_invoice", "in_refund"]],
                ["invoice_date", "=", fecha],
            ],
            [
                "name",
                "partner_id",
                "amount_total",
                "currency_id",
                "l10n_cr_fe_estado",
                "l10n_cr_fe_tipo_comprobante",
                "invoice_date",
                "write_date",
            ],
            { limit: 10, order: "write_date desc" },
        );
    }

    _calcularAlertas(kpis) {
        const alertas = [];
        if (kpis.contingencia > 0) {
            alertas.push({
                tipo: "warning",
                mensaje: `${kpis.contingencia} documento(s) en contingencia pendientes de reenvío.`,
                accion: "fe_contingencia",
            });
        }
        if (kpis.rechazadas > 0) {
            alertas.push({
                tipo: "danger",
                mensaje: `${kpis.rechazadas} factura(s) rechazada(s) requieren corrección.`,
                accion: "fe_rechazadas",
            });
        }
        if ((kpis.error || 0) > 0) {
            alertas.push({
                tipo: "danger",
                mensaje: `${kpis.error} documento(s) con error técnico.`,
                accion: "fe_error",
            });
        }
        return alertas;
    }

    /** Texto del pie: módulo + versión en base (o vacío si aún no hay dato). */
    etiquetaVersionPie() {
        const v = (this.state.versionModulo || "").trim();
        return v ? `ae360_fe · versión ${v}` : "ae360_fe";
    }

    etiquetaFechaLegible() {
        const fs = this.state.fechaSeleccion;
        if (!fs) {
            return "";
        }
        const partes = fs.split("-").map(Number);
        if (partes.length !== 3) {
            return fs;
        }
        const [anno, mes, dia] = partes;
        return new Date(anno, mes - 1, dia).toLocaleDateString("es-CR", {
            weekday: "long",
            year: "numeric",
            month: "long",
            day: "numeric",
        });
    }

    alCambiarFechaDashboard(ev) {
        const valor = ev.target.value;
        if (valor) {
            this.state.fechaSeleccion = valor;
            this.state.loading = true;
            this._cargarDatos({ silent: false });
        }
    }

    abrirInstaladorComponentes() {
        this.action.doAction("ae360.action_ae360_installer");
    }

    abrirReprocesos() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_fe_reprocesos");
    }

    abrirFacturas() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_fe_facturas");
    }

    abrirPendientesEnvio() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_fe_pendientes_envio");
    }

    abrirFacturaCola(moveId) {
        if (!moveId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: moveId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    _mostrarResultadoAccionOdoo(accion) {
        if (accion && accion.type === "ir.actions.client" && accion.tag === "display_notification") {
            const params = accion.params || {};
            this.notification.add(params.message || _t("Operación completada."), {
                title: params.title,
                type: params.type || "success",
                sticky: !!params.sticky,
            });
        }
    }

    async enviarDocumentoCola(moveId, moveName = "") {
        await this.abrirModalEmision(moveId, moveName);
    }

    cerrarModalEmision() {
        if (this.state.modalEmision.cargando) {
            return;
        }
        this.state.modalEmision = estadoInicialModalEmision();
    }

    modalEmisionCambiarPestana(pestana) {
        this.state.modalEmision.pestana = pestana;
    }

    iconoPasoEmision(estado) {
        const map = {
            ok: "fa fa-check-circle text-success",
            error: "fa fa-times-circle text-danger",
            running: "fa fa-spinner fa-spin text-primary",
            pending: "fa fa-circle-o text-muted",
        };
        return map[estado] || map.pending;
    }

    copiarDesdeTextarea(ev) {
        const grupo = ev?.currentTarget?.closest?.(".input-group");
        const textarea = grupo?.querySelector?.("textarea");
        const contenido = textarea?.value ?? textarea?.textContent ?? "";
        return this.copiarTextoPortapapeles(contenido);
    }

    _copiarTextoFallback(contenido) {
        const ta = document.createElement("textarea");
        ta.value = contenido;
        ta.setAttribute("readonly", "readonly");
        ta.style.position = "fixed";
        ta.style.left = "-9999px";
        ta.style.top = "0";
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        let ok = false;
        try {
            ok = document.execCommand("copy");
        } catch (e) {
            console.warn("AE360 FE: execCommand copy", e);
        }
        document.body.removeChild(ta);
        return ok;
    }

    async copiarTextoPortapapeles(texto) {
        const contenido = (texto || "").toString();
        if (!contenido) {
            return;
        }
        if (navigator.clipboard?.writeText) {
            try {
                await navigator.clipboard.writeText(contenido);
                this.notification.add(_t("Copiado al portapapeles."), { type: "success" });
                return;
            } catch (e) {
                console.warn("AE360 FE: clipboard API", e);
            }
        }
        if (this._copiarTextoFallback(contenido)) {
            this.notification.add(_t("Copiado al portapapeles."), { type: "success" });
        } else {
            this.notification.add(_t("No se pudo copiar. Seleccione el texto manualmente."), {
                type: "warning",
            });
        }
    }

    _onEscapeModales(ev) {
        if (ev.key !== "Escape") {
            return;
        }
        if (this.state.modalDocumentos?.abierto) {
            ev.preventDefault();
            this.cerrarModalDocumentos();
            return;
        }
        if (this.state.modalEmision?.abierto && !this.state.modalEmision.cargando) {
            ev.preventDefault();
            this.cerrarModalEmision();
            return;
        }
        if (this.state.modalHtmlWafVisible) {
            ev.preventDefault();
            this.cerrarModalHtmlWafPrueba();
            return;
        }
        if (this.state.modalPruebaConexionVisible) {
            ev.preventDefault();
            this.cerrarModalPruebaConexion();
        }
    }

    cerrarModalDocumentos() {
        this.state.modalDocumentos = estadoInicialModalDocumentos();
    }

    modalDocumentosCambiarPestana(pestana) {
        this.state.modalDocumentos.pestana = pestana;
    }

    _aplicarDatosRespuestaHaciendaEnEstado(estadoDestino, datos) {
        const payload = datos || {};
        const filas = Array.isArray(payload.filas) ? payload.filas : [];
        const textoRespuesta = (payload.texto_respuesta || "").trim();
        const textoFormateado = (payload.texto_respuesta_formateado || textoRespuesta).trim();
        estadoDestino.respuestaResumen = filas;
        estadoDestino.tieneRespuestaResumen = filas.length > 0;
        estadoDestino.xmlRespuesta = textoRespuesta;
        estadoDestino.xmlRespuestaFormateado = textoFormateado || textoRespuesta;
        estadoDestino.tieneXmlRespuesta = !!textoRespuesta;
        estadoDestino.tieneRespuestaHacienda =
            estadoDestino.tieneXmlRespuesta || estadoDestino.tieneRespuestaResumen;
    }

    async _cargarRespuestaHaciendaEnEstado(estadoDestino, moveId) {
        try {
            const datos = await this.orm.call(
                "account.move",
                "l10n_cr_fe_datos_respuesta_hacienda_panel",
                [[moveId]],
            );
            this._aplicarDatosRespuestaHaciendaEnEstado(estadoDestino, datos);
        } catch (e) {
            console.warn("AE360 FE: datos respuesta Hacienda", e);
            estadoDestino.respuestaResumen = [];
            estadoDestino.tieneRespuestaResumen = false;
            estadoDestino.tieneRespuestaHacienda = false;
        }
    }


    async _cargarArtefactosFeEnModal(estadoDestino, moveId) {
        const filas = await this.orm.read("account.move", [moveId], [
            "l10n_cr_fe_pdf_factura_electronica",
            "l10n_cr_fe_pdf_factura_electronica_nombre",
            "l10n_cr_fe_xml_envio",
            "l10n_cr_fe_consecutivo",
            "l10n_cr_fe_clave",
        ]);
        const move = filas[0] || {};
        const pdfB64 = (move.l10n_cr_fe_pdf_factura_electronica || "").trim();
        const xmlEnvio = (move.l10n_cr_fe_xml_envio || "").trim();
        let xmlEnvioFmt = xmlEnvio;
        try {
            if (xmlEnvio) {
                xmlEnvioFmt = await this.orm.call("account.move", "l10n_cr_fe_formatear_xml", [xmlEnvio]);
            }
        } catch (e) {
            console.warn("AE360 FE: formateo XML envío en servidor", e);
            xmlEnvioFmt = formatearXmlLegible(xmlEnvio);
        }
        if (xmlEnvio && !xmlEnvioFmt.includes("\n")) {
            xmlEnvioFmt = formatearXmlLegible(xmlEnvio);
        }
        await this._cargarRespuestaHaciendaEnEstado(estadoDestino, moveId);
        const tituloFe = (move.l10n_cr_fe_consecutivo || "").trim();
        estadoDestino.cargando = false;
        estadoDestino.tienePdf = !!pdfB64;
        estadoDestino.pdfDataUrl = pdfB64 ? `data:application/pdf;base64,${pdfB64}` : "";
        estadoDestino.xmlEnvio = xmlEnvio;
        estadoDestino.xmlEnvioFormateado = xmlEnvioFmt || xmlEnvio;
        estadoDestino.tieneXmlEnvio = !!xmlEnvio;
        if (tituloFe) {
            estadoDestino.moveNameFe = tituloFe;
        }
        return move;
    }

    async abrirModalDocumentosEnviados(moveId, moveName = "", pestanaInicial = "pdf") {
        if (!moveId) {
            return;
        }
        const pestana = ["pdf", "xml_envio", "respuesta_hacienda"].includes(pestanaInicial)
            ? pestanaInicial === "respuesta_resumen"
                ? "respuesta_hacienda"
                : pestanaInicial
            : "pdf";
        this.state.modalDocumentos = {
            ...estadoInicialModalDocumentos(),
            abierto: true,
            moveId,
            moveName: moveName || `#${moveId}`,
            cargando: true,
            pestana,
        };
        try {
            await this._cargarArtefactosFeEnModal(this.state.modalDocumentos, moveId);
            const xmlEnvio = this.state.modalDocumentos.xmlEnvio;
            const pdfB64 = this.state.modalDocumentos.tienePdf;
            const tieneRespuesta = this.state.modalDocumentos.tieneRespuestaHacienda;
            if (pestana === "pdf" && !pdfB64 && xmlEnvio) {
                this.state.modalDocumentos.pestana = "xml_envio";
            } else if (pestana === "pdf" && !pdfB64 && tieneRespuesta) {
                this.state.modalDocumentos.pestana = "respuesta_hacienda";
            } else if (pestana === "xml_envio" && !xmlEnvio && tieneRespuesta) {
                this.state.modalDocumentos.pestana = "respuesta_hacienda";
            } else if (pestana === "respuesta_hacienda" && !tieneRespuesta && xmlEnvio) {
                this.state.modalDocumentos.pestana = "xml_envio";
            }
            const activa2 = this.state.modalDocumentos.pestana;
            const vacio =
                (activa2 === "pdf" && !pdfB64) ||
                (activa2 === "xml_envio" && !xmlEnvio) ||
                (activa2 === "respuesta_hacienda" && !tieneRespuesta);
            if (vacio) {
                this.state.modalDocumentos.mensajeVacio = _t(
                    "No hay archivo disponible para este comprobante."
                );
            }
        } catch (e) {
            console.error("AE360 FE: error cargando archivos del comprobante", e);
            this.state.modalDocumentos.cargando = false;
            this.state.modalDocumentos.mensajeVacio = _t(
                "No se pudieron cargar los archivos del comprobante."
            );
            this.notification.add(this.state.modalDocumentos.mensajeVacio, { type: "danger" });
        }
    }

    _delay(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    async _animarPasosEmisionDesdeServidor(pasosServidor) {
        let pasos = PASOS_EMISION_PLANTILLA.map((p) => ({ ...p, state: "pending", message: "" }));
        this.state.modalEmision.pasos = pasos;
        for (const pasoSrv of pasosServidor || []) {
            const idx = pasos.findIndex((p) => p.id === pasoSrv.id);
            if (idx < 0) {
                continue;
            }
            pasos = pasos.map((p, i) =>
                i === idx ? { ...p, state: "running", message: "" } : { ...p }
            );
            this.state.modalEmision.pasos = pasos;
            await this._delay(180);
            pasos = pasos.map((p, i) => (i === idx ? { ...pasoSrv } : { ...p }));
            this.state.modalEmision.pasos = pasos;
            if (pasoSrv.state === "error") {
                break;
            }
            await this._delay(220);
        }
    }

    async abrirModalEmision(moveId, moveName = "") {
        if (!moveId || this.state.colaProcesando) {
            return;
        }
        this.state.colaProcesando = true;
        this.state.modalEmision = {
            ...estadoInicialModalEmision(),
            abierto: true,
            moveId,
            moveName: moveName || `#${moveId}`,
            cargando: true,
        };
        try {
            const resultado = await this.orm.call("account.move", "l10n_cr_fe_emitir_con_seguimiento", [
                [moveId],
            ]);
            await this._animarPasosEmisionDesdeServidor(resultado.pasos || []);
            this.state.modalEmision.terminado = true;
            this.state.modalEmision.cargando = false;
            this.state.modalEmision.exito = !!resultado.success;
            this.state.modalEmision.mensajeError = resultado.mensaje_error || "";
            const xmlEnvioRaw = resultado.xml_envio || "";
            this.state.modalEmision.xmlEnvio = xmlEnvioRaw;
            this.state.modalEmision.xmlEnvioFormateado = formatearXmlLegible(xmlEnvioRaw);
            try {
                if (xmlEnvioRaw) {
                    this.state.modalEmision.xmlEnvioFormateado = await this.orm.call(
                        "account.move",
                        "l10n_cr_fe_formatear_xml",
                        [xmlEnvioRaw]
                    );
                }
            } catch (e) {
                console.warn("AE360 FE: formateo XML emisión", e);
            }
            await this._cargarRespuestaHaciendaEnEstado(this.state.modalEmision, moveId);
            this.state.modalEmision.tienePdf = !!(resultado.pdf_base64 || "");
            this.state.modalEmision.pdfDataUrl = resultado.pdf_base64
                ? `data:application/pdf;base64,${resultado.pdf_base64}`
                : "";
            if (resultado.consecutivo) {
                this.state.modalEmision.moveName = `${moveName || ""} · ${resultado.consecutivo}`.replace(/^ · /, "");
            }
            if (resultado.success && this.state.modalEmision.tienePdf) {
                this.state.modalEmision.pestana = "pdf";
            } else if (resultado.success && this.state.modalEmision.tieneRespuestaHacienda) {
                this.state.modalEmision.pestana = "respuesta_hacienda";
            } else if (resultado.success && xmlEnvioRaw) {
                this.state.modalEmision.pestana = "xml_envio";
            }
            await this._cargarDatos({ silent: true });
        } catch (e) {
            console.error("AE360 FE Dashboard: error emisión con seguimiento", e);
            this.state.modalEmision.cargando = false;
            this.state.modalEmision.terminado = true;
            const msg =
                e?.data?.message ||
                e?.message ||
                _t("No se pudo ejecutar el envío. Revise la configuración FE.");
            this.state.modalEmision.pasos = [
                {
                    id: "error",
                    label: _t("Error"),
                    state: "error",
                    message: typeof msg === "string" ? msg : String(msg),
                },
            ];
            this.notification.add(_t("Error al enviar a Hacienda."), { type: "danger" });
        } finally {
            this.state.colaProcesando = false;
        }
    }

    async devolverDocumentoACola(moveId) {
        if (!moveId || this.state.colaProcesando) {
            return;
        }
        this.state.colaProcesando = true;
        try {
            const accion = await this.orm.call("account.move", "action_l10n_cr_fe_devolver_a_cola", [[moveId]]);
            this._mostrarResultadoAccionOdoo(accion);
            await this._cargarDatos({ silent: true });
        } catch (e) {
            console.error("AE360 FE Dashboard: error devolviendo documento a cola", e);
            this.notification.add(_t("No se pudo devolver el documento a la cola."), { type: "danger" });
        } finally {
            this.state.colaProcesando = false;
        }
    }

    async procesarColaPendientesAhora() {
        if (this.state.colaProcesando) {
            return;
        }
        this.state.colaProcesando = true;
        try {
            const accion = await this.orm.call(
                "ae360.fe.config.panel",
                "procesar_cola_pendientes_dashboard",
                [],
            );
            this._mostrarResultadoAccionOdoo(accion);
            await this._cargarDatos({ silent: true });
        } catch (e) {
            console.error("AE360 FE Dashboard: error procesando cola pendientes", e);
            this.notification.add(
                _t("No se pudo procesar la cola de pendientes."),
                { type: "danger" },
            );
        } finally {
            this.state.colaProcesando = false;
        }
    }

    /**
     * Abre catálogos desde la pestaña «Catálogos FE» con acción en línea (nombre visible en breadcrumb)
     * y sin depender de xmlids en ir.model.data hasta que se actualice el módulo en la base.
     */
    abrirVentanaCatalogoFe(clave) {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        const ventanas = {
            cabys: {
                type: "ir.actions.act_window",
                name: "Catálogo CABYS",
                res_model: "l10n_cr.cabys.catalog",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            forma_farmaceutica: {
                type: "ir.actions.act_window",
                name: "Formas farmacéuticas FE",
                res_model: "l10n_cr.forma.farmaceutica",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            unidad_medida_fe: {
                type: "ir.actions.act_window",
                name: "Unidades de medida FE (Nota 15)",
                res_model: "l10n_cr.unidad_medida_fe",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            tipo_codigo_comercial_fe: {
                type: "ir.actions.act_window",
                name: "Tipo código comercial FE (Nota 12)",
                res_model: "l10n_cr.tipo_codigo_comercial_fe",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            tipo_transaccion_fe: {
                type: "ir.actions.act_window",
                name: "Tipos de transacción (Nota 22)",
                res_model: "l10n_cr.tipo_transaccion_fe",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            tipo_documento_otros_cargos_fe: {
                type: "ir.actions.act_window",
                name: "Tipo documento otros cargos (Nota 16)",
                res_model: "l10n_cr.tipo_documento_otros_cargos_fe",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            catalogo_codigo_fe: {
                type: "ir.actions.act_window",
                name: "Códigos catálogo FE (Hacienda)",
                res_model: "l10n_cr.codigo_catalogo_fe",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            catalogo_familia_fe: {
                type: "ir.actions.act_window",
                name: "Familias catálogo FE",
                res_model: "l10n_cr.catalogo_familia_fe",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            ciiu: {
                type: "ir.actions.act_window",
                name: "Correspondencia CIIU (ATV / TRIBU-CR)",
                res_model: "l10n_cr.ciiu.correspondencia",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
                context: { search_default_activos: 1 },
            },
            provincia: {
                type: "ir.actions.act_window",
                name: "Provincias CR",
                res_model: "l10n_cr.ubicacion.provincia",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            canton: {
                type: "ir.actions.act_window",
                name: "Cantones CR",
                res_model: "l10n_cr.ubicacion.canton",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            distrito: {
                type: "ir.actions.act_window",
                name: "Distritos CR",
                res_model: "l10n_cr.ubicacion.distrito",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            barrio: {
                type: "ir.actions.act_window",
                name: "Barrios CR",
                res_model: "l10n_cr.ubicacion.barrio",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            impuesto: {
                type: "ir.actions.act_window",
                name: "Impuestos",
                res_model: "account.tax",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            producto: {
                type: "ir.actions.act_window",
                name: "Productos",
                res_model: "product.template",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
            contacto: {
                type: "ir.actions.act_window",
                name: "Contactos",
                res_model: "res.partner",
                view_mode: "list,form",
                views: [
                    [false, "list"],
                    [false, "form"],
                ],
                target: "current",
            },
        };
        const accion = ventanas[clave];
        if (!accion) {
            return;
        }
        this.action.doAction(accion);
    }

    abrirCatalogoCabys() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_l10n_cr_cabys_catalog");
    }

    abrirUbicacionesCr() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_l10n_cr_ubicacion_barrio");
    }

    /**
     * call_kw exige lista de ids como primer argumento en métodos de instancia.
     * @returns {Promise<void>}
     */

    /** @returns {Promise<void>} */
    async sincronizarCorrespondenciaCiiuDesdeDashboard() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        if (this.state.sincronizacionCiiuEnCurso) {
            return;
        }
        this.state.sincronizacionCiiuEnCurso = true;
        try {
            const accion = await this.orm.call(
                "ae360.fe.hacienda.sync",
                "sincronizar_correspondencia_ciiu_hacienda",
                [],
            );
            if (accion && accion.type) {
                this.action.doAction(accion);
            }
            await this._cargarPanelConfig();
        } catch (error) {
            const mensaje =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                _t("No se pudo sincronizar la correspondencia CIIU.");
            this.notification.add(String(mensaje), { type: "danger" });
        } finally {
            this.state.sincronizacionCiiuEnCurso = false;
        }
    }

    get propsEmisorCiiuMany2one() {
        const p = this.state.panelConfig;
        const id = p.l10n_cr_fe_actividad_id;
        const value =
            id && Number(id) > 0
                ? {
                      id,
                      display_name:
                          p.l10n_cr_fe_actividad_id_display_name ||
                          p.l10n_cr_fe_actividad ||
                          String(id),
                  }
                : false;
        return {
            relation: "l10n_cr.ciiu.correspondencia",
            value,
            update: (pair) => this._actualizarEmisorCiiuMany2one(pair),
            domain: () => [["active", "=", true]],
            placeholder: this.fePanelM2oStrings.search,
            string: this.fePanelM2oStrings.ciiu,
            canCreate: false,
            canCreateEdit: false,
            canQuickCreate: false,
            canOpen: false,
            context: {},
        };
    }

    get propsEmisorUbicacionProvinciaMany2one() {
        const p = this.state.panelConfig;
        const id = p.l10n_cr_ubicacion_provincia_id;
        const value =
            id && Number(id) > 0
                ? {
                      id,
                      display_name: p.l10n_cr_ubicacion_provincia_id_display_name || String(id),
                  }
                : false;
        return {
            relation: "l10n_cr.ubicacion.provincia",
            value,
            update: (pair) => this._actualizarEmisorUbicacionProvinciaMany2one(pair),
            domain: () => [],
            placeholder: this.fePanelM2oStrings.search,
            string: this.fePanelM2oStrings.provincia,
            canCreate: false,
            canCreateEdit: false,
            canQuickCreate: false,
            canOpen: false,
            context: {},
        };
    }

    get propsEmisorUbicacionCantonMany2one() {
        const p = this.state.panelConfig;
        const id = p.l10n_cr_ubicacion_canton_id;
        const value =
            id && Number(id) > 0
                ? {
                      id,
                      display_name: p.l10n_cr_ubicacion_canton_id_display_name || String(id),
                  }
                : false;
        return {
            relation: "l10n_cr.ubicacion.canton",
            value,
            update: (pair) => this._actualizarEmisorUbicacionCantonMany2one(pair),
            domain: () => {
                const provinciaId = p.l10n_cr_ubicacion_provincia_id;
                return provinciaId ? [["provincia_id", "=", provinciaId]] : [["id", "=", 0]];
            },
            placeholder: this.fePanelM2oStrings.search,
            string: this.fePanelM2oStrings.canton,
            canCreate: false,
            canCreateEdit: false,
            canQuickCreate: false,
            canOpen: false,
            context: {},
        };
    }

    get propsEmisorUbicacionDistritoMany2one() {
        const p = this.state.panelConfig;
        const id = p.l10n_cr_ubicacion_distrito_id;
        const value =
            id && Number(id) > 0
                ? {
                      id,
                      display_name: p.l10n_cr_ubicacion_distrito_id_display_name || String(id),
                  }
                : false;
        return {
            relation: "l10n_cr.ubicacion.distrito",
            value,
            update: (pair) => this._actualizarEmisorUbicacionDistritoMany2one(pair),
            domain: () => {
                const cantonId = p.l10n_cr_ubicacion_canton_id;
                return cantonId ? [["canton_id", "=", cantonId]] : [["id", "=", 0]];
            },
            placeholder: this.fePanelM2oStrings.search,
            string: this.fePanelM2oStrings.distrito,
            canCreate: false,
            canCreateEdit: false,
            canQuickCreate: false,
            canOpen: false,
            context: {},
        };
    }

    get propsEmisorUbicacionBarrioMany2one() {
        const p = this.state.panelConfig;
        const id = p.l10n_cr_barrio_id;
        const value =
            id && Number(id) > 0
                ? {
                      id,
                      display_name: p.l10n_cr_barrio_id_display_name || String(id),
                  }
                : false;
        return {
            relation: "l10n_cr.ubicacion.barrio",
            value,
            update: (pair) => this._actualizarEmisorUbicacionBarrioMany2one(pair),
            domain: () => {
                const distritoId = p.l10n_cr_ubicacion_distrito_id;
                return distritoId ? [["distrito_id", "=", distritoId]] : [["id", "=", 0]];
            },
            placeholder: this.fePanelM2oStrings.search,
            string: this.fePanelM2oStrings.barrio,
            canCreate: false,
            canCreateEdit: false,
            canQuickCreate: false,
            canOpen: false,
            context: {},
        };
    }

    async _sincronizarCodigosXmlUbicacionEmisor() {
        const p = this.state.panelConfig;
        let pr = "1";
        let ca = "01";
        let di = "01";
        let ba = "";
        try {
            if (p.l10n_cr_ubicacion_provincia_id) {
                const r = await this.orm.read("l10n_cr.ubicacion.provincia", [p.l10n_cr_ubicacion_provincia_id], [
                    "codigo",
                ]);
                if (r[0] && r[0].codigo) {
                    pr = String(r[0].codigo).trim() || "1";
                }
            }
            if (p.l10n_cr_ubicacion_canton_id) {
                const r = await this.orm.read("l10n_cr.ubicacion.canton", [p.l10n_cr_ubicacion_canton_id], ["codigo"]);
                if (r[0] && r[0].codigo) {
                    ca = String(r[0].codigo).trim() || "01";
                }
            }
            if (p.l10n_cr_ubicacion_distrito_id) {
                const r = await this.orm.read("l10n_cr.ubicacion.distrito", [p.l10n_cr_ubicacion_distrito_id], [
                    "codigo",
                ]);
                if (r[0] && r[0].codigo) {
                    di = String(r[0].codigo).trim() || "01";
                }
            }
            if (p.l10n_cr_barrio_id) {
                const r = await this.orm.read("l10n_cr.ubicacion.barrio", [p.l10n_cr_barrio_id], ["codigo"]);
                if (r[0] && r[0].codigo) {
                    ba = String(r[0].codigo).trim();
                }
            }
        } catch (e) {
            console.debug("AE360 FE: sync códigos XML ubicación", e);
        }
        p.l10n_cr_provincia = pr;
        p.l10n_cr_canton = ca;
        p.l10n_cr_distrito = di;
        p.l10n_cr_barrio = ba;
    }

    async _actualizarEmisorCiiuMany2one(pair) {
        const p = this.state.panelConfig;
        if (!pair || !pair.id) {
            p.l10n_cr_fe_actividad_id = false;
            p.l10n_cr_fe_actividad_id_display_name = false;
            p.l10n_cr_fe_actividad = "";
            return;
        }
        p.l10n_cr_fe_actividad_id = pair.id;
        p.l10n_cr_fe_actividad_id_display_name = pair.display_name || "";
        const recs = await this.orm.read("l10n_cr.ciiu.correspondencia", [pair.id], ["codigo_ciiu4"]);
        p.l10n_cr_fe_actividad = (recs[0] && recs[0].codigo_ciiu4) || "";
    }

    async _actualizarEmisorUbicacionProvinciaMany2one(pair) {
        const p = this.state.panelConfig;
        if (!pair || !pair.id) {
            p.l10n_cr_ubicacion_provincia_id = false;
            p.l10n_cr_ubicacion_provincia_id_display_name = false;
        } else {
            p.l10n_cr_ubicacion_provincia_id = pair.id;
            p.l10n_cr_ubicacion_provincia_id_display_name = pair.display_name || "";
        }
        p.l10n_cr_ubicacion_canton_id = false;
        p.l10n_cr_ubicacion_canton_id_display_name = false;
        p.l10n_cr_ubicacion_distrito_id = false;
        p.l10n_cr_ubicacion_distrito_id_display_name = false;
        p.l10n_cr_barrio_id = false;
        p.l10n_cr_barrio_id_display_name = false;
        await this._sincronizarCodigosXmlUbicacionEmisor();
    }

    async _actualizarEmisorUbicacionCantonMany2one(pair) {
        const p = this.state.panelConfig;
        if (!pair || !pair.id) {
            p.l10n_cr_ubicacion_canton_id = false;
            p.l10n_cr_ubicacion_canton_id_display_name = false;
        } else {
            p.l10n_cr_ubicacion_canton_id = pair.id;
            p.l10n_cr_ubicacion_canton_id_display_name = pair.display_name || "";
        }
        p.l10n_cr_ubicacion_distrito_id = false;
        p.l10n_cr_ubicacion_distrito_id_display_name = false;
        p.l10n_cr_barrio_id = false;
        p.l10n_cr_barrio_id_display_name = false;
        await this._sincronizarCodigosXmlUbicacionEmisor();
    }

    async _actualizarEmisorUbicacionDistritoMany2one(pair) {
        const p = this.state.panelConfig;
        if (!pair || !pair.id) {
            p.l10n_cr_ubicacion_distrito_id = false;
            p.l10n_cr_ubicacion_distrito_id_display_name = false;
        } else {
            p.l10n_cr_ubicacion_distrito_id = pair.id;
            p.l10n_cr_ubicacion_distrito_id_display_name = pair.display_name || "";
        }
        p.l10n_cr_barrio_id = false;
        p.l10n_cr_barrio_id_display_name = false;
        await this._sincronizarCodigosXmlUbicacionEmisor();
    }

    async _actualizarEmisorUbicacionBarrioMany2one(pair) {
        const p = this.state.panelConfig;
        if (!pair || !pair.id) {
            p.l10n_cr_barrio_id = false;
            p.l10n_cr_barrio_id_display_name = false;
        } else {
            p.l10n_cr_barrio_id = pair.id;
            p.l10n_cr_barrio_id_display_name = pair.display_name || "";
        }
        await this._sincronizarCodigosXmlUbicacionEmisor();
    }

    async sincronizarCatalogoCabysDesdeDashboard() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        if (this.state.sincronizacionCabysEnCurso) {
            return;
        }
        this.state.sincronizacionCabysEnCurso = true;
        try {
            const accion = await this.orm.call("l10n_cr.cabys.catalog", "action_sync_from_source", [[]]);
            if (accion && accion.type) {
                this.action.doAction(accion);
            }
        } catch (error) {
            const mensaje =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                _t("No se pudo sincronizar CABYS.");
            this.notification.add(String(mensaje), { type: "danger" });
        } finally {
            this.state.sincronizacionCabysEnCurso = false;
        }
    }

    /** @returns {Promise<void>} */
    async sincronizarUbicacionesCrDesdeDashboard() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        if (this.state.sincronizacionUbicacionesEnCurso) {
            return;
        }
        this.state.sincronizacionUbicacionesEnCurso = true;
        try {
            const accion = await this.orm.call(
                "l10n_cr.ubicacion.barrio",
                "action_sincronizar_ubicaciones_cr",
                [[]],
            );
            if (accion && accion.type) {
                this.action.doAction(accion);
            }
        } catch (error) {
            const mensaje =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                _t("No se pudo sincronizar ubicaciones.");
            this.notification.add(String(mensaje), { type: "danger" });
        } finally {
            this.state.sincronizacionUbicacionesEnCurso = false;
        }
    }

    abrirAsistenteSincronizacionXsd() {
        this.action.doAction("ae360_fe.action_ae360_fe_sincronizacion_xsd_wizard");
    }

    abrirAsistenteSincronizacionCiiu() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        this.action.doAction("ae360_fe.action_ae360_fe_sincronizacion_ciiu_wizard");
    }

    abrirAsistenteSincronizacionFormaFarmaceutica() {
        this.action.doAction("ae360_fe.action_ae360_fe_sincronizacion_forma_farmaceutica_wizard");
    }

    /** @returns {Promise<void>} */
    async sincronizarXsdHaciendaDesdeDashboard() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        if (this.state.sincronizacionXsdHaciendaEnCurso) {
            return;
        }
        this.state.sincronizacionXsdHaciendaEnCurso = true;
        try {
            const accion = await this.orm.call("ae360.fe.hacienda.sync", "sincronizar_esquemas_xsd_v44", []);
            if (accion && accion.type) {
                this.action.doAction(accion);
            }
        } catch (error) {
            const mensaje =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                _t("No se pudieron descargar los XSD.");
            this.notification.add(String(mensaje), { type: "danger" });
        } finally {
            this.state.sincronizacionXsdHaciendaEnCurso = false;
        }
    }

    /** @returns {Promise<void>} */
    async sincronizarFormasFarmaceuticasDesdeDashboard() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        if (this.state.sincronizacionFormaFarmaEnCurso) {
            return;
        }
        this.state.sincronizacionFormaFarmaEnCurso = true;
        try {
            const accion = await this.orm.call(
                "ae360.fe.hacienda.sync",
                "sincronizar_formas_farmaceuticas_hacienda",
                [],
            );
            if (accion && accion.type) {
                this.action.doAction(accion);
            }
        } catch (error) {
            const mensaje =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                _t("No se pudo sincronizar el catálogo de formas farmacéuticas.");
            this.notification.add(String(mensaje), { type: "danger" });
        } finally {
            this.state.sincronizacionFormaFarmaEnCurso = false;
        }
    }

    abrirRepararVistasCabys() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_reparar_vistas_lista_cabys_wizard");
    }

    abrirSecuenciasFeHacienda() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe.action_ir_sequence_fe_mantenimiento");
    }

    abrirDiariosContabilidad() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("account.action_account_journal_form");
    }

    abrirCompaniasSucursalTerminal() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.irASeccionEmisorFe();
    }

    abrirRecepcion() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe_reception.action_fe_reception");
    }

    abrirSubirXml() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(
                _t("Complete la inicialización de catálogos FE."),
                { type: "warning" },
            );
            return;
        }
        this.action.doAction("ae360_fe_reception.action_fe_upload_xml");
    }

    async reintentarContingencia() {
        if (this.interfazFeCatalogosRestringida()) {
            this.notification.add(_t("Complete la inicialización de catálogos FE."), { type: "warning" });
            return;
        }
        try {
            await this.orm.call("account.move", "action_fe_reintentar_contingencia", []);
            this.notification.add(_t("Reintento de contingencia iniciado."), { type: "success" });
            await this._cargarDatos({ silent: true });
        } catch (e) {
            console.error("AE360 FE Dashboard: error en reintento de contingencia", e);
            this.notification.add(
                _t("No se pudo iniciar el reintento de contingencia."),
                { type: "danger" },
            );
        }
    }

    // ── Filtros de tablas (barra tipo buscador Odoo) ─────────────────────────

    filtroTablaBusqueda(tabla) {
        return this.state.filtrosTablas[tabla]?.busqueda || "";
    }

    filtroTablaActivo(tabla) {
        const f = this.state.filtrosTablas[tabla];
        if (!f) {
            return false;
        }
        return Boolean((f.busqueda || "").trim() || f.estado);
    }

    filtroEstadoEsActivo(tabla, estado) {
        return (this.state.filtrosTablas[tabla]?.estado || "") === estado;
    }

    opcionesFiltroEstadoTabla(tabla) {
        const valores = FILTROS_ESTADO_POR_TABLA[tabla] || [""];
        return valores.map((valor) => ({
            valor,
            etiqueta:
                valor === ""
                    ? _t("Todos")
                    : tabla === "hacienda"
                      ? valor === "OK"
                          ? _t("Operativo")
                          : _t("Con fallas")
                      : this.estadoLabel(valor),
        }));
    }

    alCambiarFiltroTabla(tabla, ev) {
        if (!this.state.filtrosTablas[tabla]) {
            return;
        }
        this.state.filtrosTablas[tabla].busqueda = ev.target.value;
    }

    activarFiltroEstadoTabla(tabla, estado) {
        if (!this.state.filtrosTablas[tabla]) {
            return;
        }
        this.state.filtrosTablas[tabla].estado = estado;
    }

    limpiarFiltroTabla(tabla) {
        if (!this.state.filtrosTablas[tabla]) {
            return;
        }
        this.state.filtrosTablas[tabla].busqueda = "";
        this.state.filtrosTablas[tabla].estado = "";
    }

    _filtrarItemsTabla(items, filtros, camposBusquedaFn, campoEstadoFn) {
        const lista = items || [];
        if (!filtros) {
            return lista;
        }
        const busqueda = (filtros.busqueda || "").trim().toLowerCase();
        const estado = filtros.estado || "";
        return lista.filter((item) => {
            if (estado && campoEstadoFn(item) !== estado) {
                return false;
            }
            if (!busqueda) {
                return true;
            }
            const campos = camposBusquedaFn(item);
            return campos.some((c) => String(c ?? "").toLowerCase().includes(busqueda));
        });
    }

    itemsColaFiltrados() {
        return this._filtrarItemsTabla(
            this.state.estadoColas.items,
            this.state.filtrosTablas.colas,
            (item) => [item.partner, item.name, item.consecutivo, item.clave, item.mensaje],
            (item) => item.estado || "",
        );
    }

    ultimosEnviadosFiltrados() {
        return this._filtrarItemsTabla(
            this.state.ultimosEnviados,
            this.state.filtrosTablas.enviados,
            (item) => [
                item.partner_id?.[1],
                item.name,
                item.l10n_cr_fe_mensaje_hacienda,
                item.l10n_cr_fe_tipo_comprobante,
            ],
            (item) => item.l10n_cr_fe_estado || "",
        );
    }

    ultimosRecibidosFiltrados() {
        return this._filtrarItemsTabla(
            this.state.ultimosRecibidos,
            this.state.filtrosTablas.recibidos,
            (item) => [item.partner_id?.[1], item.name, item.l10n_cr_fe_tipo_comprobante],
            (item) => item.l10n_cr_fe_estado || "",
        );
    }

    erroresFrecuentesFiltrados() {
        return this._filtrarItemsTabla(
            this.state.erroresFrecuentes,
            this.state.filtrosTablas.errores,
            (item) => [item.partner, item.name, item.consecutivo, item.clave, item.mensaje],
            (item) => item.estado || "",
        );
    }

    erroresResumenFiltrados() {
        return this._filtrarItemsTabla(
            this.state.erroresResumen,
            this.state.filtrosTablas.errores_resumen,
            (item) => [item.mensaje, item.estado],
            (item) => item.estado || "",
        );
    }

    entornosHaciendaFiltrados() {
        const items = this.state.estadoHacienda.entornos || [];
        const filtros = this.state.filtrosTablas.hacienda;
        const busqueda = (filtros?.busqueda || "").trim().toLowerCase();
        const estadoFiltro = filtros?.estado || "";
        return items.filter((ent) => {
            if (estadoFiltro === "OK" && ent.estado !== "OK") {
                return false;
            }
            if (estadoFiltro === "ERROR" && ent.estado === "OK") {
                return false;
            }
            if (!busqueda) {
                return true;
            }
            return [ent.nombre, ent.estado, ent.ultima_actualizacion].some((c) =>
                String(c ?? "").toLowerCase().includes(busqueda),
            );
        });
    }

    _conteoFiltradoTabla(tabla) {
        const map = {
            colas: () => this.itemsColaFiltrados().length,
            enviados: () => this.ultimosEnviadosFiltrados().length,
            recibidos: () => this.ultimosRecibidosFiltrados().length,
            errores: () => this.erroresFrecuentesFiltrados().length,
            errores_resumen: () => this.erroresResumenFiltrados().length,
            hacienda: () => this.entornosHaciendaFiltrados().length,
        };
        return map[tabla] ? map[tabla]() : 0;
    }

    mensajeConteoFiltroTabla(tabla, total) {
        if (!this.filtroTablaActivo(tabla)) {
            return "";
        }
        const filtrados = this._conteoFiltradoTabla(tabla);
        if (filtrados === total) {
            return "";
        }
        return _t("%s de %s", filtrados, total);
    }

    mensajeVacioTablaFiltrada(tabla, total, mensajeSinDatos) {
        if (total > 0 && this.filtroTablaActivo(tabla) && this._conteoFiltradoTabla(tabla) === 0) {
            return _t("Ningún registro coincide con los filtros activos.");
        }
        return mensajeSinDatos;
    }

    estadoLabel(estado) {
        return ESTADO_LABELS[estado] || estado;
    }

    estadoClass(estado) {
        return ESTADO_CLASS[estado] || "badge text-bg-secondary";
    }

    formatMonto(amount, currency) {
        if (!currency) {
            return amount.toLocaleString("es-CR");
        }
        return new Intl.NumberFormat("es-CR", {
            style: "currency",
            currency: currency[1] || "CRC",
            minimumFractionDigits: 0,
        }).format(amount);
    }

    formatFecha(fecha) {
        if (!fecha) {
            return "";
        }
        const d = new Date(fecha);
        const ahora = new Date();
        const diff = Math.floor((ahora - d) / 60000);
        if (diff < 1) {
            return "ahora";
        }
        if (diff < 60) {
            return `hace ${diff} min`;
        }
        if (diff < 1440) {
            return `hace ${Math.floor(diff / 60)}h`;
        }
        return d.toLocaleDateString("es-CR");
    }
}

registry.category("actions").add("fe_cr.Dashboard", FEDashboard);
