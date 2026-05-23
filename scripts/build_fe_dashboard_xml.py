#!/usr/bin/env python3
"""Rebuild ae360_fe FEDashboard OWL template from JS/CSS bindings."""
from pathlib import Path

OUT = Path("/opt/odoo/custom_addons/ae360/ae360_fe/static/src/fe_dashboard/fe_dashboard.xml")

# Read transcript fragments when available
RECEPTION_PATCH = Path("/tmp/fe_patch_6a22_6.txt")
COMPROBANTES_PATCH = Path("/tmp/fe_patch_6a22_0.txt")
CONSECUTIVOS_PATCH = Path("/tmp/fe_patch_6a22_5.txt")


def extract_add_block(patch_text: str) -> str:
    """Return concatenated + lines from an ApplyPatch block."""
    lines = []
    for line in patch_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            lines.append(line[1:])
    return "\n".join(lines)


def tab_btn(name, label, icon, extra_if=""):
    cond = f' t-if="{extra_if}"' if extra_if else ""
    return f"""                    <button{cond} type="button" role="tab" class="o_fe_tab_btn"
                            t-att-class="esPestanaActiva('{name}') ? 'o_fe_tab_btn--activa' : ''"
                            t-att-disabled="state.interfazFeCatalogosBloqueada"
                            t-on-click="() => this.activarPestana('{name}')">
                        <i class="fa {icon} me-1"/>{label}
                    </button>"""


def catalog_card(clave, title, icon, hint, sync_method=None):
    sync_btn = ""
    if sync_method:
        sync_btn = f"""
                                        <button t-if="state.puedeSincronizarFuentesExternas" type="button"
                                                class="btn btn-outline-secondary btn-sm"
                                                t-on-click="{sync_method}"
                                                t-att-disabled="state.sincronizacionCabysEnCurso or state.sincronizacionUbicacionesEnCurso or state.sincronizacionCiiuEnCurso or state.sincronizacionXsdHaciendaEnCurso or state.sincronizacionFormaFarmaEnCurso">
                                            <i class="fa fa-download me-1"/>Sincronizar
                                        </button>"""
    return f"""
                        <div class="col-12 col-md-6 col-xl-3">
                            <div class="card border-0 shadow-sm o_fe_tarjeta_acceso" title="{hint}">
                                <div class="card-body d-flex flex-column py-2">
                                    <h6 class="card-title mb-2 d-flex align-items-center gap-2">
                                        <span class="d-flex align-items-center flex-grow-1 min-w-0 text-truncate">
                                            <i class="fa {icon} me-1"/>{title}
                                        </span>
                                    </h6>
                                    <div class="d-flex flex-wrap gap-2 align-self-start">
                                        <button type="button" class="btn btn-primary btn-sm"
                                                t-on-click="() => this.abrirVentanaCatalogoFe('{clave}')">
                                            Abrir
                                        </button>{sync_btn}
                                    </div>
                                </div>
                            </div>
                        </div>"""


reception_block = ""
if RECEPTION_PATCH.exists():
    raw = RECEPTION_PATCH.read_text(encoding="utf-8")
    block = extract_add_block(raw)
    if "PESTAÑA: RECEPTION" not in block and "Reception" in block:
        reception_block = f"""
                <!-- ═══════════════════════════════ PESTAÑA: RECEPTION ══ -->
                <div t-if="state.recepcionInstalado and state.puedeConfiguracionFe" t-att-class="esPestanaActiva('recepcion_auto') ? '' : 'd-none'">
                    <div class="card border-0 shadow-sm o_fe_dashboard_tarjeta_panel_config">
{block}
                    </div>
                </div>"""

comprobantes_block = ""
if COMPROBANTES_PATCH.exists():
    block = extract_add_block(COMPROBANTES_PATCH.read_text(encoding="utf-8"))
    if "PESTAÑA: COMPROBANTES" in block:
        comprobantes_block = "\n" + block + "\n"

consecutivos_block = ""
if CONSECUTIVOS_PATCH.exists():
    block = extract_add_block(CONSECUTIVOS_PATCH.read_text(encoding="utf-8"))
    if "PESTAÑA: CONSECUTIVOS" in block:
        consecutivos_block = "\n" + block + "\n"

catalog_cards = "".join(
    [
        catalog_card("cabys", "Catálogo CABYS", "fa-tags", "CABYS oficial (BCCR / Hacienda).", "sincronizarCatalogoCabysDesdeDashboard"),
        catalog_card("forma_farmaceutica", "Formas farmacéuticas", "fa-medkit", "Catálogo formas farmacéuticas FE.", "sincronizarFormasFarmaceuticasDesdeDashboard"),
        catalog_card("unidad_medida_fe", "Unidades medida FE", "fa-balance-scale", "Unidades Nota 15."),
        catalog_card("tipo_codigo_comercial_fe", "Códigos comerciales", "fa-barcode", "Tipo código comercial Nota 12."),
        catalog_card("tipo_transaccion_fe", "Tipos transacción", "fa-exchange", "Tipos de transacción Nota 22."),
        catalog_card("tipo_documento_otros_cargos_fe", "Otros cargos", "fa-file-text-o", "Tipo documento otros cargos Nota 16."),
        catalog_card("catalogo_codigo_fe", "Códigos catálogo FE", "fa-list", "Códigos Hacienda."),
        catalog_card("catalogo_familia_fe", "Familias catálogo", "fa-sitemap", "Familias de catálogo FE."),
        catalog_card("ciiu", "CIIU correspondencia", "fa-industry", "Correspondencia CIIU ATV.", "sincronizarCorrespondenciaCiiuDesdeDashboard"),
        catalog_card("provincia", "Provincias CR", "fa-map-marker", "Provincias territoriales."),
        catalog_card("canton", "Cantones CR", "fa-map", "Cantones."),
        catalog_card("distrito", "Distritos CR", "fa-map-o", "Distritos."),
        catalog_card("barrio", "Barrios CR", "fa-map-pin", "Barrios."),
        catalog_card("impuesto", "Impuestos", "fa-percent", "Impuestos de venta/compra."),
        catalog_card("producto", "Productos", "fa-cube", "Plantillas de producto."),
        catalog_card("contacto", "Contactos", "fa-address-book", "Partners / contactos."),
    ]
)

