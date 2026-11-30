import dash_bootstrap_components as dbc
from dash import html
from src.components.Button.button import get_button
from flask import current_app

from src.utils.permissions import can_edit
from src.components.ui import empty_state

def datos_documentos_layout(detalles_documentos_contratos):
    # Verificar si hay documentos disponibles
    if detalles_documentos_contratos is None or detalles_documentos_contratos.empty:
        current_app.logger.warning("No hay documentos disponibles para este contrato.")
        return empty_state("No hay documentos disponibles para este contrato.", icon="fas fa-file-lines")

    # Inicializar lista para tablas de documentos
    documentos_acordeon = []
    for index, doc in detalles_documentos_contratos.iterrows():
        botones_acciones = html.Div(
            [
                get_button(
                    text="Descargar",
                    id={"type": "btn-download-doc", "index": index},
                    type="see-more",
                    icon="download",
                    disabled=(not can_edit())
                ),
                get_button(
                    text="Eliminar",
                    id={"type": "btn-delete-doc", "index": index},
                    type="delete",
                    disabled=(not can_edit())
                ),
            ],
            className="row-actions",
        )
        documentos_acordeon.append(
            dbc.AccordionItem(
                title=html.Div(f"{doc['DESCRIPCION']}"),
                children=html.Div(
                    [html.P(f"Descripción: {doc['DESCRIPCION']}"), botones_acciones],
                    className="kv-list",
                ),
            )
        )
    current_app.logger.info("Se ha creado el desplegable de documentos con %d documentos.", len(documentos_acordeon),)
    return dbc.Accordion(documentos_acordeon, always_open=True, flush=True)


def get_modal_delete_documento():
    return dbc.Modal(
        [
            dbc.ModalHeader(dbc.ModalTitle("Confirmar eliminación")),
            dbc.ModalBody("¿Estás seguro de que quieres eliminar este documento?."),
            dbc.ModalFooter(
                [
                    get_button(id="confirm-delete-documento", text="Eliminar", type="delete"),
                    get_button(id="cancel-delete-documento", text="Cancelar", type="back"),
                ]
            ),
        ],
        id="modal-delete-documento",
        is_open=False,
        backdrop="static",
        centered=True,
    )