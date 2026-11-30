import os
import dash
from dash import dash_table, dcc, html
from flask import Flask
import pandas as pd 
from src.components.Breadcrum.breadcrum import get_breadcrum
from src.components.Button.button import get_button
from src.components.Input.input import get_input
from src.components.modals.modal_contract import get_modal_contract
from src.components.Navbar.navbar import navbar_componente
from src.components.ui import page_header, table_props
from flask import current_app
from src.components.Paginator.paginator import get_paginator
from src.utils.permissions import can_edit
from src.models.constants.constant_utils import MEDIUM_PAGE_SIZE 
from src.models._model_contract import obtener_datos_contratos_paginados, get_npages_contracts
from src.pages.gestion.contratos.seleccion_contrato import *
from src.pages.gestion.contratos.gestion_contrato.contratos import *

# Registro de página
TARGET_VIEW = "/gestion/contratos"
dash.register_page(__name__, path=TARGET_VIEW)

# Configuración de navegación
breadcrum_names = ["home", "Gestión", "Contratos"]
breadcrum_urls = ["/inicio", "/gestion/contratos", "/gestion/contratos"] 


def contratos_layout(contracts_data:pd.DataFrame, n_pages_pagination_contracts:int):
    """Layout principal de la página de contratos - Solo estructura HTML"""
    current_app.logger.info("Construyendo layout de contratos.")

    # Columnas para mostrar en la tabla
    columnas_a_mostrar = [{"name": col, "id": col} for col in contracts_data.columns]
    return html.Div(
        [
            page_header(
                "Contratos",
                subtitle="Cartera de préstamos colateralizados.",
                breadcrumb=get_breadcrum(
                    names_component=breadcrum_names,
                    pathnames=breadcrum_urls,
                    id_name="breadcrum-contratos",
                ),
                actions=get_button(
                    text="Añadir contrato", id="btn-abrir-modal", type="add", disabled=(not can_edit())
                ),
            ),
            html.Div(
                [
                    get_input(
                        placeholder="Buscar por número de contrato",
                        id="busqueda-contratos",
                        type_var="text",
                        type_style="search",
                    ),
                    html.Div(
                        [
                            get_button(
                                text="Ver contrato",
                                id="btn-ver-contrato",
                                type="see-more",
                                icon="see-more",
                                style={"display": "none"},
                            ),
                            get_button(
                                text="Modificar",
                                id="btn-modificar-contrato",
                                type="edit",
                                style={"display": "none"},
                                disabled=(not can_edit()),
                            ),
                            get_button(
                                text="Eliminar",
                                id="btn-eliminar-contrato",
                                type="delete",
                                style={"display": "none"},
                                disabled=(not can_edit()),
                            ),
                        ],
                        className="toolbar__actions",
                    ),
                ],
                className="toolbar",
            ),
            dcc.Store(id="store-page-current-cont", storage_type="session", data=0),
            dcc.Store(id="store-page-size-cont", storage_type="session", data=10),
            html.Div(
                id="tabla-contratos",
                className="table-card",
                children=[
                    dash_table.DataTable(
                        id="tabla-listado-contratos",
                        columns=columnas_a_mostrar,
                        data=contracts_data.to_dict('records'),
                        css=[{"selector": ".show-hide", "rule": "display: none"}],
                        row_selectable="single",
                        selected_rows=[],
                        **table_props(numeric_columns=["Importe concedido"], status_column="Estado"),
                    ),
                    html.Div(
                        get_paginator(
                            component_id="paginator-contract-page",
                            total_pages=n_pages_pagination_contracts,
                            current_page=1,
                            size="medium",
                        ),
                        className="table-footer",
                    ),
                ],
            ),
            html.Div(id="contenedor-modal-eliminar-contrato"),
            html.Div(id="contenedor-modal-editar-contrato"),
            html.Div(get_modal_contract(id_modal="modal-contrato")),
            dcc.Store(id="store-contratos", storage_type="session"),
            dcc.Store(id='store-filtro-contrato', data=''),
            dcc.Store(id='store-pagina-contrato', data=1),
        ],
        className="content",
    )

# Layout principal

def layout(**kwargs):

    current_app.logger.info(f"Accessing /contract base url with params {kwargs}")
    navbar = navbar_componente(url=TARGET_VIEW)
    contratos_data = obtener_datos_contratos_paginados(page_size=MEDIUM_PAGE_SIZE, offset=0) 
    n_pages_pagination_contracts = get_npages_contracts(page_size= MEDIUM_PAGE_SIZE)
    contratos = contratos_layout(contratos_data, n_pages_pagination_contracts)

    content = html.Div(contratos, id="content")
    layout = html.Div(children=[navbar, content])
    return layout