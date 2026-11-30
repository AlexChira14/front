import traceback
import dash_bootstrap_components as dbc
from dash import dcc, html
from src.components.Button.button import get_button
from flask import current_app
import src.pages.gestion.contratos.gestion_contrato.intervinientes.view_intervinientes_callbacks
import pandas as pd
from src.utils.permissions import can_edit
from src.components.ui import empty_state


def datos_interviniente_layout(detalles_intervinientes):
    if detalles_intervinientes is None or detalles_intervinientes.empty:
        current_app.logger.warning("No hay intervinientes para mostrar.")
        return html.Div(
            id="interviniente-accordion",
            children=[empty_state("No hay intervinientes para mostrar.", icon="fas fa-user-group")],
        )
    intervinientes_acordeon = []
    for index, interviniente in detalles_intervinientes.iterrows():
        tipo_interviniente = interviniente["TIPO_INTERVINIENTE"]

        botones_acciones = html.Div(
            [
                dcc.Link(
                    get_button(
                        text="Ir al detalle",
                        id={"type": "detalle-btn", "index": index},
                        type="see-more",
                        icon="see-more",
                    ),
                    href=f"/gestion/view-client?n_client={interviniente['ID_INTERVINIENTE']}",
                ),
                get_button(
                    text="Editar",
                    id={"type": "editar-btn-client", "index": index},
                    type="edit",
                    disabled=(not can_edit())
                ),
                get_button(
                    text="Eliminar",
                    id={"type": "eliminar-btn-interviniente", "index": index},
                    type="delete",
                    disabled=(not can_edit())
                ),
            ],
            className="row-actions",
        )

# OJO: abrir_modal_interviniente (view_intervinientes_callbacks.py) reconstruye los datos leyendo este árbol de
# componentes por posición y por el texto "Etiqueta: valor". No cambies el orden ni el tipo de
# estos html.P sin adaptar antes ese callback: el aspecto se ajusta con la clase .kv-list.
        intervinientes_acordeon.append(
            dbc.AccordionItem(
                title=html.Div(
                    f"{interviniente.get('NOMBRE', 'N/A') or 'N/A'} {interviniente.get('APELLIDO_1', '') or ''} {interviniente.get('APELLIDO_2', '') or ''} - {tipo_interviniente}",
                ),
                children=html.Div(
                    [
                        html.P("Identificador del cliente: {}".format(
                                'N/A' if pd.isna(interviniente.get('NUM_INTERVINIENTE', None)) else interviniente.get('NUM_INTERVINIENTE'))  
                        ),  
                        html.P("Orden de intervención: {}".format(
                                'N/A' if pd.isna(interviniente.get('ORDEN_INTERVENCION', None)) else interviniente.get('ORDEN_INTERVENCION'))  
                        ),  
                        html.P("Naturaleza de la intervención: {}".format(
                                'N/A' if pd.isna(interviniente.get('NATURALEZA_INTERVENCION', None)) else interviniente.get('NATURALEZA_INTERVENCION'))  
                        ),  
                        html.P("Porcentaje garantizado: {}".format(
                                'N/A' if pd.isna(interviniente.get('PORCENTAGE_GARANTIZADO', None)) else interviniente.get('PORCENTAGE_GARANTIZADO'))  
                        ),  
                        html.P("Importe garantizado: {}".format(
                                'N/A' if pd.isna(interviniente.get('CANTIDAD_GARANTIZADA', None)) else interviniente.get('CANTIDAD_GARANTIZADA'))  
                        ),  
                        html.P("Fecha de inicio de la intervención: {}".format(
                                'N/A' if pd.isna(interviniente.get('INICIO_FECHA_INTERVENCION', None)) else interviniente.get('INICIO_FECHA_INTERVENCION'))  
                        ),  
                        html.P("Fecha de final de la intervención: {}".format(
                                'N/A' if pd.isna(interviniente.get('FIN_FECHA_INTERVENCION', None)) else interviniente.get('FIN_FECHA_INTERVENCION'))  
                        ), 
                        botones_acciones, 
                        html.Div(
                            interviniente.get('ID_INTERVINIENTE', ''),
                            id={'type': 'hidden-client-id', 'index': index},
                            style={'display': 'none'}),
                    ],
                    className="kv-list",
                ),
            )
        )
    current_app.logger.info("Se ha creado el desplegable de intervinientes para %d intervinientes.", len(intervinientes_acordeon),)
    return dbc.Accordion(
        intervinientes_acordeon,
        always_open=True,
        flush=True,
        id="interviniente-accordion",
    )

def get_modal_delete_interviniente():
    return dbc.Modal(
        [
            dbc.ModalHeader(dbc.ModalTitle("Confirmar eliminación")),
            dbc.ModalBody("¿Estás seguro de que quieres eliminar este interviniente?."),
            dbc.ModalFooter(
                [
                    get_button(
                        id="confirm-delete-interviniente",
                        text="Eliminar",
                        type="delete",
                    ),
                    get_button(
                        id="cancel-delete-interviniente", text="Cancelar", type="back"
                    ),
                ]
            ),
        ],
        id="modal-delete-interviniente",
        is_open=False,
        backdrop="static",
        centered=True,
    )

