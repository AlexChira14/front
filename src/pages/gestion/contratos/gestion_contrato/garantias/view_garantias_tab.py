import dash_bootstrap_components as dbc
import pandas as pd
from dash import dash_table, html, dcc
from src.components.Button.button import get_button
from flask import current_app
import src.pages.gestion.contratos.gestion_contrato.garantias.view_garantias_callbacks
import math
from src.utils.permissions import can_edit
from src.components.ui import empty_state, stat_tile, table_props

divisa = "EUR"
fecha_valoracion = "2023-09-01"

def formatear_numero_europeo(valor, decimales=3):
    try:
        if valor is None:
            return ""
        factor = 10 ** decimales 
        valor_truncado = math.floor(valor * factor) / factor
        s = f"{valor_truncado:,.{decimales}f}"   
        s = s.replace(",", "X").replace(".", ",").replace("X", ".")   
        return s
    except Exception:
        return str(valor)
 

def datos_garantias_layout(detalles_cartera, detalles_colateral): 
    if (detalles_cartera is None or detalles_cartera.empty):   
        current_app.logger.warning("No hay carteras o colaterales asignadas para este contrato.")
        return html.Div(
            empty_state("No hay carteras asignadas para este contrato.", icon="fas fa-shield-halved"),
            id="garantias-accordion",
        )

    # Inicializar una lista para los elementos del acordeón
    garantias_acordeon = []

    detalles_colateral["VALORACION"] = detalles_colateral["VALORACION"].fillna(0) 
    detalles_colateral["PRECIO"] = detalles_colateral["VALORACION"]/detalles_colateral["NUMERO_TITULOS"]
    detalles_colateral["VALOR_PIGNORADO"] = detalles_colateral["PRECIO"] * detalles_colateral["NUMERO_TITULO_PIGNORADOS"] 
    valor_total_garantias = 0.0 
 
    # Iterar sobre cada cartera para mostrar sus colaterales
    for index, cartera in detalles_cartera.iterrows(): 
        cartera_id = cartera["ID_CARTERA"] 
        colaterales = detalles_colateral[detalles_colateral["ID_CARTERA"] == cartera_id]

        tipo_colateral = cartera['TIPO_COLATERAL_ID'] 
        valor_garantia = 0 
        porcentaje_aplicado = 'N/A' if cartera['PORCENTAJE_APLICADO'] is None or math.isnan(cartera['PORCENTAJE_APLICADO'])  else cartera['PORCENTAJE_APLICADO'] * 100
        importe_aplicado = 'N/A' if cartera['CANTIDAD_APLICADA'] is None or math.isnan(cartera['CANTIDAD_APLICADA']) else cartera['CANTIDAD_APLICADA']
        display_tabla = "none"  
        if (porcentaje_aplicado == "N/A" and importe_aplicado == "N/A") and (
            (not cartera['EXTERNAL']) or (cartera['EXTERNAL'] and tipo_colateral == 3)): 
            display_tabla = "block"
 
        if colaterales is not None and not colaterales.empty: 
            colaterales["VALOR_PIGNORADO"] = colaterales["VALOR_PIGNORADO"].fillna(0) 
            valor_garantia = colaterales["VALOR_PIGNORADO"].fillna(0).sum() 

        if (cartera['EXTERNAL'] or tipo_colateral == 1) and valor_garantia == 0: 
            valor_garantia = cartera['VALOR_HPTC'] or 0  
            if pd.isna(valor_garantia): 
                valor_garantia = 0 

        if cartera['CUENTA_PIGNORADA'] and (porcentaje_aplicado != 'N/A'):  
            valor_garantia = valor_garantia * porcentaje_aplicado / 100

        if cartera['CUENTA_PIGNORADA'] and (importe_aplicado != 'N/A'):  
            valor_garantia = importe_aplicado
            importe_aplicado = (f"{importe_aplicado:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
 
        valor_total_garantias += valor_garantia 
        valor_garantia = (f"{valor_garantia:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))  

        hay_error_titulos = False
        if colaterales is not None and not colaterales.empty:
            hay_error_titulos = (colaterales["NUMERO_TITULOS"] < colaterales["NUMERO_TITULO_PIGNORADOS"]).any() 

        if hay_error_titulos:
            titulo_cartera = f"⚠️ {cartera['TIPO_COLATERAL']} - {cartera['NUMERO_CARTERA']} - {valor_garantia} €"
        else:
            titulo_cartera = f"{cartera['TIPO_COLATERAL']} - {cartera['NUMERO_CARTERA']} - {valor_garantia} €"
        titulo_cartera_content = html.P(titulo_cartera)

        botones_acciones = html.Div(
            [
                dcc.Link(
                    get_button(
                        text="Ir al detalle",
                        id={"type": "detalle-btn-garantia", "index": index},
                        type="see-more",
                        icon="see-more",
                    ),
                    href=f"/gestion/view-colateral?n_colateral={cartera['NUMERO_CARTERA']}"),
                get_button(
                    text="Editar",
                    id={"type": "editar-btn-garantia", "index": index},
                    type="edit",
                    disabled=(not can_edit())
                ),
                get_button(
                    text="Eliminar",
                    id={"type": "eliminar-btn-garantia", "index": index},
                    type="delete",
                    disabled=(not can_edit())
                ),
            ],
            className="row-actions",
        )


        data_tabla = []
        if colaterales is not None and not colaterales.empty:
            for _, row in colaterales.iterrows():
                num_titulos = row["NUMERO_TITULOS"]
                num_titulos_pignorados = row["NUMERO_TITULO_PIGNORADOS"]
 
                if pd.isna(num_titulos) or num_titulos is None:
                    num_titulos = 0
                if pd.isna(num_titulos_pignorados) or num_titulos_pignorados is None:
                    num_titulos_pignorados = 0

                resaltar = num_titulos < num_titulos_pignorados

                data_tabla.append({
                    "isin": row["ISIN"],
                    "descripcion": row["DESCRIPCION_ISIN"],
                    "num_titulos": formatear_numero_europeo(num_titulos, 4),
                    "num_titulos_pignorados": formatear_numero_europeo(num_titulos_pignorados, 4),
                    "valoracion": f"{format(row['VALOR_PIGNORADO'], ',.2f').replace(',', 'X').replace('.', ',').replace('X', '.')} €",
                    "resaltar": "true" if resaltar else "false"
                })
        else:
            data_tabla = [] 

# OJO: abrir_modal_garantia (view_garantias_callbacks.py) reconstruye los datos leyendo este árbol de
# componentes por posición y por el texto "Etiqueta: valor". No cambies el orden ni el tipo de
# estos html.P sin adaptar antes ese callback: el aspecto se ajusta con la clase .kv-list.
        # Crear el acordeón para cada cartera
        garantias_acordeon.append(
            dbc.AccordionItem(
                title=html.Div(
                    titulo_cartera_content,
                    className="accordion-title--alert" if hay_error_titulos else "",
                ),

                children=html.Div(
                    [
                        html.P(f"Nº cuenta: {cartera['NUMERO_CUENTA'] if cartera['NUMERO_CUENTA'] is not None else '--'}"),
                        *([html.P(f"Fecha de valoración: {fecha_valoracion}")]
                            if not (tipo_colateral == 1 or tipo_colateral == 4 or tipo_colateral == 5 or tipo_colateral == 6 or tipo_colateral == 7) else []),
                        *([html.P(f"Pignoración total de la cuenta: {'Sí' if cartera['CUENTA_PIGNORADA'] else 'No'}")]
                            if not (tipo_colateral == 1 or tipo_colateral == 4 or tipo_colateral == 5 or tipo_colateral == 6 or tipo_colateral == 7) else []),
                        html.P(f"Porcentaje aplicado como garantía (%): {porcentaje_aplicado}"),
                        html.P(f"Importe aplicado como garantía: {importe_aplicado} €"),
                        html.P(f"Valor de la garantía: {valor_garantia} €"),
                        # Tabla con los valores de los colaterales
                        html.Div(
                        dash_table.DataTable(
                            columns=[
                                {"name": "ISIN", "id": "isin"},
                                {"name": "Descripción", "id": "descripcion"},
                                {"name": "Nº de títulos", "id": "num_titulos"},
                                {"name": "Nº de títulos pignorados","id": "num_titulos_pignorados"},
                                {"name": "Valoración", "id": "valoracion"}, 
                            ],
                            data=data_tabla, 
                            **table_props(
                                numeric_columns=["num_titulos", "num_titulos_pignorados", "valoracion"],
                                extra_conditional=[
                                    {
                                        "if": {"filter_query": "{resaltar} = true"},
                                        "backgroundColor": "var(--danger-soft)",
                                        "color": "var(--danger)",
                                        "fontWeight": 600,
                                    }
                                ],
                            ),
                        ),style= {"display":display_tabla}),
                        html.Br(),
                        botones_acciones,
                    ],
                    className="kv-list",
                ),
            )
        )

    valor_total_garantias_str = (f"{valor_total_garantias:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    current_app.logger.info("Se ha creado el desplegable de garantías para %d garantías.",len(garantias_acordeon))
    return html.Div(
        [
            html.Div(
                stat_tile(
                    "Valor total de las garantías",
                    f"{valor_total_garantias_str} €",
                    hint="1 cartera asociada" if len(garantias_acordeon) == 1 else f"{len(garantias_acordeon)} carteras asociadas",
                ),
                className="grid grid--stats mb-3",
            ),
            dbc.Accordion(
                garantias_acordeon,
                always_open=True,
                flush=True,
                id="garantias-accordion",
            ),
        ]
    ) 

def get_modal_delete_garantia():
    return dbc.Modal(
        [
            dbc.ModalHeader(dbc.ModalTitle("Confirmar eliminación")),
            dbc.ModalBody("¿Estás seguro de que quieres eliminar esta garantía?."),
            dbc.ModalFooter(
                [
                    get_button(id="confirm-delete-garantia", text="Eliminar", type="delete"),
                    get_button( id="cancel-delete-garantia", text="Cancelar", type="back"),
                ]
            ),
        ],
        id="modal-delete-garantia",
        is_open=False,
        backdrop="static",
        centered=True,
    ) 