xml = f'''<t t-name="ae360_fe.FEDashboard" xml:space="preserve">
        <div class="o_fe_dashboard o_fe_dashboard_raiz o_fe_dashboard_columna container-fluid p-4 d-flex flex-column"
             role="region"
             aria-label="Resumen facturación electrónica"
             t-att-aria-busy="state.loading ? 'true' : 'false'">

            <div t-if="state.interfazFeCatalogosBloqueada"
                 class="alert alert-warning mb-3 o_fe_dashboard_alerta_catalogos" role="alert">
                <div>
                    <strong>Catálogos FE pendientes.</strong>
                    <span class="ms-1" t-esc="state.mensajeBloqueoCatalogosFe"/>
                </div>
                <button type="button" class="btn btn-sm btn-outline-dark"
                        t-on-click="abrirAsistenteInicializacionCatalogos">
                    Inicializar catálogos
                </button>
            </div>

            <section class="o_fe_dashboard_cabecera" aria-label="Filtros y acciones del dashboard">
                <div class="o_fe_dashboard_fila_superior o_fe_dashboard_fila_superior--compacta">
                    <div class="o_fe_dashboard_bloque_titulo">
                        <h2 class="o_fe_dashboard_titulo">Resumen FE</h2>
                        <p class="o_fe_dashboard_subtitulo mb-0 small">
                            KPIs y operación para la fecha —
                            <strong t-esc="etiquetaFechaLegible()"/>
                        </p>
                        <p class="o_fe_dashboard_version mb-0" t-if="state.versionModulo">
                            <t t-esc="etiquetaVersionPie()"/>
                        </p>
                    </div>
                    <div class="o_fe_dashboard_grupo_fecha">
                        <label class="o_fe_dashboard_etiqueta_fecha" for="o_fe_dashboard_input_fecha">Fecha de consulta</label>
                        <input id="o_fe_dashboard_input_fecha" type="date"
                               class="form-control form-control-sm o_fe_dashboard_selector_fecha"
                               t-att-value="state.fechaSeleccion"
                               t-on-change="alCambiarFechaDashboard"/>
                    </div>
                </div>
                <div class="o_fe_dashboard_fila_controles">
                    <div class="o_fe_dashboard_grupo_botones">
                        <button t-if="state.esAdministrador" type="button"
                                class="btn btn-secondary btn-sm o_fe_dashboard_boton_barra"
                                t-on-click="abrirInstaladorComponentes" title="Instalar o actualizar módulos AE360">
                            <i class="fa fa-cubes me-1"/> Instalador
                        </button>
                        <button type="button" class="btn btn-secondary btn-sm o_fe_dashboard_boton_barra"
                                t-on-click="reintentarContingencia"
                                t-att-disabled="state.kpis.contingencia === 0">
                            <i class="fa fa-refresh me-1"/> Reintentar contingencia
                        </button>
                        <button type="button" class="btn btn-secondary btn-sm o_fe_dashboard_boton_barra"
                                t-on-click="abrirReprocesos"
                                t-att-disabled="state.interfazFeCatalogosBloqueada">
                            <i class="fa fa-exclamation-triangle me-1"/> Ver reprocesos
                        </button>
                    </div>
                </div>
            </section>

            <nav t-if="state.mostrarMenuInterno" class="o_fe_dashboard_menu_modulo mb-3"
                 aria-label="Accesos del módulo AE360 FE">
                <span class="o_fe_dashboard_menu_etiqueta">Módulo</span>
                <div class="o_fe_dashboard_menu_lista">
                    <span class="o_fe_dashboard_pill o_fe_dashboard_pill_activo" title="Vista actual" aria-current="page">Panel</span>
                    <button type="button" class="o_fe_dashboard_pill" t-on-click="abrirFacturas"
                            t-att-disabled="state.interfazFeCatalogosBloqueada">Facturas</button>
                    <button type="button" class="o_fe_dashboard_pill" t-on-click="abrirReprocesos"
                            t-att-disabled="state.interfazFeCatalogosBloqueada">Reprocesos</button>
                    <button t-if="state.puedeConfiguracionFe" type="button" class="o_fe_dashboard_pill"
                            t-on-click="irASeccionConfigFe"
                            t-att-disabled="state.interfazFeCatalogosBloqueada">Configuración</button>
                    <button t-if="state.puedeConfiguracionFe" type="button" class="o_fe_dashboard_pill"
                            t-on-click="irASeccionEmisorFe"
                            t-att-disabled="state.interfazFeCatalogosBloqueada">Emisor</button>
                    <button t-if="state.recepcionInstalado and state.puedeConfiguracionFe" type="button"
                            class="o_fe_dashboard_pill" t-on-click="irASeccionRecepcionAuto"
                            t-att-disabled="state.interfazFeCatalogosBloqueada">Reception</button>
                </div>
            </nav>

            <main class="o_fe_dashboard_cuerpo flex-grow-1 w-100 d-flex flex-column o_fe_dashboard_cuerpo_flex">

                <t t-if="state.loading">
                    <div class="d-flex justify-content-center align-items-center py-4 o_fe_dashboard_cargando"
                         role="status" aria-live="polite" aria-busy="true">
                        <div class="spinner-border text-primary" aria-hidden="true"></div>
                        <span class="visually-hidden">Cargando datos…</span>
                    </div>
                </t>

                <t t-if="obtenerDatosListos()">
                    <nav class="o_fe_tabs_bar mb-3" role="tablist" aria-label="Secciones del panel FE">
                        {tab_btn("panel", "Panel", "fa-dashboard")}
                        {tab_btn("errores", "Errores", "fa-exclamation-circle")}
                        {tab_btn("colas", "Colas", "fa-tasks")}
                        {tab_btn("consecutivos", "Consecutivos", "fa-list-ol", "state.puedeConfiguracionFe")}
                        {tab_btn("config_fe", "Configuración", "fa-cog", "state.puedeConfiguracionFe")}
                        {tab_btn("credenciales_fe", "Credenciales", "fa-key", "state.puedeConfiguracionFe")}
                        {tab_btn("emisor_fe", "Emisor", "fa-building", "state.puedeConfiguracionFe")}
                        {tab_btn("recepcion_auto", "Reception", "fa-inbox", "state.recepcionInstalado and state.puedeConfiguracionFe")}
                        {tab_btn("comprobantes", "Comprobantes", "fa-files-o")}
                        {tab_btn("catalogos", "Catálogos", "fa-book", "state.puedeConfiguracionFe")}
                    </nav>

                    <div class="o_fe_dashboard_pestanas_cuerpo">

                <!-- ═══════════════════════════════ PESTAÑA: PANEL ══ -->
                <div t-att-class="esPestanaActiva('panel') ? '' : 'd-none'">
                    <t t-if="state.alertas and state.alertas.length &gt; 0">
                        <div class="row mb-3">
                            <div class="col-12">
                                <t t-foreach="state.alertas" t-as="alerta" t-key="alerta.accion">
                                    <div t-attf-class="alert alert-{{alerta.tipo}} d-flex align-items-center justify-content-between py-2 mb-2">
                                        <span>
                                            <i t-attf-class="fa {{alerta.tipo === 'warning' ? 'fa-exclamation-circle' : 'fa-times-circle'}} me-2"/>
                                            <t t-esc="alerta.mensaje"/>
                                        </span>
                                        <button type="button" class="btn btn-sm btn-outline-primary ms-3"
                                                t-on-click="abrirReprocesos">Ver →</button>
                                    </div>
                                </t>
                            </div>
                        </div>
                    </t>

                    <div class="row g-3 mb-4">
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card o_fe_kpi_enviadas" style="--kpi-color: #60a5fa;">
                                <div class="card-body">
                                    <p class="text-muted small mb-1">Enviadas</p>
                                    <h3 class="mb-0 fw-semibold o_fe_kpi_numero" t-esc="state.kpis.enviadas_hoy"/>
                                </div>
                            </div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card o_fe_kpi_aceptadas" style="--kpi-color: #34d399;">
                                <div class="card-body">
                                    <p class="text-muted small mb-1">Aceptadas</p>
                                    <h3 class="mb-0 fw-semibold o_fe_kpi_numero text-success" t-esc="state.kpis.aceptadas_hoy"/>
                                    <div class="progress mt-1" style="height:4px;">
                                        <div class="progress-bar bg-success"
                                             t-attf-style="width: {{state.kpis.tasa_aceptacion}}%"/>
                                    </div>
                                    <small class="text-muted" t-esc="state.kpis.tasa_aceptacion + '%'"/>
                                </div>
                            </div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card o_fe_kpi_contingencia" style="--kpi-color: #fbbf24;">
                                <div class="card-body">
                                    <p class="text-muted small mb-1">Contingencia</p>
                                    <h3 class="mb-0 fw-semibold o_fe_kpi_numero"
                                        t-attf-class="{{state.kpis.contingencia &gt; 0 ? 'text-warning' : ''}}"
                                        t-esc="state.kpis.contingencia"/>
                                    <small class="text-muted">pendientes reenvío</small>
                                </div>
                            </div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card o_fe_kpi_rechazadas" style="--kpi-color: #f87171;">
                                <div class="card-body">
                                    <p class="text-muted small mb-1">Rechazadas</p>
                                    <h3 class="mb-0 fw-semibold o_fe_kpi_numero"
                                        t-attf-class="{{state.kpis.rechazadas &gt; 0 ? 'text-danger' : ''}}"
                                        t-esc="state.kpis.rechazadas"/>
                                    <small class="text-muted">requieren corrección</small>
                                </div>
                            </div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card o_fe_kpi_procesando" style="--kpi-color: #38bdf8;">
                                <div class="card-body">
                                    <p class="text-muted small mb-1">Procesando</p>
                                    <h3 class="mb-0 fw-semibold o_fe_kpi_numero text-info"
                                        t-esc="state.kpis.pendientes || 0"/>
                                    <small class="text-muted">esperando Hacienda</small>
                                </div>
                            </div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card o_fe_kpi_tasa" style="--kpi-color: #a78bfa;">
                                <div class="card-body">
                                    <p class="text-muted small mb-1">Tasa aceptación</p>
                                    <h3 class="mb-0 fw-semibold o_fe_kpi_numero"
                                        t-esc="state.kpis.tasa_aceptacion + '%'"/>
                                    <small class="text-muted">fecha consulta</small>
                                </div>
                            </div>
                        </div>
                    </div>

                    <div class="card border-0 shadow-sm mb-4" t-if="state.puedeConfiguracionFe">
                        <div class="card-header border-bottom o_fe_dashboard_card_cabecera">
                            <h6 class="mb-0">Estado de servicios Hacienda</h6>
                        </div>
                        <div class="card-body">
                            <t t-if="state.estadoHacienda.texto_aviso">
                                <div class="alert alert-warning py-2 small mb-3" t-esc="state.estadoHacienda.texto_aviso"/>
                            </t>
                            <t t-if="!state.estadoHacienda.entornos or state.estadoHacienda.entornos.length === 0">
                                <p class="text-muted small mb-0">Sin datos de monitoreo aún. Actualice el cron o espere la próxima sonda.</p>
                            </t>
                            <t t-else="">
                                <div class="table-responsive">
                                    <table class="table table-sm table-hover mb-0">
                                        <thead class="o_fe_dashboard_thead">
                                            <tr>
                                                <th>Entorno</th>
                                                <th>Estado</th>
                                                <th>Login ATV</th>
                                                <th>API</th>
                                                <th>Actualización</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <t t-foreach="state.estadoHacienda.entornos" t-as="ent" t-key="ent.clave">
                                                <tr>
                                                    <td t-esc="ent.nombre"/>
                                                    <td>
                                                        <span t-attf-class="badge {{ent.estado === 'OK' ? 'text-bg-success' : 'text-bg-danger'}}"
                                                              t-esc="ent.estado"/>
                                                    </td>
                                                    <td>
                                                        <span t-attf-class="badge {{ent.login_atv and ent.login_atv.ok ? 'text-bg-success' : 'text-bg-secondary'}}">
                                                            <t t-if="ent.login_atv and ent.login_atv.ok">OK</t>
                                                            <t t-else="">—</t>
                                                        </span>
                                                    </td>
                                                    <td>
                                                        <span t-attf-class="badge {{ent.api_comprobantes and ent.api_comprobantes.ok ? 'text-bg-success' : 'text-bg-secondary'}}">
                                                            <t t-if="ent.api_comprobantes and ent.api_comprobantes.ok">OK</t>
                                                            <t t-else="">—</t>
                                                        </span>
                                                    </td>
                                                    <td class="small text-muted" t-esc="ent.ultima_actualizacion"/>
                                                </tr>
                                            </t>
                                        </tbody>
                                    </table>
                                </div>
                            </t>
                        </div>
                    </div>

                    <div class="card border-0 shadow-sm mb-4" t-if="state.puedeConfiguracionFe">
                        <div class="card-body d-flex flex-wrap align-items-center justify-content-between gap-2">
                            <div>
                                <h6 class="mb-1">Prueba de conexión con Hacienda</h6>
                                <p class="small text-muted mb-0">Valida OAuth2, recepción y comprobantes con las credenciales guardadas.</p>
                            </div>
                            <div class="d-flex flex-wrap gap-2">
                                <button type="button" class="btn btn-outline-secondary btn-sm"
                                        t-on-click="() => this.ejecutarPruebaConexionFe({{ abrirModal: true }})">
                                    <i class="fa fa-plug me-1"/>Validar conexión
                                </button>
                                <button type="button" class="btn btn-link btn-sm"
                                        t-if="state.pruebaHaciendaResultado"
                                        t-on-click="abrirModalPruebaConexionResultado">
                                    Ver detalle completo
                                </button>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- ════════════════════════════════ PESTAÑA: ERRORES ══ -->
                <div t-att-class="esPestanaActiva('errores') ? '' : 'd-none'">
                    <div class="card border-0 shadow-sm mb-4">
                        <div class="card-header border-bottom o_fe_dashboard_card_cabecera">
                            <h6 class="mb-0">Resumen de errores (últimos 7 días)</h6>
                        </div>
                        <div class="card-body p-0">
                            <table class="table table-sm table-hover mb-0">
                                <thead class="o_fe_dashboard_thead">
                                    <tr>
                                        <th class="text-end">Cant.</th>
                                        <th>Estado</th>
                                        <th>Mensaje</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <t t-if="!state.erroresResumen or state.erroresResumen.length === 0">
                                        <tr><td colspan="3" class="text-center text-muted py-3">Sin errores recientes.</td></tr>
                                    </t>
                                    <t t-foreach="state.erroresResumen" t-as="res" t-key="res_index">
                                        <tr>
                                            <td class="text-end fw-medium" t-esc="res.cantidad"/>
                                            <td><span t-att-class="estadoClass(res.estado)" t-esc="estadoLabel(res.estado)"/></td>
                                            <td class="small" t-esc="res.mensaje"/>
                                        </tr>
                                    </t>
                                </tbody>
                            </table>
                        </div>
                    </div>
                    <div class="card border-0 shadow-sm o_fe_dashboard_tarjeta_tabla">
                        <div class="card-header border-bottom o_fe_dashboard_card_cabecera">
                            <h6 class="mb-0">Últimos documentos con error (25)</h6>
                        </div>
                        <div class="card-body p-0">
                            <table class="table table-hover table-sm mb-0">
                                <thead class="o_fe_dashboard_thead">
                                    <tr>
                                        <th>Documento</th>
                                        <th>Receptor</th>
                                        <th>Estado</th>
                                        <th>Mensaje</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <t t-if="!state.erroresFrecuentes or state.erroresFrecuentes.length === 0">
                                        <tr><td colspan="4" class="text-center text-muted py-4">No hay errores para mostrar.</td></tr>
                                    </t>
                                    <t t-foreach="state.erroresFrecuentes" t-as="err" t-key="err_index">
                                        <tr>
                                            <td t-esc="err.name"/>
                                            <td t-esc="err.partner"/>
                                            <td><span t-att-class="estadoClass(err.estado)" t-esc="estadoLabel(err.estado)"/></td>
                                            <td class="small text-muted" t-esc="err.mensaje"/>
                                        </tr>
                                    </t>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>

                <!-- ════════════════════════════════ PESTAÑA: COLAS ══ -->
                <div t-att-class="esPestanaActiva('colas') ? '' : 'd-none'">
                    <div class="row g-3 mb-4">
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card"><div class="card-body">
                                <p class="text-muted small mb-1">Pendiente</p>
                                <h3 class="mb-0" t-esc="state.estadoColas.pendiente"/>
                            </div></div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card"><div class="card-body">
                                <p class="text-muted small mb-1">En cola</p>
                                <h3 class="mb-0" t-esc="state.estadoColas.en_cola"/>
                            </div></div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card"><div class="card-body">
                                <p class="text-muted small mb-1">Enviado</p>
                                <h3 class="mb-0" t-esc="state.estadoColas.enviado"/>
                            </div></div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card"><div class="card-body">
                                <p class="text-muted small mb-1">Procesando</p>
                                <h3 class="mb-0" t-esc="state.estadoColas.procesando"/>
                            </div></div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card"><div class="card-body">
                                <p class="text-muted small mb-1">Contingencia</p>
                                <h3 class="mb-0" t-esc="state.estadoColas.contingencia"/>
                            </div></div>
                        </div>
                        <div class="col-6 col-md-4 col-xl-2">
                            <div class="card h-100 o_fe_kpi_card"><div class="card-body">
                                <p class="text-muted small mb-1">Error</p>
                                <h3 class="mb-0" t-esc="state.estadoColas.error"/>
                            </div></div>
                        </div>
                    </div>
                    <div class="card border-0 shadow-sm o_fe_dashboard_tarjeta_tabla">
                        <div class="card-header border-bottom o_fe_dashboard_card_cabecera">
                            <h6 class="mb-0">Documentos en cola / procesamiento</h6>
                        </div>
                        <div class="card-body p-0">
                            <table class="table table-hover table-sm mb-0">
                                <thead class="o_fe_dashboard_thead">
                                    <tr>
                                        <th>Documento</th>
                                        <th>Receptor</th>
                                        <th>Estado</th>
                                        <th class="text-end">Monto</th>
                                        <th>Fecha</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <t t-if="!state.estadoColas.items or state.estadoColas.items.length === 0">
                                        <tr><td colspan="5" class="text-center text-muted py-4">No hay documentos en cola.</td></tr>
                                    </t>
                                    <t t-foreach="state.estadoColas.items" t-as="item" t-key="item_index">
                                        <tr>
                                            <td t-esc="item.name"/>
                                            <td t-esc="item.partner"/>
                                            <td><span t-att-class="estadoClass(item.estado)" t-esc="estadoLabel(item.estado)"/></td>
                                            <td class="text-end" t-esc="item.monto"/>
                                            <td class="small text-muted" t-esc="item.fecha"/>
                                        </tr>
                                    </t>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>

{consecutivos_block}

                <!-- ═══════════════════════════════ PESTAÑA: CONFIGURACIÓN ══ -->
                <div t-if="state.puedeConfiguracionFe" t-att-class="esPestanaActiva('config_fe') ? '' : 'd-none'">
                    <div class="card border-0 shadow-sm o_fe_dashboard_tarjeta_panel_config">
                        <div class="card-header border-bottom py-3">
                            <h5 class="mb-1"><i class="fa fa-cog me-2"/>Configuración FE</h5>
                            <p class="small text-muted mb-0">Habilitación, ambiente y URLs de sincronización de catálogos (administrador).</p>
                        </div>
                        <div class="card-body">
                            <t t-if="!state.panelConfigCargado">
                                <div class="d-flex align-items-center gap-2 text-muted">
                                    <div class="spinner-border spinner-border-sm" role="status"/>
                                    <span>Cargando…</span>
                                </div>
                            </t>
                            <t t-else="">
                                <div class="o_fe_dashboard_emisor_grid mb-3">
                                    <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--check">
                                        <div class="form-check form-switch">
                                            <input id="fe_cfg_habilitado" class="form-check-input" type="checkbox"
                                                   t-att-checked="state.panelConfig.l10n_cr_fe_habilitado"
                                                   t-on-change="alCambiarPanelHabilitado"/>
                                            <label class="form-check-label" for="fe_cfg_habilitado">Facturación electrónica habilitada</label>
                                        </div>
                                    </div>
                                    <div class="o_fe_dashboard_form_campo">
                                        <label class="form-label small mb-1" for="fe_cfg_ambiente">Ambiente Hacienda</label>
                                        <select id="fe_cfg_ambiente" class="form-select form-select-sm o_fe_dashboard_select_ambiente"
                                                t-att-value="state.panelConfig.l10n_cr_fe_ambiente"
                                                t-on-change="alCambiarPanelAmbiente">
                                            <option value="staging">Pruebas (sandbox)</option>
                                            <option value="produccion">Producción</option>
                                        </select>
                                    </div>
                                </div>
                                <t t-if="state.panelConfig.muestra_catalogos_admin">
                                    <h6 class="o_fe_seccion_titulo mb-3">Catálogos globales (administrador)</h6>
                                    <div class="o_fe_dashboard_grid_catalogos_admin_inner">
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--ancho">
                                            <label class="form-label small mb-1" for="fe_cfg_url_cabys">URL catálogo CABYS</label>
                                            <input id="fe_cfg_url_cabys" type="url" class="form-control form-control-sm o_fe_dashboard_input_url"
                                                   t-att-value="state.panelConfig.ae360_fe_cabys_source_url"
                                                   t-on-input="alCambiarPanelUrlCabys"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--ancho">
                                            <label class="form-label small mb-1" for="fe_cfg_url_ubic">URL codificación ubicaciones CR</label>
                                            <input id="fe_cfg_url_ubic" type="url" class="form-control form-control-sm o_fe_dashboard_input_url"
                                                   t-att-value="state.panelConfig.ae360_fe_ubicacion_cr_codificacion_url"
                                                   t-on-input="alCambiarPanelUrlUbicacion"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--ancho">
                                            <label class="form-label small mb-1" for="fe_cfg_url_ciiu">URL correspondencia CIIU</label>
                                            <input id="fe_cfg_url_ciiu" type="url" class="form-control form-control-sm o_fe_dashboard_input_url"
                                                   t-att-value="state.panelConfig.ae360_fe_ciiu_correspondencia_url"
                                                   t-on-input="alCambiarPanelUrlCiiu"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" for="fe_cfg_timeout_ubic">Timeout sync ubicaciones (s)</label>
                                            <input id="fe_cfg_timeout_ubic" type="number" min="30" class="form-control form-control-sm"
                                                   t-att-value="state.panelConfig.ae360_fe_ubicacion_cr_sync_timeout"
                                                   t-on-change="alCambiarPanelTimeoutUbicacion"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--check">
                                            <div class="form-check">
                                                <input id="fe_cfg_sync_ubic" class="form-check-input" type="checkbox"
                                                       t-att-checked="state.panelConfig.ae360_fe_ubicacion_cr_sync_enabled"
                                                       t-on-change="alCambiarPanelSyncUbicacion"/>
                                                <label class="form-check-label small" for="fe_cfg_sync_ubic">Sincronización automática ubicaciones CR</label>
                                            </div>
                                        </div>
                                    </div>
                                    <div class="d-flex flex-wrap gap-2 mt-3">
                                        <button type="button" class="btn btn-outline-secondary btn-sm"
                                                t-on-click="abrirAsistenteSincronizacionXsd">
                                            <i class="fa fa-code me-1"/>Sincronizar XSD Hacienda
                                        </button>
                                        <button type="button" class="btn btn-outline-secondary btn-sm"
                                                t-on-click="abrirAsistenteSincronizacionCiiu">Asistente CIIU</button>
                                        <button type="button" class="btn btn-outline-secondary btn-sm"
                                                t-on-click="abrirAsistenteSincronizacionFormaFarmaceutica">Formas farmacéuticas</button>
                                        <button type="button" class="btn btn-outline-secondary btn-sm"
                                                t-on-click="abrirRepararVistasCabys">Reparar vistas CABYS</button>
                                    </div>
                                </t>
                                <div class="d-flex flex-wrap gap-2 mt-4 pt-3 border-top">
                                    <button type="button" class="btn btn-primary btn-sm"
                                            t-on-click="guardarPanelConfig"
                                            t-att-disabled="state.panelConfigGuardando">
                                        <t t-if="state.panelConfigGuardando">Guardando…</t>
                                        <t t-else="">Guardar configuración</t>
                                    </button>
                                </div>
                            </t>
                        </div>
                    </div>
                </div>

                <!-- ═══════════════════════════════ PESTAÑA: CREDENCIALES ══ -->
                <div t-if="state.puedeConfiguracionFe" t-att-class="esPestanaActiva('credenciales_fe') ? '' : 'd-none'">
                    <div class="card border-0 shadow-sm o_fe_dashboard_tarjeta_panel_config">
                        <div class="card-header border-bottom py-3">
                            <h5 class="mb-1"><i class="fa fa-key me-2"/>Credenciales ATV</h5>
                            <p class="small text-muted mb-0">Usuario, contraseña y cookie WAF para la compañía activa.</p>
                        </div>
                        <div class="card-body">
                            <t t-if="!state.panelConfigCargado">
                                <div class="spinner-border spinner-border-sm" role="status"/>
                            </t>
                            <t t-else="">
                                <div class="o_fe_dashboard_emisor_grid">
                                    <div class="o_fe_dashboard_form_campo">
                                        <label class="form-label small mb-1" for="fe_cred_usuario">Usuario ATV</label>
                                        <input id="fe_cred_usuario" type="text" class="form-control form-control-sm"
                                               t-att-value="state.panelConfig.l10n_cr_fe_usuario_atv"
                                               t-on-input="alCambiarPanelUsuarioAtv"/>
                                    </div>
                                    <div class="o_fe_dashboard_form_campo" t-if="state.esAdministrador or state.panelConfig.muestra_contrasena_atv_en_panel">
                                        <label class="form-label small mb-1" for="fe_cred_pass">Contraseña ATV</label>
                                        <input id="fe_cred_pass" type="password" autocomplete="new-password"
                                               class="form-control form-control-sm"
                                               t-att-value="state.panelConfig.l10n_cr_fe_contrasena_atv"
                                               t-on-input="alCambiarPanelContrasenaAtv"/>
                                        <div class="form-text" t-if="state.panelConfig.hay_contrasena_atv_guardada and !state.panelConfig.l10n_cr_fe_contrasena_atv">
                                            Hay contraseña guardada (no se muestra).
                                        </div>
                                    </div>
                                    <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--ancho" t-if="state.esAdministrador">
                                        <label class="form-label small mb-1" for="fe_cred_waf">Cookie WAF (encabezado completo)</label>
                                        <textarea id="fe_cred_waf" rows="3" class="form-control form-control-sm font-monospace"
                                                  t-att-value="state.panelConfig.l10n_cr_fe_waf_cookie"
                                                  t-on-input="alCambiarPanelWafCookie"/>
                                        <div class="form-text" t-if="state.panelConfig.hay_cookie_waf_guardada">Cookie WAF guardada en servidor.</div>
                                    </div>
                                </div>
                                <div class="d-flex flex-wrap gap-2 mt-3 pt-2 border-top">
                                    <button type="button" class="btn btn-primary btn-sm"
                                            t-on-click="guardarPanelCredenciales"
                                            t-att-disabled="state.panelConfigGuardando">
                                        <t t-if="state.panelConfigGuardando">Guardando…</t>
                                        <t t-else="">Guardar credenciales</t>
                                    </button>
                                    <button type="button" class="btn btn-outline-secondary btn-sm"
                                            t-on-click="() => this.ejecutarPruebaConexionFe({{ abrirModal: true }})">
                                        <i class="fa fa-plug me-1"/>Probar conexión
                                    </button>
                                </div>
                            </t>
                        </div>
                    </div>
                </div>

                <!-- ═══════════════════════════════ PESTAÑA: EMISOR ══ -->
                <div t-if="state.puedeConfiguracionFe" t-att-class="esPestanaActiva('emisor_fe') ? '' : 'd-none'">
                    <div class="card border-0 shadow-sm o_fe_dashboard_tarjeta_panel_config">
                        <div class="card-header border-bottom py-3">
                            <h5 class="mb-1"><i class="fa fa-building me-2"/>Emisor (compañía activa)</h5>
                            <p class="small text-muted mb-0">País, datos fiscales, ubicación, certificado .p12 y parámetros de conexión.</p>
                        </div>
                        <div class="card-body">
                            <t t-if="!state.panelConfigCargado">
                                <div class="d-flex align-items-center gap-2 text-muted">
                                    <div class="spinner-border spinner-border-sm" role="status"/>
                                    <span>Cargando…</span>
                                </div>
                            </t>
                            <t t-else="">
                                <div class="o_fe_dashboard_seccion_form">
                                    <h6 class="o_fe_dashboard_seccion_titulo">Identificación y país</h6>
                                    <div class="o_fe_dashboard_emisor_grid">
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" for="fe_emisor_pais">País</label>
                                            <select id="fe_emisor_pais" class="form-select form-select-sm" t-on-change="alCambiarEmisorPais">
                                                <option value="">—</option>
                                                <t t-foreach="state.panelConfig.lista_paises" t-as="pais" t-key="pais.id">
                                                    <option t-att-value="pais.id" t-esc="pais.name"
                                                            t-att-selected="state.panelConfig.country_id === pais.id"/>
                                                </t>
                                            </select>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" for="fe_emisor_tipo_ced">Tipo de cédula</label>
                                            <select id="fe_emisor_tipo_ced" class="form-select form-select-sm"
                                                    t-att-value="state.panelConfig.l10n_cr_fe_cedula_tipo"
                                                    t-on-change="alCambiarEmisorCedulaTipo">
                                                <t t-foreach="state.panelConfig.lista_tipo_identificacion_cr" t-as="tipo" t-key="tipo.codigo">
                                                    <option t-att-value="tipo.codigo" t-esc="tipo.etiqueta"/>
                                                </t>
                                            </select>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" for="fe_emisor_vat">NIF / cédula</label>
                                            <input id="fe_emisor_vat" type="text" class="form-control form-control-sm"
                                                   t-att-value="state.panelConfig.vat" t-on-input="alCambiarEmisorVat"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--ciiu">
                                            <label class="form-label small mb-1" t-esc="fePanelM2oStrings.ciiu"/>
                                            <div class="o_fe_dashboard_m2o">
                                                <Many2One t-props="propsEmisorCiiuMany2one"/>
                                            </div>
                                            <div class="form-text" t-if="state.panelConfig.l10n_cr_fe_actividad">
                                                <span t-esc="fePanelM2oStrings.feCode"/> <t t-esc="state.panelConfig.l10n_cr_fe_actividad"/>
                                            </div>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--numero">
                                            <label class="form-label small mb-1" for="fe_emisor_suc">Sucursal</label>
                                            <input id="fe_emisor_suc" type="number" min="0" class="form-control form-control-sm"
                                                   t-att-value="state.panelConfig.l10n_cr_fe_sucursal"
                                                   t-on-change="alCambiarEmisorSucursal"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--numero">
                                            <label class="form-label small mb-1" for="fe_emisor_term">Terminal</label>
                                            <input id="fe_emisor_term" type="number" min="0" class="form-control form-control-sm"
                                                   t-att-value="state.panelConfig.l10n_cr_fe_terminal"
                                                   t-on-change="alCambiarEmisorTerminal"/>
                                        </div>
                                    </div>
                                </div>
                                <div class="o_fe_dashboard_seccion_form">
                                    <h6 class="o_fe_dashboard_seccion_titulo">Ubicación (catálogo Hacienda)</h6>
                                    <div class="o_fe_dashboard_emisor_grid">
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" t-esc="fePanelM2oStrings.provincia"/>
                                            <div class="o_fe_dashboard_m2o"><Many2One t-props="propsEmisorUbicacionProvinciaMany2one"/></div>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" t-esc="fePanelM2oStrings.canton"/>
                                            <div class="o_fe_dashboard_m2o"><Many2One t-props="propsEmisorUbicacionCantonMany2one"/></div>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" t-esc="fePanelM2oStrings.distrito"/>
                                            <div class="o_fe_dashboard_m2o"><Many2One t-props="propsEmisorUbicacionDistritoMany2one"/></div>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo">
                                            <label class="form-label small mb-1" t-esc="fePanelM2oStrings.barrio"/>
                                            <div class="o_fe_dashboard_m2o"><Many2One t-props="propsEmisorUbicacionBarrioMany2one"/></div>
                                        </div>
                                    </div>
                                    <p class="form-text small text-muted mb-0 mt-2">
                                        Códigos XML: provincia <t t-esc="state.panelConfig.l10n_cr_provincia"/> ·
                                        cantón <t t-esc="state.panelConfig.l10n_cr_canton"/> ·
                                        distrito <t t-esc="state.panelConfig.l10n_cr_distrito"/> ·
                                        barrio <t t-esc="state.panelConfig.l10n_cr_barrio or '—'"/>
                                    </p>
                                </div>
                                <div class="o_fe_dashboard_seccion_form">
                                    <h6 class="o_fe_dashboard_seccion_titulo">Conexión</h6>
                                    <div class="o_fe_dashboard_emisor_grid o_fe_dashboard_emisor_grid--conexion">
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--numero">
                                            <label class="form-label small mb-1">Timeout (seg)</label>
                                            <input type="number" min="1" class="form-control form-control-sm"
                                                   t-att-value="state.panelConfig.l10n_cr_fe_timeout"
                                                   t-on-change="alCambiarEmisorTimeout"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--numero">
                                            <label class="form-label small mb-1">Reintentos</label>
                                            <input type="number" min="0" class="form-control form-control-sm"
                                                   t-att-value="state.panelConfig.l10n_cr_fe_max_reintentos"
                                                   t-on-change="alCambiarEmisorReintentos"/>
                                        </div>
                                        <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--check">
                                            <div class="form-check">
                                                <input id="fe_emisor_xsd" class="form-check-input" type="checkbox"
                                                       t-att-checked="state.panelConfig.l10n_cr_fe_validar_xml_xsd"
                                                       t-on-change="alCambiarEmisorValidarXsd"/>
                                                <label class="form-check-label small" for="fe_emisor_xsd">Validar XML contra XSD v4.4</label>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                                <t t-if="state.esAdministrador">
                                    <div class="o_fe_dashboard_seccion_form">
                                        <h6 class="o_fe_dashboard_seccion_titulo">Certificado digital (.p12)</h6>
                                        <div class="o_fe_dashboard_emisor_grid">
                                            <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--ancho">
                                                <label class="form-label small mb-1">Archivo .p12</label>
                                                <input type="file" accept=".p12,.pfx" class="form-control form-control-sm"
                                                       t-on-change="alSeleccionarCertificadoP12"/>
                                                <p class="form-text small mb-0" t-att-class="claseTextoArchivoP12EnServidor()"
                                                   t-esc="etiquetaArchivoP12EnServidor()"/>
                                            </div>
                                            <div class="o_fe_dashboard_form_campo">
                                                <label class="form-label small mb-1">Nombre referencia</label>
                                                <input type="text" class="form-control form-control-sm"
                                                       t-att-value="state.panelConfig.l10n_cr_fe_certificado_fname"
                                                       t-on-input="alCambiarEmisorNombreCert"/>
                                            </div>
                                            <div class="o_fe_dashboard_form_campo">
                                                <label class="form-label small mb-1">PIN del certificado</label>
                                                <input type="password" autocomplete="off" class="form-control form-control-sm"
                                                       t-att-value="state.panelConfig.l10n_cr_fe_pin_certificado"
                                                       t-on-input="alCambiarEmisorPinCert"/>
                                                <p class="form-text small mb-0"
                                                   t-esc="state.panelConfig.hay_pin_certificado_guardada ? feCertPinUi.hintSaved : feCertPinUi.hintNoPin"/>
                                            </div>
                                            <div class="o_fe_dashboard_form_campo o_fe_dashboard_form_campo--check">
                                                <div class="form-check">
                                                    <input id="fe_emisor_limpiar_cert" class="form-check-input" type="checkbox"
                                                           t-att-checked="state.panelConfig.l10n_cr_fe_certificado_limpiar"
                                                           t-on-change="alCambiarEmisorLimpiarCert"/>
                                                    <label class="form-check-label small" for="fe_emisor_limpiar_cert">Quitar certificado al guardar</label>
                                                </div>
                                            </div>
                                        </div>
                                        <t t-if="state.ultimaInspeccionCertificadoDatos">
                                            <div t-attf-class="alert py-2 small mb-0 mt-2 {{state.ultimaInspeccionCertificadoDatos.ok ? 'alert-success' : 'alert-danger'}}"
                                                 t-esc="state.ultimaInspeccionCertificadoDatos.mensaje or state.ultimaInspeccionCertificadoDatos.asunto"/>
                                        </t>
                                        <div class="d-flex flex-wrap gap-2 mt-2">
                                            <button type="button" class="btn btn-outline-secondary btn-sm"
                                                    t-att-disabled="state.procesandoInspeccionCertificado"
                                                    t-on-click="() => this.validarCertificadoP12Panel()">
                                                <t t-if="state.procesandoInspeccionCertificado">Validando…</t>
                                                <t t-else="">Validar certificado</t>
                                            </button>
                                        </div>
                                    </div>
                                </t>
                                <div class="d-flex flex-wrap gap-2 mt-4 pt-3 border-top">
                                    <button type="button" class="btn btn-primary btn-sm"
                                            t-on-click="guardarPanelEmisor"
                                            t-att-disabled="state.panelConfigGuardando">
                                        <t t-if="state.panelConfigGuardando">Guardando…</t>
                                        <t t-else="">Guardar emisor</t>
                                    </button>
                                </div>
                            </t>
                        </div>
                    </div>
                </div>

{reception_block}

{comprobantes_block}

                <!-- ═══════════════════════════════ PESTAÑA: CATÁLOGOS ══ -->
                <div t-if="state.puedeConfiguracionFe" t-att-class="esPestanaActiva('catalogos') ? 'o_fe_catalogos_tab' : 'd-none'">
                    <h6 class="o_fe_seccion_titulo mb-3">Catálogos y mantenimiento</h6>
                    <div class="row g-3 mb-4 align-items-start">
{catalog_cards}
                        <div class="col-12 col-md-6 col-xl-3">
                            <div class="card border-0 shadow-sm o_fe_tarjeta_acceso">
                                <div class="card-body d-flex flex-column py-2">
                                    <h6 class="card-title mb-2"><i class="fa fa-wrench me-1"/>Reparar vistas CABYS</h6>
                                    <button type="button" class="btn btn-primary btn-sm align-self-start"
                                            t-on-click="abrirRepararVistasCabys">Ejecutar</button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                    </div><!-- /.o_fe_dashboard_pestanas_cuerpo -->

                <!-- Modal: resultado prueba conexión -->
                <t t-if="state.modalPruebaConexionVisible and state.pruebaHaciendaResultado">
                    <t t-set="prueba" t-value="state.pruebaHaciendaResultado"/>
                    <div class="modal fade show d-block o_fe_prueba_conexion_modal" tabindex="-1" role="dialog"
                         aria-modal="true" aria-labelledby="fe_prueba_conexion_modal_title">
                        <div class="modal-backdrop fade show" t-on-click="cerrarModalPruebaConexion"/>
                        <div class="modal-dialog modal-lg modal-dialog-scrollable">
                            <div class="modal-content">
                                <div class="modal-header">
                                    <h5 class="modal-title" id="fe_prueba_conexion_modal_title"
                                        t-esc="tituloModalPruebaConexionHacienda()"/>
                                    <button type="button" class="btn-close" t-att-aria-label="etiquetaModalCerrar()"
                                            t-on-click="cerrarModalPruebaConexion"/>
                                </div>
                                <div class="modal-body o_fe_prueba_conexion_cuerpo">
                                    <div t-att-class="'alert mb-3 ' + claseAlertaPruebaConexion(prueba)" role="status">
                                        <p class="mb-0 fw-semibold" t-esc="resumenTextoPruebaHacienda(prueba)"/>
                                        <p class="mb-0 mt-2 small" t-if="hintTextoPruebaHacienda(prueba)"
                                           t-esc="hintTextoPruebaHacienda(prueba)"/>
                                    </div>
                                    <dl class="row g-2 mb-3 o_fe_prueba_conexion_resumen small">
                                        <dt class="col-sm-4 col-md-3 mb-0" t-esc="etiquetaModalPruebaAmbiente()"/>
                                        <dd class="col-sm-8 col-md-9 mb-0" t-esc="etiquetaAmbienteHacienda(prueba.ambiente)"/>
                                        <dt class="col-sm-4 col-md-3 mb-0" t-esc="etiquetaModalPruebaTokenOAuth()"/>
                                        <dd class="col-sm-8 col-md-9 mb-0" t-esc="etiquetaSiNo(prueba.oauth_token_ok)"/>
                                        <t t-if="prueba.bloqueo_red">
                                            <dt class="col-sm-4 col-md-3 mb-0" t-esc="etiquetaModalPruebaBloqueoWaf()"/>
                                            <dd class="col-sm-8 col-md-9 mb-0 text-warning" t-esc="etiquetaModalPruebaBloqueoWafSospechado()"/>
                                        </t>
                                    </dl>
                                    <h6 class="small text-uppercase text-muted mb-2" t-esc="etiquetaModalPasosPrueba()"/>
                                    <div class="table-responsive">
                                        <table class="table table-sm table-bordered align-middle mb-0 o_fe_prueba_conexion_tabla">
                                            <thead>
                                                <tr>
                                                    <th scope="col" class="text-center" style="width:2.5rem">#</th>
                                                    <th scope="col" t-esc="etiquetaModalColumnaPaso()"/>
                                                    <th scope="col" class="text-center" style="width:4.5rem">HTTP</th>
                                                    <th scope="col" class="text-center" style="width:5.5rem" t-esc="etiquetaModalColumnaEstado()"/>
                                                    <th scope="col" t-esc="etiquetaModalColumnaDetalle()"/>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                <t t-foreach="prueba.pasos || []" t-as="paso" t-key="paso_index">
                                                    <tr>
                                                        <td class="text-center text-muted" t-esc="paso_index + 1"/>
                                                        <td t-esc="tituloPasoPruebaHacienda(paso.key)"/>
                                                        <td class="text-center font-monospace" t-esc="paso.http ?? '—'"/>
                                                        <td class="text-center">
                                                            <span class="badge" t-att-class="claseBadgeEstadoPasoPrueba(paso.exito)"
                                                                  t-esc="etiquetaEstadoPasoPrueba(paso.exito)"/>
                                                        </td>
                                                        <td class="small">
                                                            <span t-esc="detallePasoPruebaHacienda(paso)"/>
                                                            <t t-if="paso.bloqueo_red">
                                                                <span class="d-block text-warning mt-1" t-esc="textoModalBloqueoRedHtml()"/>
                                                            </t>
                                                            <t t-if="paso.html_waf">
                                                                <button type="button" class="btn btn-link btn-sm p-0 mt-1"
                                                                        t-on-click="() => this.abrirModalHtmlWafDesdePaso(paso)"
                                                                        t-esc="etiquetaModalVerHtmlWaf()"/>
                                                            </t>
                                                        </td>
                                                    </tr>
                                                </t>
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                                <div class="modal-footer">
                                    <button t-if="state.pruebaHaciendaWafHtml.length" type="button"
                                            class="btn btn-outline-warning btn-sm"
                                            t-on-click="() => this.abrirModalHtmlWafPrueba(0)"
                                            t-esc="etiquetaModalVerHtmlWaf()"/>
                                    <button type="button" class="btn btn-secondary btn-sm"
                                            t-on-click="cerrarModalPruebaConexion"
                                            t-esc="etiquetaModalCerrar()"/>
                                </div>
                            </div>
                        </div>
                    </div>
                </t>

                <!-- Modal: HTML WAF -->
                <t t-if="state.modalHtmlWafVisible and state.pruebaHaciendaWafHtml.length">
                    <t t-set="pasoWaf" t-value="pasoHtmlWafActual()"/>
                    <div class="modal fade show d-block o_fe_waf_html_modal" tabindex="-1" role="dialog" aria-modal="true">
                        <div class="modal-backdrop fade show" t-on-click="cerrarModalHtmlWafPrueba"/>
                        <div class="modal-dialog modal-xl modal-dialog-scrollable">
                            <div class="modal-content">
                                <div class="modal-header">
                                    <h5 class="modal-title">HTML WAF — prueba de conexión</h5>
                                    <button type="button" class="btn-close" aria-label="Cerrar"
                                            t-on-click="cerrarModalHtmlWafPrueba"/>
                                </div>
                                <div class="modal-body">
                                    <div class="d-flex flex-wrap gap-2 align-items-center mb-3">
                                        <label class="small mb-0">Paso</label>
                                        <select class="form-select form-select-sm" style="max-width:28rem;"
                                                t-att-value="state.pruebaHaciendaWafIndice"
                                                t-on-change="alCambiarPasoHtmlWaf">
                                            <t t-foreach="state.pruebaHaciendaWafHtml" t-as="pw" t-key="pw_index">
                                                <option t-att-value="pw_index"
                                                        t-esc="etiquetaOpcionPasoWaf(pw, pw_index)"/>
                                            </t>
                                        </select>
                                        <div class="btn-group btn-group-sm">
                                            <button type="button" class="btn btn-outline-secondary"
                                                    t-att-class="state.pruebaHaciendaVistaHtmlModo === 'preview' ? 'active' : ''"
                                                    t-on-click="() => this.alternarVistaHtmlWaf('preview')">Vista previa</button>
                                            <button type="button" class="btn btn-outline-secondary"
                                                    t-att-class="state.pruebaHaciendaVistaHtmlModo === 'source' ? 'active' : ''"
                                                    t-on-click="() => this.alternarVistaHtmlWaf('source')">Fuente</button>
                                        </div>
                                    </div>
                                    <t t-if="state.pruebaHaciendaVistaHtmlModo === 'source'">
                                        <pre class="o_fe_waf_html_pre border rounded p-2" t-esc="pasoWaf and pasoWaf.html"/>
                                    </t>
                                    <t t-else="">
                                        <iframe class="o_fe_waf_html_iframe w-100 border rounded"
                                                t-att-srcdoc="pasoWaf and pasoWaf.html"
                                                sandbox=""/>
                                    </t>
                                </div>
                                <div class="modal-footer">
                                    <button type="button" class="btn btn-secondary btn-sm"
                                            t-on-click="cerrarModalHtmlWafPrueba">Cerrar</button>
                                </div>
                            </div>
                        </div>
                    </div>
                </t>

                </t>
            </main>

            <footer class="o_fe_dashboard_pie" role="contentinfo">
                <p class="o_fe_dashboard_pie_texto mb-0" t-esc="etiquetaVersionPie()"/>
            </footer>
        </div>
    </t>
'''

OUT.write_text(xml, encoding="utf-8")
lines = xml.count("\n") + 1
print(f"Wrote {OUT} ({lines} lines, {len(xml)} chars)")
print("o_fe_tabs_bar:", "o_fe_tabs_bar" in xml)
print("ultimosEnviados:", "ultimosEnviados" in xml)
print("modalPruebaConexionVisible:", "modalPruebaConexionVisible" in xml)
