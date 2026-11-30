import pandas as pd
from urllib.parse import urlparse
import dash_bootstrap_components as dbc
from dash import Input, Output, State, html, no_update
import dash
from dash.exceptions import PreventUpdate
from flask import current_app
from src.extensions import db
from src.models._model_contract import Contract 
from src.models.outstanding_balance import OutstandingBalance
from src.models.repository.contract_repository import ContractRepository
from src.utils.get_dropdowns_data import get_status_data
from src.utils.mapping_campos import contract_field_mapping
from src.utils.utils import modify_href
from flask import current_app
from src.models._model_contract import obtener_datos_contratos_paginados, get_npages_contracts
from src.pages.gestion.contratos.seleccion_contrato.layout_contratos import contratos_layout
from sqlalchemy.orm import aliased
from sqlalchemy import func
from src.models.constants.constant_utils import MEDIUM_PAGE_SIZE 
from src.utils.permissions import can_edit
import re
from src.services.contratos_services import update_avales_dispuestos

# ==================== CALLBACKS DE NAVEGACIÓN ==================== 
 
@dash.callback(
    Output("content", "children"),
    Input("url", "href"),
    prevent_initial_call=False
)
def get_content(url): 
    """Renderiza el contenido principal de la página"""
    current_app.logger.info("Renderizando contenido para URL: %s", url)
    try:
        parsed_url = urlparse(url)
        path = parsed_url.path
        if path == "/gestion/contratos":
            contratos_data = obtener_datos_contratos_paginados(page_size=MEDIUM_PAGE_SIZE, offset=0) 
            n_pages_pagination_contracts = get_npages_contracts(page_size= MEDIUM_PAGE_SIZE)
            contratos = contratos_layout(contratos_data, n_pages_pagination_contracts)
            return contratos
        else: 
            return no_update
    except Exception as e: 
        current_app.logger.exception("Error al renderizar contenido: %s", str(e))
        return no_update




@dash.callback(
    Output("url", "search", allow_duplicate=True),
    Input("url", "pathname"),
    prevent_initial_call=True,
)
def clear_search_on_navigation(pathname):
    """Limpiar parámetros de búsqueda al navegar"""
    current_app.logger.info("Navegando al pathname: %s", pathname)

    try:
        if pathname in ["/gestion/contratos","/gestion/clientes","/gestion/colaterales",]:
            current_app.logger.info("Limpiando parámetros de búsqueda para pathname: %s", pathname)
            return ""
        current_app.logger.info("Prevent update: el pathname %s no coincide con los definidos para limpiar búsqueda.",pathname)
        raise PreventUpdate
    except Exception as e:
        current_app.logger.exception("Error al manejar navegación: %s", str(e))
        raise PreventUpdate


# ==================== CALLBACKS DE MODAL ====================

@dash.callback(
    Output("modal-contrato", "is_open", allow_duplicate=True),
    Output("modo-formulario", "data", allow_duplicate=True),
    Input("btn-abrir-modal", "n_clicks"),
    Input("btn-modificar-contrato", "n_clicks"),
    State("tabla-listado-contratos", "selected_rows"),
    prevent_initial_call=True,
)
def abrir_modal(n_nuevo, n_editar, selected_rows):
    """Abrir modal para nuevo contrato o edición"""
    ctx = dash.callback_context

    if not ctx.triggered:
        raise PreventUpdate
    if not n_nuevo and not n_editar:
        raise PreventUpdate
    if not n_nuevo and not n_editar:
        raise PreventUpdate
    
    trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
    if trigger_id in ("btn-abrir-modal", "btn-modificar-contrato") and not can_edit():
        raise PreventUpdate
    
    if trigger_id == "btn-abrir-modal": 
        return True, "nuevo"
    elif trigger_id == "btn-modificar-contrato" and selected_rows: 
        return True, "editar"
    raise PreventUpdate


@dash.callback(
    Output("modal-contrato", "is_open", allow_duplicate=True),
    Input("btn-cerrar-modal-contrato", "n_clicks"),
    State("modal-contrato", "is_open"),
    prevent_initial_call=True,
)
def cerrar_modal(n_cerrar, is_open):
    """Cerrar modal de contrato"""
    if n_cerrar:
        current_app.logger.info("Cerrando modal de contrato.")
        return False
    return is_open


