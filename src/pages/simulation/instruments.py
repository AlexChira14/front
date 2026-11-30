from dash import html, dcc, Input, Output, State, dash_table
import dash_bootstrap_components as dbc
import dash
from src.components.Navbar.navbar import navbar_componente
from src.components.Button.button import get_button
from src.components.Breadcrum.breadcrum import get_breadcrum
from src.components.Input.input import get_input
from src.components.ui import SIMULATOR_STEPS, page_header, stepper, table_props, tabs
from src.models.repository.invariante_repository import InvarianteRepository
from dash.exceptions import PreventUpdate

import json
import pandas as pd
import numpy as np
import urllib 
from dash import ctx
from urllib.parse import urlparse, parse_qs


##################################################
#########     CONSTANTS DEFINITION      ##########
##################################################

TARGET_VIEW = "/simulador/instrumentos"
CONST_INSTRUMENT_TYPES = ["Fondos", "Bonos", "Acciones"]
CONST_COLUMN_NAMES_DATATABLE = {"": [], "": [], "": []}
ALL_TABS = ["Fondos", "Bonos", "Acciones", "Efectivo"]

CONST_PATH_NEXT = "/simulador/crear-simulacion"

dash.register_page(__name__, path=TARGET_VIEW)

breadcrum_names = ["home", "Simulador", "Selección Instrumentos"]
breadcrum_urls  = ["/inicio", "/simulador", "/simulador/instrumentos"]


table_style = {
    **table_props(),
    "style_cell_conditional": [
        {"if": {"column_id": "id"}, "display": "none"},
        *[
            {"if": {"column_id": column}, "textAlign": "right"}
            for column in ("Valor mercado", "Títulos pignorados", "Valor posición", "Número títulos")
        ],
    ],
    "row_selectable": "multi",
    "page_size": 10,
    "page_current": 0,
    "page_action": "native",
}

##################################################
#########       LAYOUT DEFINITION       ##########
##################################################


def layout(**kwargs):
    navbar = navbar_componente(url="/simulador")

    tabs_simulador = html.Div(
        [
            tabs(
                "simulacion-instrumentos-tabs",
                "Fondos",
                [(tab, tab) for tab in ALL_TABS],
            ),
            html.Div(
                get_input(
                    placeholder="Buscar términos separados por espacio",
                    id="buscador-multiple",
                    type_var="text",
                    type_style="search",
                ),
                className="sim-search",
            ),
            html.Div(id="contenedor-tabla", className="table-card"),
        ]
    )

    botones = html.Div(
        [
            get_button(text="Mostrar cartera", id="button-show-simulation", type="see-more", icon="see-more"),
            get_button(text="Siguiente", id="button-continue-simulation", type="add", icon="next"),
        ],
        className="wizard-actions",
    )

    alerta_activos = dbc.Alert(
        id="alerta-activos-simulacion",
        children="",
        color="danger",
        dismissable=True,
        is_open=False,
        className="floating-alert",
    )

    modal_cartera = dbc.Modal(
        [
            dbc.ModalHeader("Cartera seleccionada", close_button=True),
            dbc.ModalBody(id="modal-body-cartera"),
            dbc.ModalFooter(
                [
                    dbc.Button("Cerrar", id="close-modal", n_clicks=0, color="secondary", className="me-2"),
                    dbc.Button("Copiar", id="copiar-modal", n_clicks=0, color="primary"),
                ]
            ),
        ],
        id="modal-cartera",
        size="xl",
        is_open=False,
        centered=True,
        backdrop="static",
    )

    content = html.Div(
        [
            page_header(
                "Selección de instrumentos",
                subtitle="Marca los activos que formarán la cartera simulada.",
                breadcrumb=get_breadcrum(
                    names_component=breadcrum_names,
                    pathnames=breadcrum_urls,
                    id_name="breadcrum-simulador",
                ),
            ),
            stepper(SIMULATOR_STEPS, 1),
            tabs_simulador,
            botones,
            modal_cartera,
        ],
        className="content",
    )

    layout = html.Div(
        children=[navbar, dcc.Store(id="store-df-elegibles"), dcc.Store(id='store-tabla-prev-data'), alerta_activos, content]
    )

    return layout


##################################################
#########           FUNCTIONS         ############
##################################################


