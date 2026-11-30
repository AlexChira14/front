"""Optimizador de elegibilidad: propone sustituciones entre activos similares para elevar la
elegibilidad recortada (elegibilidad_hc ponderada por el valor de la garantía) de las carteras.

Resumen de las carteras del módulo de Colaterales y de las subidas en CSV, y análisis de una
cartera concreta con el detalle de cada sustitución. La lógica vive en src/services/optimizador.
"""
import dash
import dash_bootstrap_components as dbc
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

from src.components.Breadcrum.breadcrum import get_breadcrum
from src.components.Navbar.navbar import get_user_display, navbar_componente
from src.components.ui import page_header, tabs
from src.pages.optimizador import vistas as v
from src.services.optimizador import cargas, datos

log = datos.log   # logger de la aplicación Flask

TARGET_VIEW = "/optimizador"
dash.register_page(__name__, path=TARGET_VIEW, title="Optimizador de elegibilidad")

BREADCRUMB_NAMES = ["home", "Admisión", "Optimizador de elegibilidad"]
BREADCRUMB_URLS = ["/inicio", TARGET_VIEW, TARGET_VIEW]
PANES = ["col", "csv"]
SIN_SELECCION = {"display": "none"}
ESPERA_INICIAL = 3    # segundos que se espera al primer cálculo antes de mostrar su progreso
LIMITE_LISTA = 50     # filas pintadas en el resumen de colaterales (el resto, con el buscador)


# ==========================================================================
# Datos
# ==========================================================================

def _analisis_csv():
    """Carteras subidas, de la más reciente a la más antigua."""
    universo = datos.contexto()["universo"]
    return [cargas.analizar(r, universo) for r in cargas.listar()]


def _analisis(sel):
    if not sel:
        return None
    if sel.get("origen") == "csv":
        registro = cargas.obtener(sel.get("id"))
        return cargas.analizar(registro, datos.contexto()["universo"]) if registro else None
    return datos.analisis_colateral(sel.get("id"))


def _filtrar(analisis, texto, orden):
    if texto:
        t = texto.strip().lower()
        analisis = [a for a in analisis if any(t in str(a.get(k) or "").lower()
                                               for k in ("codigo", "titular", "descripcion"))]
    return v.ordenar(analisis, orden or "mejora")


def _pill_fuente(fuente, n_universo):
    bbdd = fuente["tipo"] == "bbdd"
    return html.Span(
        [html.I(className="fas fa-database" if bbdd else "fas fa-folder-open"),
         "PostgreSQL" if bbdd else "Datos locales", html.Span(f" · {n_universo} activos", className="opt-muted")],
        className="pill pill--info" if bbdd else "pill",
        title=f"{fuente['detalle']}. Universo: yyyymmdd_universo_isin_enriquecido.",
    )


# ==========================================================================
# Layout
# ==========================================================================

def _error(exc):
    return dbc.Alert([html.I(className="fas fa-circle-xmark me-2"),
                      f"No se han podido cargar los datos del optimizador ({exc.__class__.__name__}). "
                      "Revisa la conexión con la base de datos o la carpeta data/optimizador."], color="danger")


def _cabecera_simple():
    return page_header("Optimizador de elegibilidad", eyebrow="Admisión · Optimización asistida por IA",
                       breadcrumb=get_breadcrum(BREADCRUMB_NAMES, BREADCRUMB_URLS, "breadcrum-optimizador"))


def _esperando(navbar):
    """Página provisional mientras se calcula el primer análisis; se recarga sola al terminar."""
    return html.Div([navbar, html.Div([
        _cabecera_simple(),
        html.Div(v.progreso(datos.estado()), id="opt-progreso"),
        dcc.Interval(id="opt-espera", interval=1000),
        dcc.Location(id="opt-recarga", refresh=True),
    ], className="content opt-page")])