@dash.callback(
    Output("titulo-modal-contrato", "children", allow_duplicate=True),
    Input("modo-formulario", "data"),
    prevent_initial_call=True,
)
def actualizar_titulo_modal(modo):
    """Actualizar título del modal según el modo"""
    if modo == "editar":
        current_app.logger.info("Título del modal actualizado.")
        return "Editar contrato"
    return "Nuevo contrato"


# ==================== CALLBACKS DE FORMULARIO ====================

prefix=''
@dash.callback(
    [Output(f"{prefix}{id_}", "value", allow_duplicate=True) for id_ in contract_field_mapping], 
    Input("modo-formulario", "data"),
    Input("tabla-listado-contratos", "selected_rows"),
    State("tabla-listado-contratos", "data"),
    prevent_initial_call=True,
)
def rellenar_campos_al_modificar(modo, selected_rows, data_tabla):
    """Rellenar campos del formulario al editar"""
    current_app.logger.info("Iniciando proceso de rellenado de campos para edición de contrato.") 

    if modo != "editar" or not selected_rows:
        current_app.logger.info("Prevent update: Modo no es 'editar' o no hay filas seleccionadas.")
        return [""] * len(contract_field_mapping)

    fila = data_tabla[selected_rows[0]]
    id_contrato = fila.get("Número de contrato")
    current_app.logger.info("Rellenando campos para contrato con ID: %s", id_contrato)

    try:
        with current_app.app_context():
            contrato = (db.session.query(Contract).filter(Contract.contract_number == id_contrato).one_or_none())
            
            if contrato is None:
                current_app.logger.warning("No se encontró ningún contrato con ID: %s", id_contrato)
                return [""] * len(contract_field_mapping)

            contrato_id = int(contrato.id) 
            outstanding_alias = aliased(OutstandingBalance)
            latest_outstanding_balance_subq = (
            db.session.query(OutstandingBalance.contract_id, 
                             func.max(OutstandingBalance.id).label("max_id")).group_by(OutstandingBalance.contract_id).subquery())
            subquery = (db.session.query(latest_outstanding_balance_subq.c.contract_id, 
                                        latest_outstanding_balance_subq.c.max_id,
                                            outstanding_alias.outstanding_balance,
                                        ).outerjoin(outstanding_alias, latest_outstanding_balance_subq.c.max_id == outstanding_alias.id).subquery()) 
            df_dispuesto = pd.read_sql(
                    db.session.query(subquery.c.contract_id, subquery.c.outstanding_balance).filter(subquery.c.contract_id == contrato_id).statement,
                    db.session.connection()) 
            if not df_dispuesto.empty:
                dispuesto = df_dispuesto.at[0, 'outstanding_balance']
            else:
                dispuesto = None

            campos_redondear = []
            campos_porcentaje = ['input-diferencial', 'input-diferencial-mixta',
                            'input-tipo-fijo', 'input-tipo-inicial-variable', 'input-tipo-mixta',
                            'input-tipo-variable', 'input-tipo-inicial',
                            'com-apertura', 'com-estudio', 'com-mantenimiento', 'com-no-disp', 'com-cambio', 'com-cancparcial', 'com-canctotal', 
                            'margin-call', 'stop-out', 
                            'input-techo', 'input-suelo', 'input-techo-mixta', 'input-suelo-mixta',  
                            'bon-seguro', 'bon-fondo', 'bon-normina', 'bon-otros', 'step-up', 'bajada-step-up', 'principal-ballon'] 
            
            valores = []
            for dash_id, attr_name in contract_field_mapping.items():
                try:
                    if dash_id == 'dispuesto':
                        valor = dispuesto
                    else: 
                        valor = getattr(contrato, attr_name)
                        if dash_id == "switch-sin-vencimiento":
                            if valor is True:
                                valor = ["sin_vencimiento"]
                            else:
                                valor = [] 
                    
                    if dash_id in campos_redondear:
                        if valor is not None:
                            valor = round(float(valor), 3)

                    if dash_id in campos_porcentaje:
                        if valor is not None:
                            valor = round(float(valor)*100, 3) 

                    valores.append(valor if valor is not None else "")
                    current_app.logger.debug("Campo '%s': valor obtenido '%s'", dash_id, valor)
                    
                except Exception as e:
                    current_app.logger.exception("Error obteniendo valor para '%s': %s", attr_name, str(e))
                    valores.append("")
            return valores  
    except Exception as e: 
        current_app.logger.exception("Error rellenando el formulario para el contrato con ID: %s", id_contrato)
        return [""] * len(contract_field_mapping)  