def obtener_activos_elegibles(
    url_param=None, collaterals=None, tipo_activo=None, filter_value=None
):
    repository = InvarianteRepository()
    df = repository.get_elegibles(url_param, collaterals, filter_value) 

    df = df.rename(
        columns={
            "isin": "Isin",
            "nombre_activo": "Nombre del activo",
            "precio": "Valor mercado",
        }
    )

    # Ordenamos el DF para que se vean los títulos en cartera

    df["es_cero"] = df["Títulos pignorados"] == 0
    df = df.sort_values(
        by=["es_cero", "Títulos pignorados", "Isin"], ascending=[True, False, True]
    ).drop(columns=["es_cero"])

    return df



def formatear_numero_europeo_columna(dataframe, columna, decimales=3):
    """
    Reformatea toda la columna a formato europeo de números sin iterar explícitamente.
    
    :param dataframe: DataFrame de pandas que contiene los datos.
    :param columna: Nombre de la columna en la que se va a aplicar el formato.
    :param decimales: Número de decimales a mostrar en el formato.
    :return: DataFrame con la columna formateada.
    """
    def formatear(valor):
        if valor is None or (isinstance(valor, float) and np.isnan(valor)):
            return ""
        # Convertir valores de tipo string a float si es posible
        if isinstance(valor, str):
            try:
                valor = float(valor)
            except ValueError:
                return valor  # devolver el string original si la conversión falla
        # Redondear al número de decimales deseado
        valor_redondeado = round(valor, decimales)
        valor_formateado = f"{valor_redondeado:,.{decimales}f}"
        valor_formateado = valor_formateado.replace(",", "X").replace(".", ",").replace("X", ".")
        return valor_formateado

    # Aplicar el formateo directamente a la columna entera
    dataframe[columna] = dataframe[columna].map(formatear)
    return dataframe
    
##################################################
#########         FUNCTIONALITY         ##########
##################################################


@dash.callback(
    Output("store-selected-rows-simulacion", "data", allow_duplicate=True),
    Input("url", "href"),
    Input("data-dropdowns-options", "data"),
    prevent_initial_call=True,
)
def reset_selected_rows(href, selected_scenario):
    if not href or href == "":
        return dash.no_update

    selected_scenario = selected_scenario or {}

    parsed_url = urlparse(href)
    query_params = parse_qs(parsed_url.query)
    url_type = query_params.get("type", [None])[0]
    resume   = query_params.get("resume", [None])[0]

    # Si venimos de "Guardar Simulación" para re-editar (resume=1), NO borrar selección
    if resume in ("1", "true", "True", "yes", "YES"):
        return dash.no_update

    # Ficticia => store vacío
    if url_type == "ficticia":
        return {"Fondos": [], "Bonos": [], "Acciones": [], "Efectivo": []}

    # Existente / Previa => precargar TODO
    if url_type in ["existente", "previa"]:
        id_collateral = selected_scenario.get("portfolio_selected", None)

        # Si por lo que sea no hay cartera seleccionada, deja vacío
        if not id_collateral:
            return {"Fondos": [], "Bonos": [], "Acciones": [], "Efectivo": []}

        repository = InvarianteRepository()
        out = {"Fondos": [], "Bonos": [], "Acciones": [], "Efectivo": []}

        for tab in ["Fondos", "Bonos", "Acciones", "Efectivo"]:
            df = obtener_activos_elegibles(
                url_param=url_type,
                collaterals=id_collateral,
                filter_value=tab
            )

            if df is None or df.empty:
                continue

            # Mismo agrupado que haces en render_tab_content (para que cuadre con lo que ve el usuario)
            df = df.groupby('Isin', as_index=False).agg({
                'Nombre del activo': 'first',
                'desc_tipo_instrumento': 'first',
                'Valor mercado': 'first',
                'volatilidad': 'first',
                'desc_clase_activo': 'first',
                'elegible_por': 'first',
                'desc_bono': 'first',
                'vencimiento': 'first',
                'rating': 'first',
                'elegibilidad': 'first',
                'haircut_vol': 'first',
                'haircut_div': 'first',
                'elegibilidad_hc': 'first',
                'Títulos pignorados': 'sum',
                'Valor posición': 'sum',
                'Número títulos': 'sum'
            }) 

            if url_type == "existente":
                df_sel = df[df["Número títulos"] > 0].copy()
            else: 
                df_sel = df[df["Títulos pignorados"] > 0].copy() 

            # Selección por defecto = los que están en cartera
            if df_sel.empty:
                continue

            # Creamos el “table_dict” para poder hacer el merge como en update_store()
            table_dict = {row["Isin"]: row for row in df_sel.to_dict("records")}
            isin_list = list(table_dict.keys())

            selected_isins = repository.get_by_isin(isin_list)  # devuelve dicts con clave "isin"

            for row in selected_isins:
                isin = row.get("isin")
                if isin in table_dict:
                    row.update(table_dict[isin])

            out[tab] = selected_isins

        return out

    return dash.no_update



