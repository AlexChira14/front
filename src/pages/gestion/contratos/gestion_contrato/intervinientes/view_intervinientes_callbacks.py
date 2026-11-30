import json
import time
import traceback
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import dash
from dash import Input, Output, State, ctx
from flask import current_app
from src.extensions import db
from src.models.client_contract import ClientContract
from src.utils.get_dropdowns_data import (
    get_client_data,
    get_intervention_nature_data,
    get_intervention_type_data,
)
from src.utils.mapping_campos import (
    interviniente_field_mapping,
)
from src.utils.utils import get_url_params
from flask import current_app


# Callback para mostrar el modal al hacer click en eliminar contrato
@dash.callback(
    Output("modal-cliente", "is_open"),
    Input("editar-btn-client", "n_clicks"), 
    prevent_initial_call=True,
)
def mostrar_modal_elim_contract(n_clicks):
    try:
        if n_clicks:
            current_app.logger.info("Abriendo el modal de edición para el cliente.")
            return True
        return False
    except Exception as e:
        current_app.logger.error("Error al intentar mostrar el modal de edición de cliente: %s", e)
        return False 



# Callbakcs para abrir formularios de añadir o modificar intervinientes
@dash.callback(
    [Output(id_, "value") for id_ in interviniente_field_mapping],
    Output("modal-delete-interviniente", "is_open", allow_duplicate=True),
    Output("modal-interviniente", "is_open", allow_duplicate=True),
    Output("modo-formulario-interviniente", "data", allow_duplicate=True),
    Output("store-delete-intervinientes", "data", allow_duplicate=True),
    Output("nuevo-interviniente", "search_value", allow_duplicate=True),
    Input("btn-add-interviniente", "n_clicks"),
    Input({"type": "editar-btn-client", "index": dash.dependencies.ALL}, "n_clicks"),
    Input({"type": "eliminar-btn-interviniente", "index": dash.dependencies.ALL}, "n_clicks"),
    State("interviniente-accordion", "children"),
    prevent_initial_call=True,
)
def abrir_modal_interviniente(n_add, n_edit, n_delete, children_accordion): 
    try:
        ctx = dash.callback_context
        if not ctx.triggered:
            raise dash.exceptions.PreventUpdate
  
        trigger_id = ctx.triggered[0]["prop_id"].split(".")[0] 
        if trigger_id == "btn-add-interviniente":
            if not n_add: 
                raise dash.exceptions.PreventUpdate
            current_app.logger.info("Abriendo el modal para añadir un nuevo interviniente.")
            empty_answer = [None] * len(interviniente_field_mapping)

            try:
                idx_naturaleza = list(interviniente_field_mapping.keys()).index("naturaleza-intervencion")
                empty_answer[idx_naturaleza] = 0 
            except ValueError:
                pass
 
            return *empty_answer, False, True, "nuevo", dash.no_update, None# Modo nuevo

        elif ("eliminar-btn-interviniente" in trigger_id or "editar-btn-client" in trigger_id):
            if not (any(n_edit) or any(n_delete)): 
                raise dash.exceptions.PreventUpdate 

            current_app.logger.info("Procesando el botón de añadir/editar/eliminar interviniente.")
            trigger_id_dict = json.loads(trigger_id)
            boton_index = trigger_id_dict["index"]
            target_children = children_accordion[boton_index]


            nombre_tipo_intervencion = target_children["props"]["title"]["props"]["children"].split(" - ")
            nombre = nombre_tipo_intervencion[0]
            tipo_intervencion = nombre_tipo_intervencion[1]
            target_children_dict = target_children["props"]["children"]["props"]["children"]
            id_cliente_oculto = target_children_dict[-1]['props']['children'] 

            id_cliente = int( target_children_dict[0]["props"]["children"].replace("Identificador del cliente: ", ""))
            valor_orden_intervencion = target_children_dict[1]["props"]["children"].replace("Orden de intervención: ", "")
            if valor_orden_intervencion == "N/A":
                orden_intervencion = None
            else:
                orden_intervencion = int(float(valor_orden_intervencion))
            naturaleza_intervencion = target_children_dict[2]["props"]["children"].replace("Naturaleza de la intervención: ", "") 
            porcentage_garantizado = target_children_dict[3]["props"]["children"].replace("Porcentaje garantizado: ", "") 
            importe_garantizado = target_children_dict[4]["props"]["children"].replace("Importe garantizado: ", "") 
            inicio_intervencion = target_children_dict[5]["props"]["children"].replace("Fecha de inicio de la intervención: ", "") 
            fin_intervencion = target_children_dict[6]["props"]["children"].replace("Fecha de final de la intervención: ", "")
 
            naturaleza_intervencion = get_intervention_nature_data(get_dropdown=False).get(naturaleza_intervencion, 'N/A') 
            tipo_intervencion = get_intervention_type_data(get_dropdown=False).get(tipo_intervencion, 'N/A')
            if porcentage_garantizado != 'N/A':
                porcentage_garantizado = float(porcentage_garantizado)
            if importe_garantizado != 'N/A':
                importe_garantizado = float(importe_garantizado)
            data_dict = {
                "client_id": id_cliente_oculto,
                "intervention_type_id": tipo_intervencion,
                "intervention_nature_id": naturaleza_intervencion,
                "order_of_intervention": orden_intervencion,
                "start_date_of_intervention": inicio_intervencion,
                "end_date_of_the_intervention": fin_intervencion,
                "amount_guaranteed": importe_garantizado,
                "percentage_guaranteed": porcentage_garantizado,
            }

            if "editar-btn-client" in trigger_id:  #
                answer = [ 
                    id_cliente_oculto,  
                    tipo_intervencion,
                    naturaleza_intervencion,
                    orden_intervencion,
                    inicio_intervencion,
                    fin_intervencion,
                    importe_garantizado,
                    porcentage_garantizado,
                ]
                current_app.logger.info("Abriendo modal para editar el interviniente con datos: %s", data_dict,) 
                return *answer, False, True, "editar", data_dict, nombre

            elif "eliminar-btn-interviniente" in trigger_id:
                current_app.logger.info("Abriendo modal de eliminación para el interviniente con datos: %s", data_dict, )
                empty_answer = [dash.no_update] * len(interviniente_field_mapping)
                return *empty_answer, True, False, dash.no_update, data_dict, dash.no_update

        current_app.logger.warning("No se procesó una acción válida para abrir un modal.")
        raise dash.exceptions.PreventUpdate

    except dash.exceptions.PreventUpdate:
        raise
        
    except Exception as e:
        current_app.logger.error("Error al abrir el modal de interviniente: %s", e)
        empty_values = [dash.no_update] * len(interviniente_field_mapping) 
        return *empty_values, False, False, dash.no_update, dash.no_update, dash.no_update