BAD_CHARS_RE = re.compile(r"[<>\"'\\/]")

STRICT_TEXT_FIELDS = {
    "source_system": 30,
    "contract_number": 40,
    "risky_sub_product": 60,
    "operation_destination": 300,
    "operation_currency": 3,
    "banker": 80,
    "office": 80,
    "approval_user": 80,
    "formalization_user": 80,
    "reference_index": 50,
}

FIELD_PATTERNS = {
    "source_system": re.compile(r"^[A-Za-z0-9 _.-]+$"),
    "contract_number": re.compile(r"^[A-Za-z0-9 _.-]+$"),
    "risky_sub_product": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
    "operation_destination": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
    "operation_currency": re.compile(r"^[A-Za-z]{3}$"),
    "banker": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
    "office": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
    "approval_user": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
    "formalization_user": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
    "reference_index": re.compile(r"^[A-Za-z0-9 ÁÉÍÓÚÜÑáéíóúüñ().,_-]+$"),
}

def _clean_str(v):
    if v is None or v is dash.no_update:
        return v
    if isinstance(v, str):
        v = v.strip()
        return v if v != "" else None
    return v

def _validate_text_field(field: str, val: str):
    max_len = STRICT_TEXT_FIELDS.get(field)
    if max_len and len(val) > max_len:
        return f"El campo '{field}' excede {max_len} caracteres."

    if BAD_CHARS_RE.search(val):
        return f"El campo '{field}' contiene caracteres no permitidos."

    pat = FIELD_PATTERNS.get(field)
    if pat and not pat.fullmatch(val):
        return f"El campo '{field}' tiene un formato inválido."

    return None

def _normalize_and_validate_contract_data(data: dict):
    normalized = {}

    for field, value in data.items():
        value = _clean_str(value)

        if field == "currency" and isinstance(value, str):
            value = value.upper()

        if isinstance(value, str) and field in STRICT_TEXT_FIELDS:
            err = _validate_text_field(field, value)
            if err:
                return None, err

        normalized[field] = value

    return normalized, None