df_precio_SB = None
tab_fondos = False
tab_bonos = False
tab_acciones = False
tab_efectivo = False

def get_isin(row: dict):
    return row.get("isin") or row.get("ISIN")

@dash.callback(
    Output("contenedor-tabla", "children"),
    [
        Input("simulacion-instrumentos-tabs", "value"),
        Input("buscador-multiple", "value"),
        Input("store-selected-rows-simulacion", "data"),
        Input("url", "href"),
    ],
    [ 
        State("data-dropdowns-options", "data"),
    ],
)
def render_tab_content(active_tab, search_value, stored_data, href, selected_scenario):
    global df_precio_SB, tab_fondos, tab_bonos, tab_acciones, tab_efectivo # Declarar que estamos trabajando con la variable global

    stored_data = stored_data or {}
    parsed_url = urlparse(href)
    query_params = parse_qs(parsed_url.query)
    url_param = query_params.get("type", [None])[0]
    id_collateral = selected_scenario.get("portfolio_selected", None)

    if active_tab in ["Fondos", "Bonos", "Acciones", "Efectivo"]:
        df = obtener_activos_elegibles(
            url_param=url_param, collaterals=id_collateral, filter_value=active_tab
        ).reset_index(drop=True)
    else:
        return html.Div("Pestaña no reconocida")

    if df.empty:
        return html.Div("No hay datos para esta pestaña")

    # Recuperar filas seleccionadas almacenadas
    selected_rows = stored_data.get(active_tab, []) 

    df = df.groupby('Isin', as_index=False).agg({
    'Nombre del activo': 'first',
    'desc_tipo_instrumento': 'first',
    'Valor mercado': 'first',
    'volatilidad': 'first',
    'desc_clase_activo': 'first',
    'elegible_por': 'first',
    'desc_bono': 'first',
    'vencimiento': 'first',
    'rating': 'first',
    'elegibilidad': 'first',
    'haircut_vol': 'first',
    'haircut_div': 'first',
    'elegibilidad_hc': 'first',

    # columnas que se suman
    'Títulos pignorados': 'sum',
    'Valor posición': 'sum',
    'Número títulos': 'sum'
    }) 

    if search_value:
        terminos = [s.strip().lower() for s in search_value.split(" ") if s.strip()]
        if terminos:
            mask = False
            for t in terminos:
                mask |= df["Nombre del activo"].str.lower().str.contains(t, na=False) | df["Isin"].str.lower().str.contains(t, na=False)
            df = df[mask]

    parsed_url = urlparse(href)
    query_params = parse_qs(parsed_url.query)
    url_type = query_params.get("type", [None])[0]

    if url_type == "ficticia":
        tab_fondos = True
        tab_bonos = True
        tab_acciones = True
        tab_efectivo = True

    if active_tab == "Fondos":
        tab_fondos = True
    elif active_tab == "Bonos":
        tab_bonos = True
    elif active_tab == "Acciones":
        tab_acciones = True
    elif active_tab == "Efectivo":
        tab_efectivo = True

    df_merged = df

    # Convertir de registros a índices, si es necesario
    # selected_rows debería ser lista de dicts
    if selected_rows is None:
        selected_rows = []

    # si viene como string JSON, conviértelo
    if isinstance(selected_rows, str):
        try:
            selected_rows = json.loads(selected_rows)
        except Exception:
            selected_rows = []

    # si viene como dict (a veces pasa si guardas uno solo), lo envuelves en lista
    if isinstance(selected_rows, dict):
        selected_rows = [selected_rows]

    # si viene como lista pero no son dicts (por ejemplo lista de índices), ignora aquí
    if isinstance(selected_rows, list) and selected_rows and not isinstance(selected_rows[0], dict):
        selected_rows = []

    if selected_rows: 
        stored_dict = {row["isin"]: row for row in selected_rows} 
        selected_index = []
        for idx, row in df_merged.iterrows():
            isin = row["Isin"]
            if isin in stored_dict:
                # Solo Títulos pignorados y Valor posición
                for campo in ["Títulos pignorados", "Valor posición"]:
                    df_merged.at[idx, campo] = stored_dict[isin].get(campo, df_merged.at[idx, campo])
                selected_index.append(idx)

    # Si no hay filas seleccionadas almacenadas, seleccionamos filas con Títulos pignorados > 0
    if not selected_rows:
        selected_index = df_merged.index[df_merged["Número títulos"] > 0].tolist()

    df_visible = formatear_numero_europeo_columna(df_merged, "Valor mercado")
    df_visible = formatear_numero_europeo_columna(df_visible, "Títulos pignorados")
    df_visible = formatear_numero_europeo_columna(df_visible, "Número títulos")
    df_visible = formatear_numero_europeo_columna(df_visible, "Valor posición")

    # Reordenar df_visible para que selected_index aparezca primero
    df_visible["selected"] = df_visible.index.isin(selected_index)
    df_visible = df_visible.sort_values(by="selected", ascending=False).drop(columns="selected")

    df_visible = df_visible[
        [
            "Isin",
            "Nombre del activo",
            "Valor mercado",
            "Títulos pignorados",
            "Valor posición",
            "Número títulos",
        ]
    ]

    tabla = dash_table.DataTable(
        id="tabla-simulacion",
        editable=True,
        columns=[
            {
                "name": col,
                "id": col,
                "editable": col in ["Títulos pignorados", "Valor posición"],
                "type": "numeric" if col in ["Títulos pignorados", "Valor posición"] else "text",
                "format": {"specifier": ".3f"} if col in ["Títulos pignorados", "Valor posición"] else None, 
            }
            for col in df_visible.columns
        ],
        data=df_visible.to_dict("records"),
        selected_rows=[df_visible.index.get_loc(i) for i in selected_index] if selected_index else [],
        filter_action="none",
        sort_action="native",
        sort_mode="multi",
        **table_style,
    )

    return tabla