# Cambia el modo de formulario de interviniente entre editar / añadir
@dash.callback(
    Output("titulo-modal-interviniente", "children", allow_duplicate=True),
    Input("modo-formulario-interviniente", "data"),
    prevent_initial_call=True,
)
def actualizar_titulo_modal_interviniente(modo):
    try:
        if modo == "editar":
            current_app.logger.info("El modal está en modo de edición.")
            return "Modificar Interviniente"
        current_app.logger.info("El modal está en modo de adición.")
        return "Añadir Interviniente"
    except Exception as e:
        current_app.logger.error("Error al actualizar el título del modal de interviniente: %s", e)
        return "Añadir Interviniente"


@dash.callback(
    Output("modal-interviniente", "is_open", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Input("btn-canc-añadir-interviniente", "n_clicks"),
    State("modal-interviniente", "is_open"),
    State("url", "href"), 
    prevent_initial_call=True,
)
def cerrar_modal_interviniente(n_cerrar, is_open, current_href):
    """Cerrar modal de contrato"""
    if n_cerrar:
        current_app.logger.info("Cerrando modal de contrato de la vista.")
        return False, current_href   
    return is_open, dash.no_update 

EDITABLE_FIELDS = {
    "intervention_nature_id",
    "order_of_intervention",
    "start_date_of_intervention",
    "end_date_of_the_intervention",
    "amount_guaranteed",
    "percentage_guaranteed",
    "intervention_type_id",
}
# Callback para añadir nuevo interviniente o cancelar la acción
@dash.callback(
    Output("modal-interviniente", "is_open", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Output("tabs-store", "data", allow_duplicate=True),
    Input("btn-añadir-interviniente", "n_clicks"), 
    State("modal-interviniente", "is_open"),
    State("modo-formulario-interviniente", "data"),
    State("url", "search"),
    State("url", "href"), 
    *[State(id_, "value") for id_ in interviniente_field_mapping],
    prevent_initial_call=True,
)
def close_modal_cancel_conf_interviniente(n_clicks, is_modal_open, modo, url, current_href, *values):  
    if not is_modal_open:
        raise dash.exceptions.PreventUpdate
    
    try:
        _ = ctx.triggered[0]["prop_id"].split(".")[0]
        if not n_clicks:
            return False, dash.no_update, dash.no_update  

        params = get_url_params(url)
        id_contrato = params["id_contrato"][0] 
        client_info = dict(zip(interviniente_field_mapping.keys(), values)) 
        
        contract_kwargs = {
            model_field: client_info[component_id]
            for component_id, model_field in interviniente_field_mapping.items()
            if model_field is not None
        } 
        contract_kwargs["contract_id"] = id_contrato 

        with current_app.app_context():
            if modo == "nuevo": 
                current_app.logger.info("Añadiendo nuevo interviniente con los siguientes datos: %s", contract_kwargs,) 

                if 'percentage_guaranteed' in contract_kwargs and contract_kwargs['percentage_guaranteed'] not in [None, '']:
                    try:
                        contract_kwargs['percentage_guaranteed'] = float(contract_kwargs['percentage_guaranteed']) / 100
                    except ValueError:
                        pass
                new_client = ClientContract(**contract_kwargs)
                
                db.session.add(new_client)

            elif modo == "editar": 
                current_app.logger.info("Editando interviniente asociado al contrato ID: %s", id_contrato)
                interviniente = (db.session.query(ClientContract).filter(
                        ClientContract.client_id == contract_kwargs["client_id"],
                        ClientContract.contract_id == id_contrato,).first()) 
                if interviniente:
                    for component_id, model_field in interviniente_field_mapping.items():
                        if model_field not in EDITABLE_FIELDS:
                            continue 
                        if model_field is not None and model_field not in ['client_id']:
                            value = client_info.get(component_id)
                            value = None if value in ["", "N/A"] else value
                            if model_field == "percentage_guaranteed" and value is not None:
                                value = value / 100  
                            setattr(interviniente, model_field, value)
                    current_app.logger.info("Interviniente ID %d actualizado exitosamente.", interviniente.client_id,)
            db.session.commit()

        parsed_url = urlparse(current_href)
        query_params = parse_qs(parsed_url.query)
        query_params["_"] = int(time.time())  
        new_query = urlencode(query_params, doseq=True)
        forced_url = urlunparse(parsed_url._replace(query=new_query))
        return False, forced_url, "intervinientes"  

    except Exception as e: 
        current_app.logger.error("Error al procesar la adición o modificación de interviniente: %s", e)
        return False, dash.no_update, dash.no_update  


# Callback para abrir modal de eliminar interviniente
@dash.callback(
    Output("modal-delete-interviniente", "is_open", allow_duplicate=True),
    Output("modal-delete-interviniente", "data-interviniente-id"),   
    Input({"type": "eliminar-btn-interviniente", "index": dash.dependencies.ALL},"n_clicks",),
    State("modal-delete-interviniente", "is_open"),
    prevent_initial_call=True,
)
def toggle_modal_delete_interviniente(n_clicks_list, is_open):
    try:
        ctx = dash.callback_context
        if not ctx.triggered:
            return is_open, dash.no_update
        triggered_id = ctx.triggered[0]["prop_id"].split(".")[0]
        interviniente_index = json.loads(triggered_id)["index"]
        current_app.logger.info("Abriendo modal para eliminar interviniente en el índice: %d",interviniente_index,)
        return True, interviniente_index
    except Exception as e:
        current_app.logger.error("Error al abrir el modal de eliminación de interviniente: %s", e)
        return False, dash.no_update


@dash.callback(
    Output("modal-delete-interviniente", "is_open", allow_duplicate=True),
    Input("cancel-delete-interviniente", "n_clicks"),
    State("modal-delete-interviniente", "is_open"),
    prevent_initial_call=True,
)
def cerrar_modal_interviniente(n_cerrar, is_open):
    """Cerrar modal de contrato"""
    if n_cerrar:
        current_app.logger.info("Cerrando modal de contrato de la vista.")
        return False  
    return is_open 


# Callback para eliminar interviniente
@dash.callback(
    Output("modal-delete-interviniente", "is_open", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Input("confirm-delete-interviniente", "n_clicks"),
    Input("store-delete-intervinientes", "data"),
    State("url", "search"),
    prevent_initial_call=True,
)
def close_modal_delete_interviniente(_, data, url): 
    try:
        ctx = dash.callback_context
        params = get_url_params(url)
        id_contrato = params["id_contrato"][0]
        trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
        if trigger_id == "confirm-delete-interviniente":
            if data['intervention_type_id'] != 1:
                with current_app.app_context():  
                    interviniente = (
                        db.session.query(ClientContract).filter(
                            ClientContract.client_id == data["client_id"],
                            ClientContract.contract_id == id_contrato,).first()) 
                    if interviniente:
                        db.session.delete(interviniente)
                        db.session.commit()
                        current_app.logger.info("Interviniente eliminado exitosamente: %s", interviniente.client_id)
                    else:
                        current_app.logger.warning( "No se encontró el interviniente para eliminar con client_id: %s", data["client_id"],)
            return False, url 
        return dash.no_update, dash.no_update
    except Exception as e:
        current_app.logger.error("Error al cerrar el modal de eliminación de interviniente: %s", e)
        return dash.no_update, dash.no_update



# Callback para cambiar el contenido al seleccionar pestañas
@dash.callback(
    Output("nuevo-interviniente", "options"),
    Input("nuevo-interviniente", "search_value"),
    prevent_initial_call = True
)
def load_clientes_dropdown(dropdown_search_value): 
    clientes = get_client_data(search_term = dropdown_search_value)
    return clientes