@dash.callback(
    Output("popup-fail-new-contract", "is_open", allow_duplicate=True),
    Output("modal-contrato", "is_open", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Output("contenedor-modal-editar-contrato", "children", allow_duplicate=True), 
    Input("btn-confirmar-editar-contrato", "n_clicks"),
    State("modal-contrato", "is_open"),
    State("modo-formulario", "data"),
    State("tabla-listado-contratos", "selected_rows"),
    State("tabla-listado-contratos", "data"),
    State("url", "href"),
    State("banquero-otro", "value"),
    State("oficina-otro", "value"),
    State("uaprobacion-otro", "value"),
    State("uformalizacion-otro", "value"),
    State("indice-referencia-otro", "value"),
    State("indice-referencia-mixta-otro", "value"),
    *[State(id_, "value") for id_ in contract_field_mapping], 
    prevent_initial_call=True,
)
def guardar_contrato(n_clicks, is_modal_open, modo, selected_rows, data_tabla, current_href, 
                     banquero_valor_otro, oficina_otro, uaprobacion_otro, uformalizacoin_otro, indice_otro, indice_mixta_otro,
                     *values):    
    """Guardar contrato nuevo o editado"""
    if not is_modal_open:
        raise PreventUpdate
    current_app.logger.info("Intentando guardar contrato. Modo: %s", modo)
    
    if not n_clicks:
        current_app.logger.info("Prevent update: Ningún click registrado.")
        raise PreventUpdate
    
    if n_clicks and not can_edit():
        raise PreventUpdate

    try:
        with current_app.app_context():
            contrato_info = dict(zip(contract_field_mapping.keys(), values))  
            current_app.logger.info("Información del contrato obtenida: %s", contrato_info)

            campos_dividir = ['spread', 'value_of_annual_interest_rate', 'opening_commission', 'study_commission', 
                            'maintenance_commission', 'non_availability_fee', 'change_of_conditions_fee', 
                            'partial_cancellation_fee', 'total_cancellation_fee', 'margin_call', 'stop_out', 
                            'initial_annual_interest_rate', 'interest_rate_floor', 'interest_rate_cap', 
                            'bonuses_life_insurance', 'bonuses_investment_product_pension_fund', 'bonuses_payroll_recurring_income', 'bonuses_other', 
                            'bonuses_step_up_clause', 'maximum_allowable_drop', 'principal_balloon', 'maximum_allowable_drop']   
            
            campos_tipo_interes = {
                    1: ['dropdown-indice-referencia', 'input-diferencial', 'periodicidad-reprecio', 
                        'input-tipo-inicial-variable', "fch-fin-intinicial-variable", 'input-tipo-variable',
                        'fch-reprecio', 'input-suelo', 'input-techo', 'input-tipo-inicial', "fch-fin-intinicial", 
                        'dropdown-indice-referencia-mixta', 'input-diferencial-mixta', "periodicidad-reprecio-mixta", 
                        'fch-reprecio-mixta', 'input-suelo-mixta', 'input-techo-mixta', 'input-tipo-mixta'],
                    2: ['input-tipo-fijo', 'dropdown-indice-referencia-mixta', 'input-diferencial-mixta', "periodicidad-reprecio-mixta", 
                        'fch-reprecio-mixta', 'input-suelo-mixta', 'input-techo-mixta', 'input-tipo-mixta', 
                        'input-tipo-inicial', "fch-fin-intinicial"],
                    3: ['input-tipo-fijo', 'dropdown-indice-referencia', 'input-diferencial', 'periodicidad-reprecio', 
                        'fch-reprecio', 'input-suelo', 'input-techo',
                        'input-tipo-inicial-variable', "fch-fin-intinicial-variable", 'input-tipo-variable',],
                    4: ['input-tipo-fijo', 'dropdown-indice-referencia', 'input-diferencial', 'periodicidad-reprecio', 
                        'fch-reprecio', 'input-suelo', 'input-techo', 'input-tipo-inicial', "fch-fin-intinicial", 
                        'dropdown-indice-referencia-mixta', 'input-diferencial-mixta', "periodicidad-reprecio-mixta", 
                        'fch-reprecio-mixta', 'input-suelo-mixta', 'input-techo-mixta', 'input-tipo-mixta',
                        'input-tipo-inicial-variable', "fch-fin-intinicial-variable", 'input-tipo-variable',]}
            
            tipo_interes = contrato_info.get('dropdown-tipo-interes')
            campos_a_excluir_tipo_interes = campos_tipo_interes.get(tipo_interes, [])
            contract_field_mapping_filtrado = {k: v for k, v in contract_field_mapping.items()
                        if k not in campos_a_excluir_tipo_interes and v is not None} 
            
            campos_tipo_amortizacion = {
                        1: ['principal-ballon', 'periodicidad-interes-fr', 'periodicidad-principal-fr', 'fch-principal-fr', 'fch-intereses-fr'],
                        2: ['periodicidad-interes', 'periodicidad-principal', 'fch-principal', 'fch-intereses'],
                        3: ['periodicidad-interes', 'periodicidad-principal', 'fch-principal', 'fch-intereses']}
            tipo_amortizacion = contrato_info.get('tipo-amortizacion')
            campos_a_excluir_tipo_amortizacion = campos_tipo_amortizacion.get(tipo_amortizacion, [])
            contract_field_mapping_filtrado_fin = {k: v for k, v in contract_field_mapping_filtrado.items()
                        if k not in campos_a_excluir_tipo_amortizacion and v is not None} 


            contract_kwargs = {}
            for component_id, model_field in contract_field_mapping_filtrado_fin.items():
                if model_field is None:
                    continue

                value = contrato_info.get(component_id)

                if component_id == "switch-sin-vencimiento":
                    contract_kwargs["operation_without_maturity"] = (
                        isinstance(value, list) and "sin_vencimiento" in value
                    )
                    continue

                if model_field in campos_dividir and value not in (None, "", dash.no_update):
                    try:
                        value = float(value) / 100
                    except (ValueError, TypeError):
                        pass
                else:
                    value = None if value in ("", dash.no_update) else value

                contract_kwargs[model_field] = value

            if banquero_valor_otro not in (None, "", dash.no_update):
                contract_kwargs["banker"] = banquero_valor_otro

            if oficina_otro not in (None, "", dash.no_update):
                contract_kwargs["office"] = oficina_otro

            if uaprobacion_otro not in (None, "", dash.no_update):
                contract_kwargs["approval_user"] = uaprobacion_otro

            if uformalizacoin_otro not in (None, "", dash.no_update):
                contract_kwargs["formalization_user"] = uformalizacoin_otro

            # Si viene el mixta_otro, pisa al otro normal
            if indice_otro not in (None, "", dash.no_update):
                contract_kwargs["reference_index"] = indice_otro

            if indice_mixta_otro not in (None, "", dash.no_update):
                contract_kwargs["reference_index"] = indice_mixta_otro
                
            # Normalizamos y validamos el valor final
            contract_kwargs, err = _normalize_and_validate_contract_data(contract_kwargs)
            if err:
                current_app.logger.warning("Validación fallida al guardar contrato: %s", err)
                return True, True, no_update, err
            
            current_app.logger.info("Datos del contrato a guardar: %s", contract_kwargs)
 
            if modo == "nuevo":
                current_app.logger.info("Creando nuevo contrato.") 
                contract_kwargs["status_id"] = get_status_data(get_dropdown=False)["Activo"]

                switch_vencimiento = contrato_info.get('switch-sin-vencimiento', [])
                if isinstance(switch_vencimiento, list) and "sin_vencimiento" in switch_vencimiento:
                    contract_kwargs["operation_without_maturity"] = True
                else:
                    contract_kwargs["operation_without_maturity"] = False
 
                new_contract = Contract(**contract_kwargs)
                db.session.add(new_contract)

            elif modo == "editar":
                fila = data_tabla[selected_rows[0]]
                num_contrato = fila.get("Número de contrato")

                id_contrato = (db.session.query(Contract.id).filter(Contract.contract_number == num_contrato).first()[0])

                current_app.logger.info("Editando contrato con ID: %s", id_contrato)
                contrato = (db.session.query(Contract).filter(Contract.id == id_contrato).first()) 

                current_app.logger.info("Editando contrato con ID: %s", contrato.id)
                for model_field, value in contract_kwargs.items():
                    setattr(contrato, model_field, value)
                    current_app.logger.info(
                        "Atributo '%s' actualizado con valor '%s'.",
                        model_field, value
                    ) 

                try:
                    update_avales_dispuestos(contract_info =contrato_info )
                except Exception as e:
                    current_app.logger.error(f"Failed upsert operation for Outstanding balance after Contract update: {e}")

            db.session.commit()
            current_app.logger.info("Contrato guardado exitosamente.")
            current_app.logger.info("Full procedure for saving contract ended successfully")
            return False, False, current_href, []

    except Exception as e: 
        current_app.logger.exception("Error al guardar contrato: %s", str(e))
        return True, True, no_update, no_update


# ==================== CALLBACKS DE BÚSQUEDA Y FILTROS ====================
@dash.callback(
    Output('store-filtro-contrato', 'data'),
    Output('store-pagina-contrato', 'data', allow_duplicate=True),
    Input('busqueda-contratos', 'value'),
    prevent_initial_call=True
)
def actualizar_filtro(filtro):
    if filtro is None:
        filtro = '' 
    return filtro, 1   

@dash.callback(
    Output('busqueda-contratos', 'value'),
    Input('url', 'pathname'),
    State('store-filtro-contrato', 'data'),
    prevent_initial_call=False
)
def inicializar_input_busqueda(pathname, filtro):
    if pathname == "/gestion/contratos":  
        return filtro if filtro is not None else ''
    return dash.no_update

@dash.callback(
    Output("tabla-listado-contratos", "data", allow_duplicate=True),
    Output("paginator-contract-page","max_value"),
    Input("url", "pathname"),  
    Input("store-filtro-contrato","data"),
    Input("store-pagina-contrato","data"),
    prevent_initial_call=True
)
def update_table_paginator(pathname, filtro, pagina):
    if pathname == "/gestion/contratos":
        if not pagina or pagina < 1:
            pagina = 1
        page_size = MEDIUM_PAGE_SIZE
        offset = (pagina - 1) * page_size

        data =  obtener_datos_contratos_paginados(offset=offset, page_size=page_size, filter=filtro)
        n_data = get_npages_contracts(page_size=page_size, filter=filtro)
        
        return data.to_dict('records'), n_data
    return dash.no_update

@dash.callback(
    Output("store-pagina-contrato", "data", allow_duplicate=True),
    Input("paginator-contract-page", "active_page"),
    prevent_initial_call=True
)
def update_page(selected_page): 
    if selected_page is None:
        raise dash.exceptions.PreventUpdate
    return selected_page 


# ==================== CALLBACKS DE ELIMINACIÓN ====================
def get_modal_delete_contract():
    """Modal de confirmación para eliminar contrato"""
    return dbc.Modal(
        [
            dbc.ModalHeader(html.Strong("Eliminar contrato")),
            dbc.ModalBody("¿Estás seguro de que quieres eliminar este contrato?"),
            dbc.ModalFooter(
                [
                    dbc.Button(
                        "No",
                        id="btn-cancelar-eliminar-contrato",
                        color="secondary",
                        className="me-2",
                    ),
                    dbc.Button(
                        "Sí", id="btn-confirmar-eliminar-contrato", color="danger"
                    ),
                ]
            ),
        ],
        id="modal-confirmar-eliminacion",
        centered=True,
        is_open=True,
    )


@dash.callback(
    Output("contenedor-modal-eliminar-contrato", "children", allow_duplicate=True),
    Input("btn-eliminar-contrato", "n_clicks"),
    prevent_initial_call=True,
)
def mostrar_modal_eliminar(n_clicks):
    """Mostrar modal de confirmación de eliminación"""
    current_app.logger.info("Intento de mostrar el modal de confirmación de eliminación.")
    try:
        if not can_edit():
            return no_update
        if n_clicks:
            current_app.logger.info("Botón de eliminación clickeado, mostrando modal de confirmación.")
            return get_modal_delete_contract()
        current_app.logger.info("Prevent update: botón de eliminación no clickeado.")
        return no_update
    except Exception as e:
        current_app.logger.exception("Error al intentar mostrar el modal de eliminación: %s", str(e))
        return no_update


@dash.callback(
    Output("contenedor-modal-eliminar-contrato", "children", allow_duplicate=True),
    Input("btn-cancelar-eliminar-contrato", "n_clicks"),
    prevent_initial_call=True,
)
def cerrar_modal_eliminar(n_cancelar):
    """Cerrar modal de eliminación"""
    current_app.logger.info("Intento de cerrar el modal de eliminación.")

    try:
        if n_cancelar:
            current_app.logger.info("Botón de cancelación clickeado, cerrando modal de eliminación.")
            return []
        current_app.logger.info("Prevent update: botón de cancelación no clickeado.")
        raise PreventUpdate
    except Exception as e:
        current_app.logger.exception("Error al intentar cerrar el modal de eliminación: %s", str(e))
        raise PreventUpdate


@dash.callback(
    Output("contenedor-modal-eliminar-contrato", "children", allow_duplicate=True),
    Output("store-contratos", "data", allow_duplicate=True),
    Output("tabla-listado-contratos", "selected_rows", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Input("btn-confirmar-eliminar-contrato", "n_clicks"),
    State("tabla-listado-contratos", "selected_rows"),
    State("tabla-listado-contratos", "data"),
    State("url", "href"),
    prevent_initial_call=True,
)
def eliminar_contrato(n_confirmar, selected_rows, data, current_href):
    """Confirmar y ejecutar eliminación de contrato"""
    current_app.logger.info("Intento de confirmar y ejecutar eliminación de contrato.")

    if not n_confirmar or not selected_rows:
        current_app.logger.info("Prevent update: Eliminación no confirmada o no hay filas seleccionadas.")
        raise PreventUpdate

    if n_confirmar and not can_edit():
        raise PreventUpdate
    
    try:
        with current_app.app_context(): 
            num_contrato = data[selected_rows[0]]["Número de contrato"]
            current_app.logger.info("Proceso de eliminación iniciado para el contrato número: %s",num_contrato)

            id_contrato = (db.session.query(Contract.id).filter(Contract.contract_number == num_contrato).first())
            current_app.logger.info("ID del contrato a eliminar: %s", id_contrato)

            session = db.session
            repository = ContractRepository(session)
            contrato = repository.find_contract_by_id(id_contrato)
            if contrato:
                status_dict = get_status_data(get_dropdown=False) 
                value = status_dict["Cerrado"]
                if contrato.status_id != value:  
                    setattr(contrato, "status_id", value) 
                    session.commit()
                    current_app.logger.info("Contrato eliminado satisfactoriamente: %s", num_contrato)

                datos_actualizados = obtener_datos_contratos_paginados(page_size=MEDIUM_PAGE_SIZE, offset=0).to_dict("records")
                return [], datos_actualizados, [], current_href

    except Exception as e:
        current_app.logger.exception("Error eliminando contrato: %s", e)
        return no_update, no_update, no_update, no_update

    current_app.logger.info("No se realizó eliminación alguna.")
    return no_update, no_update, no_update, no_update


# ==================== CALLBACKS DE STORE ==================== 
@dash.callback(
    Output("tabla-listado-contratos", "data", allow_duplicate=True),
    Input("url", "pathname"),
    Input("store-contratos", "data"),
    prevent_initial_call=True,
)
def actualizar_tabla(pathname, datos):
    current_app.logger.info("Actualizando tabla colaterales.")
    if pathname == "/gestion/contratos":
        if datos:
            current_app.logger.info("Datos actualizados.")
            return datos
        else: 
            current_app.logger.info("Obteniendo colaterales frescos, no hay datos en el store.")
            return obtener_datos_contratos_paginados(page_size=MEDIUM_PAGE_SIZE, offset=0).to_dict("records")
    current_app.logger.info("Prevent update: pathname no coincide.")
    raise dash.exceptions.PreventUpdate


# se usa cuando se cambia de contratos a otra pestaña, en ese caso se actualiza el store
@dash.callback(
    Output("store-contratos", "data", allow_duplicate=True),
    Input("url", "pathname"),
    Input("url", "href"),
    prevent_initial_call=True,
)
def cargar_datos(pathname, href):
    """Cargar datos en store al navegar"""
    current_app.logger.info("Navegación detectada. Pathname: %s, Href: %s", pathname, href)
    try:
        if pathname == "/gestion/contratos":
            current_app.logger.info("Cargando datos de contratos en el store para la ruta: %s", pathname)
            with current_app.app_context():
                df = obtener_datos_contratos_paginados(page_size=MEDIUM_PAGE_SIZE, offset=0)
                if df.empty:
                    current_app.logger.warning("obtener_datos_contratos_paginados() devolvió un DataFrame vacío.")
                else:
                    current_app.logger.info(f"obtener_datos_contratos_paginados() devolvió {len(df)} filas.")
                    current_app.logger.info(f"Primeras filas:\n{df.head().to_string()}")
                return df.to_dict("records")
        current_app.logger.info("Prevent update: pathname no corresponde a /gestion/contratos")
        return dash.no_update
    except Exception as e:
        current_app.logger.exception("Error al cargar datos de contratos: %s", str(e))
        return dash.no_update


# ==================== CALLBACKS DE FORMULARIO CONDICIONAL ====================
@dash.callback(
    Output("fecha-vencimiento-container", "style"),
    Input("switch-sin-vencimiento", "value"),
)
def toggle_fecha_vencimiento(switch_value):
    """Mostrar/ocultar fecha de vencimiento"""
    current_app.logger.info("Cambiando visualización de fecha de vencimiento. Valor del switch: %s",switch_value,)
    try:
        if "sin_vencimiento" in switch_value:
            current_app.logger.info("Ocultando componente de fecha de vencimiento.")
            return {"display": "none"}
        current_app.logger.info("Mostrando componente de fecha de vencimiento.")
        return {"display": "block"}
    except Exception as e:
        current_app.logger.exception("Error al cambiar visualización de fecha de vencimiento: %s", str(e))
        return {"display": "block"}


@dash.callback(
    Output("campo-fijo", "style"),
    Output("campo-variable", "style"),
    Output("campo-mixta", "style"),
    Input("dropdown-tipo-interes", "value"),
)
def mostrar_campos_tipo_interes(tipo):
    """Mostrar campos según tipo de interés"""
    current_app.logger.info("Valor seleccionado en 'dropdown-tipo-interes': %s", tipo)

    try:
        estilos = {"display": "none"}
        if tipo == 1:
            current_app.logger.info("Mostrando campo fijo.")
            return {"display": "block"}, estilos, estilos
        elif tipo == 2:
            current_app.logger.info("Mostrando campo variable.")
            return estilos, {"display": "block"}, estilos
        elif tipo == 3:
            current_app.logger.info("Mostrando campo mixta.")
            return estilos, estilos, {"display": "block"}
        else:
            current_app.logger.info("No hay tipo de interés seleccionado, ocultando todos los campos.")
            return estilos, estilos, estilos
    except Exception as e:
        current_app.logger.exception("Error al mostrar campos según tipo de interés: %s", str(e))
        return estilos, estilos, estilos


@dash.callback(
    Output("campo-vencimiento", "style"),
    Output("campo-francesa", "style"),
    Input("tipo-amortizacion", "value"),
)
def mostrar_campos_tipo_amortizacion(tipo):
    """Mostrar campos según tipo de amortización"""
    current_app.logger.info("Valor seleccionado en 'tipo-amortizacion': %s", tipo)

    try:
        estilos = {"display": "none"}
        if tipo == 1:
            current_app.logger.info("Mostrando campo de vencimiento.")
            return {"display": "block"}, estilos
        elif tipo in [2, 3]:
            current_app.logger.info("Mostrando campo francesa.")
            return estilos, {"display": "block"}
        else:
            current_app.logger.info("No hay tipo de amortización seleccionado; ocultando todos los campos.")
            return estilos, estilos
    except Exception as e:
        current_app.logger.exception("Error al mostrar campos según tipo de amortización: %s", str(e))
        return estilos, estilos
    


# ==================== CALLBACKS DE EDICION ====================
def get_modal_edit_contract(modo="edicion"):
    """Modal de confirmación para editar contrato"""
    if modo == "edicion":
        return dbc.Modal(
            [
                dbc.ModalHeader(html.Strong("Editar contrato")),
                dbc.ModalBody("¿Estás seguro de que quieres editar este contrato?"),
                dbc.ModalFooter(
                    [
                        dbc.Button("No", id="btn-cancelar-editar-contrato", color="secondary", className="me-2",),
                        dbc.Button( "Sí", id="btn-confirmar-editar-contrato", color="primary"),
                    ]
                ),
            ], id="modal-confirmar-edicion", centered=True, is_open=True,
        )
    else:
        return dbc.Modal(
            [
                dbc.ModalHeader(html.Strong("Añadir contrato")),
                dbc.ModalBody("¿Estás seguro de que quieres añadir este contrato?"),
                dbc.ModalFooter(
                    [
                        dbc.Button("No", id="btn-cancelar-editar-contrato", color="secondary", className="me-2",),
                        dbc.Button( "Sí", id="btn-confirmar-editar-contrato", color="primary"),
                    ]
                ),
            ], id="modal-confirmar-edicion", centered=True, is_open=True,
        )

@dash.callback(
    Output("contenedor-modal-editar-contrato", "children", allow_duplicate=True),
    Input("btn-guardar-contrato", "n_clicks"),
    State("modo-formulario", "data"),
    prevent_initial_call=True,
)
def mostrar_modal_editar(n_clicks, modo):
    """Mostrar modal de confirmación de edición"""
    current_app.logger.info("Intento de mostrar el modal de confirmación de edición.") 
    try:
        if n_clicks:
            if not can_edit():
                return no_update
            if modo == "nuevo":
                current_app.logger.info("Botón de edición clickeado, mostrando modal de confirmación.")
                return get_modal_edit_contract("nuevo")
            else:
                current_app.logger.info("Botón de edición clickeado, mostrando modal de confirmación.")
                return get_modal_edit_contract("edicion")
        current_app.logger.info("Prevent update: botón de edición no clickeado.")
        return no_update
    except Exception as e:
        current_app.logger.exception("Error al intentar mostrar el modal de edición: %s", str(e))
        return no_update


@dash.callback(
    Output("contenedor-modal-editar-contrato", "children", allow_duplicate=True),
    Input("btn-cancelar-editar-contrato", "n_clicks"),
    prevent_initial_call=True,
)
def cerrar_modal_eliminar(n_cancelar):
    """Cerrar modal de edición"""
    current_app.logger.info("Intento de cerrar el modal de edición.")

    try:
        if n_cancelar:
            current_app.logger.info("Botón de cancelación clickeado, cerrando modal de edición.")
            return []
        current_app.logger.info("Prevent update: botón de cancelación no clickeado.")
        raise PreventUpdate
    except Exception as e:
        current_app.logger.exception("Error al intentar cerrar el modal de edición: %s", str(e))
        raise PreventUpdate