def layout(**kwargs):
    navbar = navbar_componente(url=TARGET_VIEW)
    try:
        contexto = datos.contexto(espera=ESPERA_INICIAL)
        if contexto is None:
            return _esperando(navbar)
        colaterales = v.ordenar(contexto["colaterales"])
        subidas = _analisis_csv()
    except Exception as exc:  # sin datos no hay módulo: se informa en la propia página
        log.exception("Optimizador: error cargando datos")
        return html.Div([navbar, html.Div([_cabecera_simple(), _error(exc)], className="content opt-page")])

    seleccion = {"origen": "col", "id": colaterales[0]["id"]} if colaterales else (
        {"origen": "csv", "id": subidas[0]["id"]} if subidas else None)
    tab_inicial = "col" if colaterales or not subidas else "csv"

    subir = dcc.Upload(
        html.Span([html.I(className="fas fa-file-arrow-up"), "Subir cartera CSV"], className="btn btn-primary"),
        id="opt-upload", accept=".csv,.txt,text/csv", multiple=False, className="opt-upload",
    )
    contenido = html.Div([
        dcc.Store(id="opt-sel", data=seleccion),
        dcc.Download(id="opt-download"),
        html.Div(id="opt-scroll", style={"display": "none"}),
        page_header(
            "Optimizador de elegibilidad",
            eyebrow="Admisión · Optimización asistida por IA",
            subtitle="Propone hasta 3 sustituciones por cartera entre activos similares para elevar su elegibilidad "
                     "recortada: la media de la elegibilidad_hc de cada activo ponderada por el valor de la garantía.",
            breadcrumb=get_breadcrum(BREADCRUMB_NAMES, BREADCRUMB_URLS, "breadcrum-optimizador"),
            actions=[
                _pill_fuente(contexto["fuente"], len(contexto["universo"])),
                dbc.Button([html.I(className="fas fa-file-csv"), "Plantilla CSV"], id="opt-plantilla",
                           color="secondary"),
                subir,
            ],
        ),
        html.Div(id="opt-msg"),
        tabs("opt-tabs", tab_inicial, [("Carteras en colaterales", "col"), ("Carteras subidas en CSV", "csv")]),
        html.Div([
            v.kpis(colaterales) if colaterales else None,
            html.Div([
                html.Div([
                    html.H2("Resumen de carteras", className="panel__title"),
                    html.P(f"Carteras de valores en garantía del módulo de Colaterales · calculado {contexto['generado']}",
                           className="panel__hint"),
                ]),
                html.Div([
                    dbc.Input(id="opt-buscar", type="search", placeholder="Buscar por cartera o titular",
                              debounce=True, className="opt-toolbar__search"),
                    dcc.Dropdown(id="opt-orden", options=v.ORDENES, value="mejora", clearable=False,
                                 searchable=False, className="opt-toolbar__dd"),
                ], className="opt-toolbar"),
            ], className="panel__head opt-list-head"),
            html.Div(v.lista_carteras(colaterales, seleccion,
                                      "No hay carteras de valores en garantía con posiciones en el universo.",
                                      limite=LIMITE_LISTA),
                     id="opt-lista-col"),
        ], id="opt-pane-col", className="opt-pane" if tab_inicial == "col" else "opt-pane is-hidden"),
        html.Div([
            html.Div(v.panel_csv(subidas, seleccion), id="opt-csv-contenido"),
            html.Div([
                v.formato_csv(),
                html.Div([
                    dbc.Button([html.I(className="fas fa-download"), "Descargar plantilla"], id="opt-plantilla-2",
                               color="secondary"),
                    dcc.Upload(html.Span([html.I(className="fas fa-file-arrow-up"), "Subir cartera CSV"],
                                         className="btn btn-secondary"),
                               id="opt-upload-2", accept=".csv,.txt,text/csv", multiple=False, className="opt-upload"),
                ], className="opt-format__actions"),
            ], className="panel opt-format-panel"),
        ], id="opt-pane-csv", className="opt-pane" if tab_inicial == "csv" else "opt-pane is-hidden"),
        html.Section([
            html.Div([
                html.Div(v.titulo_detalle(None), id="opt-det-titulo"),
                html.Div([
                    dbc.Button([html.I(className="fas fa-file-export"), "Exportar propuesta"], id="opt-exportar",
                               color="secondary", disabled=True),
                    dbc.Button([html.I(className="fas fa-trash-can"), "Eliminar"], id="opt-borrar", color="secondary",
                               outline=True, style=SIN_SELECCION),
                ], className="opt-det__actions"),
            ], className="opt-det__head"),
            dcc.Loading(html.Div(id="opt-detalle"), type="circle", color="#fd5108"),
        ], id="opt-det", className="opt-det"),
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("Eliminar cartera subida")),
            dbc.ModalBody(id="opt-modal-texto"),
            dbc.ModalFooter([
                dbc.Button("Cancelar", id="opt-borrar-cancelar", color="secondary"),
                dbc.Button("Eliminar", id="opt-borrar-confirmar", color="danger"),
            ]),
        ], id="opt-modal-borrar", centered=True, is_open=False),
    ], className="content opt-page")
    return html.Div([navbar, contenido])


# ==========================================================================
# Callbacks
# ==========================================================================

@dash.callback(
    [Output(f"opt-pane-{p}", "className") for p in PANES],
    Input("opt-tabs", "value"),
)
def cambiar_tab(tab):
    return ["opt-pane" if p == tab else "opt-pane is-hidden" for p in PANES]