@dash.callback(
    Output("store-selected-rows-simulacion", "data"),
    Input("tabla-simulacion", "data"),
    Input("tabla-simulacion", "selected_rows"),
    State("store-selected-rows-simulacion", "data"),
    State("simulacion-instrumentos-tabs", "value"),
    State("buscador-multiple", "value"),  # <-- AÑADIR
    prevent_initial_call=True,
)
def update_store(table_data, selected_rows, stored_data, active_tab, search_value):

    stored_data = stored_data or {}
    stored_data.setdefault(active_tab, [])  # por seguridad

    if not table_data or active_tab is None:
        return stored_data

    # --- 1) Isins seleccionados en la tabla visible ---
    selected_rows = selected_rows or []
    table_dict = {}
    isin_list = []
    for i in selected_rows:
        isin = table_data[i]["Isin"]
        isin_list.append(isin)
        table_dict[isin] = table_data[i]

    repository = InvarianteRepository()
    selected_isins = repository.get_by_isin(isin_list)

    # Enriquecemos con los campos editables/visibles de la tabla
    for row in selected_isins:
        isin = row.get("isin")
        if isin in table_dict:
            row.update(table_dict[isin])

    # --- 2) Si hay búsqueda, NO sobreescribir: HACER UNION ---
    if search_value and str(search_value).strip():
        prev = stored_data.get(active_tab, []) or []
        prev_map = {r.get("isin"): r for r in prev if r.get("isin")}
        new_map  = {r.get("isin"): r for r in selected_isins if r.get("isin")}

        # union (si se repite, gana lo nuevo)
        prev_map.update(new_map)
        merged = list(prev_map.values())

        stored_data[active_tab] = merged
        return stored_data

    # --- 3) Sin búsqueda: comportamiento normal (reemplazar) ---
    stored_data[active_tab] = selected_isins
    return stored_data



