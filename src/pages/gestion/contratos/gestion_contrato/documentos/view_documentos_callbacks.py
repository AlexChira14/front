import json
import dash
from dash import Input, Output, State, html
from flask import current_app


# Callback para abrir modal de documentos
@dash.callback(
    Output("modal-subir-documento", "is_open"),
    Input("btn-import-doc", "n_clicks"),
    prevent_initial_call=True,
)
def abrir_modal_doc(n_nuevo): 
    try:
        ctx = dash.callback_context
        if not ctx.triggered:
            raise dash.exceptions.PreventUpdate
        trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
        if trigger_id == "btn-import-doc":
            current_app.logger.info("Abriendo el modal para importar documento.")
            return True
        raise dash.exceptions.PreventUpdate
    except Exception as e:
        current_app.logger.error("Error al abrir modal de importar documento: %s", e)
        return False


# Abrir el modal de confirmación de eliminacion de documento
@dash.callback(
    Output("modal-delete-documento", "is_open", allow_duplicate=True),
    Output("modal-delete-documento", "data-documento-id"), 
    Input({"type": "btn-delete-doc", "index": dash.dependencies.ALL}, "n_clicks"),
    State("modal-delete-documento", "is_open"),
    prevent_initial_call=True,
)
def toggle_modal_delete_documento(n_clicks_list, is_open):
    try:
        ctx = dash.callback_context
        if not ctx.triggered:
            return is_open, dash.no_update
        triggered_id = ctx.triggered[0]["prop_id"].split(".")[0]
        documento_index = json.loads(triggered_id)["index"]
        current_app.logger.info("Abriendo el modal de eliminación para el documento en el índice: %d",documento_index,)
        return True, documento_index
    except Exception as e:
        current_app.logger.error("Error al intentar abrir el modal de eliminación de documento: %s", e)
        return False, dash.no_update


# Callback para cerrar el modal de eliminación de documentos
@dash.callback(
    Output("modal-delete-documento", "is_open", allow_duplicate=True),
    Input("confirm-delete-documento", "n_clicks"),
    Input("cancel-delete-documento", "n_clicks"),
    prevent_initial_call=True,
)
def close_modal_delete(confirm_click, cancel_click):
    try:
        if cancel_click:
            current_app.logger.info("Cancelando la eliminación del documento.")
            return False
        if confirm_click:
            current_app.logger.info("Confirmando la eliminación del documento.") 
            return False
        return dash.no_update
    except Exception as e:
        current_app.logger.error("Error al cerrar el modal de eliminación de documento: %s", e)
        return False



# Callback para cuando el usuario carga un documento
@dash.callback(
    Output("output-upload", "children"),
    Input("upload-data", "contents"),
    prevent_initial_call=True,
)
def update_output(contents):
    try:
        if contents is not None:
            current_app.logger.info("Archivo recibido en la carga.")
            content_type, _ = contents.split(",") 
            filename = content_type.split(";")[0].split("/")[-1 ]   
            return html.Div( [f"Subido: {filename}"])
        return dash.no_update
    except Exception as e:
        current_app.logger.error("Error al procesar la carga de archivos: %s", e)
        return html.Div("Error al cargar el archivo.")