@dash.callback(
    Output("opt-sel", "data"),
    Input({"type": "opt-cartera", "origen": ALL, "id": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def seleccionar(_clicks):
    trigger = ctx.triggered_id
    if not isinstance(trigger, dict) or not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate  # la lista se ha vuelto a pintar, no es un clic
    return {"origen": trigger["origen"], "id": trigger["id"], "scroll": True}


@dash.callback(
    Output({"type": "opt-cartera", "origen": ALL, "id": ALL}, "className"),
    Input("opt-sel", "data"),
    State({"type": "opt-cartera", "origen": ALL, "id": ALL}, "id"),
)
def resaltar(sel, ids):
    sel = sel or {}
    return ["opt-row is-selected" if i["origen"] == sel.get("origen") and i["id"] == sel.get("id") else "opt-row"
            for i in ids]


@dash.callback(
    Output("opt-det-titulo", "children"),
    Output("opt-detalle", "children"),
    Output("opt-borrar", "style"),
    Output("opt-exportar", "disabled"),
    Input("opt-sel", "data"),
)
def mostrar_detalle(sel):
    try:
        analisis = _analisis(sel)
    except Exception as exc:
        log.exception("Optimizador: error analizando %s", sel)
        return v.titulo_detalle(None), _error(exc), SIN_SELECCION, True
    borrar = {} if analisis and analisis["origen"] == "csv" else SIN_SELECCION
    return v.titulo_detalle(analisis), v.detalle(analisis), borrar, analisis is None


@dash.callback(
    Output("opt-lista-col", "children"),
    Input("opt-buscar", "value"),
    Input("opt-orden", "value"),
    State("opt-sel", "data"),
    prevent_initial_call=True,
)
def filtrar_colaterales(texto, orden, sel):
    analisis = _filtrar(datos.contexto()["colaterales"], texto, orden)
    return v.lista_carteras(analisis, sel, "Ninguna cartera coincide con la búsqueda.", limite=LIMITE_LISTA)


@dash.callback(
    Output("opt-progreso", "children"),
    Output("opt-recarga", "href"),
    Output("opt-espera", "disabled"),
    Input("opt-espera", "n_intervals"),
    prevent_initial_call=True,
)
def esperar_calculo(_n):
    estado = datos.estado()
    if estado["listo"] or not estado["calculando"]:
        return no_update, TARGET_VIEW, True   # terminado (o con error, que la página mostrará): se recarga
    return v.progreso(estado), no_update, False


def _alerta_permiso(titulo, exc):
    return dbc.Alert([html.Strong(titulo), str(exc)], color="danger", dismissable=True, className="opt-msg")


def _mensaje_carga(fichero, ids, resultado):
    universo = datos.contexto()["universo"]
    posiciones = [p for c in resultado["carteras"] for p in c["posiciones"]]
    sin_cruce = sum(1 for p in posiciones if universo.get(p["isin"]) is None)
    n = len(ids)
    texto = [html.Strong(f"«{fichero}» cargado: "),
             f"{n} cartera{'s' if n > 1 else ''} con {len(posiciones)} posiciones. "]
    texto.append(f"{len(posiciones) - sin_cruce} ISIN cruzan con el universo de activos"
                 + (f" y {sin_cruce} no (se tienen en cuenta en el valor, pero no se buscan sustitutos)." if sin_cruce else "."))
    incidencias = resultado["errores"] + resultado["avisos"]
    detalle = None
    if incidencias:
        detalle = html.Details([html.Summary(f"{len(incidencias)} incidencia{'s' if len(incidencias) > 1 else ''} de lectura"),
                                html.Ul([html.Li(i) for i in incidencias[:30]])], className="opt-msg__det")
    return dbc.Alert([html.Div(texto), detalle], color="warning" if resultado["errores"] else "success",
                     dismissable=True, className="opt-msg")


@dash.callback(
    Output("opt-csv-contenido", "children"),
    Output("opt-msg", "children"),
    Output("opt-sel", "data", allow_duplicate=True),
    Output("opt-tabs", "value"),
    Output("opt-upload", "contents"),
    Output("opt-upload-2", "contents"),
    Input("opt-upload", "contents"),
    Input("opt-upload-2", "contents"),
    State("opt-upload", "filename"),
    State("opt-upload-2", "filename"),
    prevent_initial_call=True,
)
def subir_csv(contenido_1, contenido_2, fichero_1, fichero_2):
    contenido, fichero = (contenido_2, fichero_2) if ctx.triggered_id == "opt-upload-2" else (contenido_1, fichero_1)
    if not contenido:
        raise PreventUpdate
    fichero = fichero or "cartera.csv"
    if not fichero.lower().endswith((".csv", ".txt")):
        alerta = dbc.Alert("El fichero debe ser un CSV (.csv).", color="danger", dismissable=True, className="opt-msg")
        return no_update, alerta, no_update, no_update, None, None
    resultado = cargas.leer_csv(contenido, fichero)
    if not resultado["carteras"]:
        alerta = dbc.Alert([html.Strong(f"No se ha cargado «{fichero}». "), *resultado["errores"][:1],
                            html.Ul([html.Li(e) for e in resultado["errores"][1:10]]) if len(resultado["errores"]) > 1 else None],
                           color="danger", dismissable=True, className="opt-msg")
        return no_update, alerta, no_update, no_update, None, None
    try:
        ids = cargas.guardar(resultado["carteras"], fichero, get_user_display()[0])
    except cargas.SinPermisoEscritura as exc:
        return no_update, _alerta_permiso(f"No se ha guardado «{fichero}». ", exc), no_update, no_update, None, None
    seleccion = {"origen": "csv", "id": ids[0], "scroll": True}
    panel = v.panel_csv(_analisis_csv(), seleccion)
    return panel, _mensaje_carga(fichero, ids, resultado), seleccion, "csv", None, None


@dash.callback(
    Output("opt-modal-borrar", "is_open"),
    Output("opt-modal-texto", "children"),
    Input("opt-borrar", "n_clicks"),
    Input("opt-borrar-cancelar", "n_clicks"),
    Input("opt-borrar-confirmar", "n_clicks"),
    State("opt-sel", "data"),
    prevent_initial_call=True,
)
def modal_borrar(_abrir, _cancelar, _confirmar, sel):
    if ctx.triggered_id == "opt-borrar" and sel and sel.get("origen") == "csv":
        registro = cargas.obtener(sel["id"])
        nombre = registro["nombre"] if registro else sel["id"]
        return True, [f"Se eliminará la cartera «{nombre}» y su análisis. ",
                      "Las carteras de Colaterales no se ven afectadas."]
    return False, no_update


@dash.callback(
    Output("opt-csv-contenido", "children", allow_duplicate=True),
    Output("opt-sel", "data", allow_duplicate=True),
    Output("opt-msg", "children", allow_duplicate=True),
    Input("opt-borrar-confirmar", "n_clicks"),
    State("opt-sel", "data"),
    prevent_initial_call=True,
)
def borrar_csv(n_clicks, sel):
    if not n_clicks or not sel or sel.get("origen") != "csv":
        raise PreventUpdate
    try:
        cargas.eliminar(sel["id"])
    except cargas.SinPermisoEscritura as exc:
        return no_update, no_update, _alerta_permiso("No se ha eliminado la cartera. ", exc)
    restantes = _analisis_csv()
    seleccion = {"origen": "csv", "id": restantes[0]["id"]} if restantes else None
    alerta = dbc.Alert("Cartera eliminada.", color="secondary", dismissable=True, duration=4000, className="opt-msg")
    return v.panel_csv(restantes, seleccion), seleccion, alerta


@dash.callback(
    Output("opt-download", "data"),
    Input("opt-exportar", "n_clicks"),
    Input("opt-plantilla", "n_clicks"),
    Input("opt-plantilla-2", "n_clicks"),
    State("opt-sel", "data"),
    prevent_initial_call=True,
)
def descargar(_exportar, _plantilla, _plantilla_2, sel):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    # El BOM permite que Excel abra el CSV con tildes
    if ctx.triggered_id == "opt-exportar":
        analisis = _analisis(sel)
        if analisis is None:
            raise PreventUpdate
        nombre = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(analisis.get("codigo") or analisis["id"]))
        return dcc.send_string("﻿" + cargas.exportar(analisis), f"propuesta_optimizada_{nombre}.csv")
    return dcc.send_string("﻿" + cargas.plantilla(), "plantilla_cartera_optimizador.csv")


@dash.callback(
    Output("url", "href", allow_duplicate=True),
    Input({"type": "breadcrum-optimizador", "index": ALL}, "n_clicks"),
    State({"type": "breadcrum-optimizador", "index": ALL}, "title"),
    prevent_initial_call=True,
)
def navegar_breadcrumb(n_clicks, hrefs):
    trigger = ctx.triggered_id
    if not trigger or not any(n_clicks):
        return no_update
    return hrefs[trigger["index"]]


# Al elegir una cartera en el resumen, desplaza la vista hasta su análisis
dash.clientside_callback(
    """
    function(sel) {
        if (sel && sel.scroll) {
            setTimeout(function () {
                var el = document.getElementById('opt-det');
                if (el) { el.scrollIntoView({behavior: 'smooth', block: 'start'}); }
            }, 80);
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("opt-scroll", "children"),
    Input("opt-sel", "data"),
    prevent_initial_call=True,
)