@dash.callback(
    Output("modal-body-cartera", "children"),
    Output("modal-cartera", "is_open"),
    Input("button-show-simulation", "n_clicks"),
    State("store-selected-rows-simulacion", "data"),
    State("modal-cartera", "is_open"),
    prevent_initial_call=True,
)
def mostrar_filas_seleccionadas(n_clicks, selected_rows_data, is_open):
    if not n_clicks:
        raise PreventUpdate

    if not selected_rows_data:
        return html.Div("No hay datos cargados"), not is_open

    selected_rows_data = selected_rows_data or {}
    filas_seleccionadas = []

    # Recorremos todas las categorías
    for categoria, registros in selected_rows_data.items():
        # Si ya hay seleccionados en el store → usamos esos
        if selected_rows_data.get(categoria):
            filas_seleccionadas.extend(selected_rows_data[categoria])

    if not filas_seleccionadas:
        return html.Div("No hay activos incluidos en la cartera"), not is_open

    # Creamos la tabla con las filas visibles
    df = pd.DataFrame(filas_seleccionadas)
    columnas_visibles = [
        "Isin",
        "Nombre del activo",
        "Valor mercado",
        "Títulos pignorados",
        "Valor posición",
        "Número títulos",
    ]
    df = df[columnas_visibles]
    
    df_visible = formatear_numero_europeo_columna(df, "Valor mercado")
    df_visible = formatear_numero_europeo_columna(df_visible, "Títulos pignorados")
    df_visible = formatear_numero_europeo_columna(df_visible, "Número títulos")
    df_visible = formatear_numero_europeo_columna(df_visible, "Valor posición")

    tabla = dash_table.DataTable(
        columns=[{"name": col, "id": col} for col in df.columns],
        data=df_visible.to_dict("records"),
        page_size=10,
        **table_props(),
    )

    return html.Div(
        tabla,
        style={"padding": "20px"},  
    ), True



@dash.callback(
    Output('store-tabla-prev-data', 'data'),
    Input('tabla-simulacion', 'data'),
    prevent_initial_call=True,
)
def guardar_data_anterior(data):
    return data


def parse_numero_europeo(valor):
    if valor is None or valor == "":
        return 0
    if isinstance(valor, (int, float)):
        return valor
    try:
        valor = valor.replace('.', '').replace(',', '.')
        return float(valor)
    except:
        return 0
    


@dash.callback(
    [
        Output('tabla-simulacion', 'data', allow_duplicate=True),
        Output('store-selected-rows-simulacion', 'data', allow_duplicate=True)
    ],
    Input('tabla-simulacion', 'data_timestamp'),
    State('tabla-simulacion', 'data'),
    State('store-tabla-prev-data', 'data'),
    State("store-selected-rows-simulacion", "data"),
    State("simulacion-instrumentos-tabs", "value"),
    prevent_initial_call=True,
)
def sync_columns_fast(timestamp, data, previous_data, stored_data, active_tab):

    if timestamp is None or previous_data is None:
        raise PreventUpdate

    stored_data = stored_data or {}

    # Solo buscamos la fila que cambió
    for i, (row_new, row_old) in enumerate(zip(data, previous_data)):

        cambio_tit = row_new.get('Títulos pignorados') != row_old.get('Títulos pignorados')
        cambio_val = row_new.get('Valor posición') != row_old.get('Valor posición')

        if not (cambio_tit or cambio_val):
            continue

        # Parseo numérico
        try:
            val_mercado = parse_numero_europeo(row_new.get('Valor mercado'))
        except:
            val_mercado = 0

        # -------------------------
        #   CASOS NO EFECTIVO
        # -------------------------
        if active_tab != "Efectivo":

            # Cambio en títulos
            if cambio_tit:
                try:
                    tit_pigno = parse_numero_europeo(row_new.get('Títulos pignorados'))
                    row_new["Valor posición"] = round(val_mercado * tit_pigno, 3)
                except:
                    row_new["Valor posición"] = 0
                break

            # Cambio en valor posición
            elif cambio_val:
                try:
                    val_pos = parse_numero_europeo(row_new.get('Valor posición'))
                    row_new["Títulos pignorados"] = round(val_pos / val_mercado, 3) if val_mercado else 0
                except:
                    row_new["Títulos pignorados"] = 0
                break

        # -------------------------
        #   CASOS EFECTIVO
        # -------------------------
        else:
            # Cambio en títulos → valor posición = títulos / precio
            if cambio_tit:
                try:
                    tit_pigno = parse_numero_europeo(row_new.get('Títulos pignorados'))
                    row_new["Valor posición"] = round(tit_pigno / val_mercado, 3) if val_mercado else 0
                except:
                    row_new["Valor posición"] = 0
                break

            # Cambio en valor posición → títulos = valor posición * precio
            elif cambio_val:
                try:
                    val_pos = parse_numero_europeo(row_new.get('Valor posición'))
                    row_new["Títulos pignorados"] = round(val_pos * val_mercado, 3)
                except:
                    row_new["Títulos pignorados"] = 0
                break
    
    # Actualizar el store con la data modificada para el tab activo
    if active_tab:
        stored_data.setdefault(active_tab, [])
        rows = stored_data[active_tab]

        # El ISIN de la fila editada (en la tabla está como "Isin")
        edited_isin = data[i].get("Isin")

        if edited_isin and isinstance(rows, list):
            updated = False
            for r in rows:
                # en el store suele ser "isin"
                r_isin = r.get("isin") or r.get("ISIN") or r.get("Isin")
                if r_isin == edited_isin:
                    r["Títulos pignorados"] = data[i].get("Títulos pignorados")
                    r["Valor posición"] = data[i].get("Valor posición")
                    # opcional: también guardar "Número títulos" si lo editas en algún momento
                    r["isin"] = edited_isin  # normaliza
                    r.pop("ISIN", None)
                    r.pop("Isin", None)
                    updated = True
                    break

            # Si el ISIN no estaba en store (p.ej. editaste una fila no seleccionada),
            # NO lo añadimos automáticamente para no alterar selección.
            # Si tú sí quieres que editar implique seleccionar, aquí sería el sitio de append().
            if not updated:
                pass

    return data, stored_data




@dash.callback(
    Output("modal-cartera", "is_open", allow_duplicate=True),
    Input("close-modal", "n_clicks"),
    State("modal-cartera", "is_open"),
    prevent_initial_call=True,
)
def cerrar_modal(n_clicks, is_open):
    if n_clicks:
        return not is_open
    return is_open


@dash.callback(
    Output("modal-cartera", "is_open", allow_duplicate=True),
    Input("copiar-modal", "n_clicks"),
    State("store-selected-rows-simulacion", "data"),
    State("modal-cartera", "is_open"),
    prevent_initial_call=True,
)
def copiar_modal(n_clicks, selected_rows_data, is_open):
    if not n_clicks or not selected_rows_data:
        raise PreventUpdate

    filas_seleccionadas = []

    for _, registros in selected_rows_data.items():
        if registros:
            filas_seleccionadas.extend(registros)

    if not filas_seleccionadas:
        raise PreventUpdate

    df = pd.DataFrame(filas_seleccionadas)

    columnas_visibles = [
        "Isin",
        "Nombre del activo",
        "Valor mercado",
        "Títulos pignorados",
        "Valor posición",
        "Número títulos",
    ]
    df = df[columnas_visibles]
    cols_obj = df.select_dtypes(include="object").columns
    df[cols_obj] = df[cols_obj].replace(".", ",", regex=False)
    df.to_clipboard(index=False)

    return is_open


    

@dash.callback(
    Output("url", "href", allow_duplicate=True),
    Output("alerta-activos-simulacion", "children"),
    Output("alerta-activos-simulacion", "is_open"),
    Input("button-continue-simulation", "n_clicks"),
    State("store-selected-rows-simulacion", "data"),
    prevent_initial_call=True,
)
def update_url_simulation_after_button_click(n_clicks, stored_data):
    global tab_fondos, tab_bonos, tab_acciones, tab_efectivo



    if not ctx.triggered_id:
        return dash.no_update, dash.no_update, False

    if ctx.triggered_id != "button-continue-simulation":
        return dash.no_update, dash.no_update, False

    if not n_clicks or n_clicks < 1:
        return dash.no_update, dash.no_update, False


    
    # Si no hay datos, mostrar popup y no cambiar URL
    if not stored_data or all(len(v) == 0 for v in stored_data.values()):
        mensaje = "Seleccione algún activo"
        return dash.no_update, mensaje, True
    
    
    # Si hay datos, navegar y no mostrar popup
    new_params = {}
    search = "?" + urllib.parse.urlencode(new_params)
    href = CONST_PATH_NEXT + search

    # Reinicializar los estados de las pestañas
    tab_fondos = False
    tab_bonos = False
    tab_acciones = False
    tab_efectivo = False

    return href, "", False
