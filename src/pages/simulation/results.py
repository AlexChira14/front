from dash import html, dcc, Input, Output, State, dash_table
import dash_bootstrap_components as dbc
import dash
from src.components.Navbar.navbar import navbar_componente
from src.components.Button.button import get_button
from src.components.Breadcrum.breadcrum import get_breadcrum
from src.components.ui import SIMULATOR_STEPS, page_header, stepper, table_props
from src.utils.mapping_campos import simulacion_input_fields, simulacion_output_fields 
from src.utils.get_inputs_simulador import get_tipo_cliente, get_grupo_economico, get_divisa_ingresos, get_datos_credito, get_datos_simulacion, get_colaterales_simulacion, get_nombre_simulaciones_existentes, get_valor_activo_hipotecario, get_dispuesto_credito, get_precio_instrumentos_seleccionados, get_datos_colateral, get_datos_credito_simulacion_previa, get_dispuesto_credito_by_contract_number

from src.models.simulacion_resultados import SimulacionResultados
from src.models.simulaciones_isins import SimulacionIsins
from src.models.simulacion_cartera import SimulacionCartera
from src.models.invariante import Invariante
from src.models.client import Client
from src.models.collateral import Collateral

from src.models.repository.invariante_repository import InvarianteRepository
import pandas as pd
from src.extensions import db
from flask import current_app
import numpy as np
from datetime import datetime
from dash.dependencies import ALL



##################################################
#########     CONSTANTS DEFINITION      ##########
##################################################

TARGET_VIEW = "/simulador/crear-simulacion"

 
dash.register_page(__name__, path=TARGET_VIEW)


breadcrum_names = ["home", "Simulador","Selección Instrumentos","Guardar Simulación"]
breadcrum_urls = ["/inicio", "/simulador", "/simulador/instrumentos", "/simulador/crear-simulacion"]

##################################################
#########       LAYOUT DEFINITION       ##########
##################################################


def layout(**kwargs):
    navbar = navbar_componente(url="/simulador")

    contenedor_input_importe_credito = html.Div(
        children=[
            html.P("Importe del Crédito (€)"),
            dcc.Input(
                id="input-importe-credito-simulacion",
                placeholder="Indicar importe (€)",
                type="number"
            ),
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_tipo_cliente = html.Div(
        children=[
            html.P("Tipo de cliente"),
            dcc.Dropdown(
                id="dropdown-tipo-cliente-simulacion",
                placeholder="Selecciona tipo de cliente",
                options=["Persona física", "Pyme", "No Pyme"]
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_grupo_economico = html.Div(
        children=[
            html.P("Grupo económico"),
            dcc.Dropdown(
                id="dropdown-grupo-economico-simulacion",
                placeholder="Selecciona grupo económico",
                options=['No', 'Sí < 1M€', 'Sí > 1M€']
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_divisa_ingresos = html.Div(
        children=[
            html.P("Divisa ingresos"),
            dcc.Dropdown(
                id="dropdown-divisa-ingresos-simulacion",
                placeholder="Selecciona divisa",
                options=["Euro", "Otros"]
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_plazo = html.Div(
        children=[
            html.P("Plazo del crédito"),
            dcc.Dropdown(
                id="dropdown-plazo-credito-simulacion",
                placeholder="Seleccionar plazo (años)",
                options=[{"label": str(i), "value": i} for i in range(1, 31)]
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_tipo = html.Div(
        children=[
            html.P("Tipo referencia | Fijo (%)"),
            dcc.Input(
                id="input-tipo-simulacion",
                placeholder="Indicar interes",
                type="number"
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_margen = html.Div(
        children=[
            html.P("Margen (%)"),
            dcc.Input(
                id="input-margen-simulacion",
                placeholder="Seleccionar margen",
                type="number"
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_modalidad_interes = html.Div(
        children=[
            html.P("Modalidad interés"),
            dcc.Dropdown(
                id="dropdown-modalidad_interes-simulacion",
                options=[
                    {'label': 'Fijo', 'value': 1},
                    {'label': 'Variable', 'value': 2},
                    {'label': 'Mixta', 'value': 3},
                    {'label': 'No aplica', 'value': 4}
                ],
                placeholder="Seleccionar modalidad interés"
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_identificador_contrato = html.Div(
        children=[
            html.P("Contrato"),
            dcc.Input(
                id="input-contrato-simulacion",
                placeholder="Contrato",
                type="number",
                disabled=True
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_MC = html.Div(
        children=[
            html.P("MC Contrato (%)"),
            dcc.Input(
                id="input-MC-simulacion",
                placeholder="Margin Call",
                type="text",
                disabled=True
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_SO = html.Div(
        children=[
            html.P("SO Contrato (%)"),
            dcc.Input(
                id="input-SO-simulacion",
                placeholder="Stop Out",
                type="text",
                disabled=True
            )
        ],
        className="contenedor-input-parametros"
    )

    contenedor_input_limite_prenda = html.Div(
        children=[
            html.P("Límite Prenda"),
            dcc.Input(
                id="input-LP-simulacion",
                placeholder="Límite Prenda",
                type="text",
                disabled=True
            )
        ],
        className="contenedor-input-parametros"
    )


    contenedor_input_identificador_carteras = html.Div(
        children=[
            html.P("Colaterales"),
            dcc.Textarea(
                id="input-colaterales-simulacion",
                placeholder="Colaterales",
                value="",  # se llenará desde el callback
                style={"resize": "vertical"},
                disabled=True
            )
        ],
        className="contenedor-input-parametros contenedor-input-parametros--wide"
    )


    contenedor_parametros = html.Div(children = [contenedor_input_importe_credito,
                                                contenedor_input_tipo_cliente,
                                                contenedor_input_grupo_economico,
                                                contenedor_input_divisa_ingresos,
                                                contenedor_input_plazo,
                                                contenedor_input_tipo,
                                                contenedor_input_margen,
                                                contenedor_input_modalidad_interes,
                                                contenedor_input_identificador_contrato,
                                                contenedor_input_MC,
                                                contenedor_input_SO,
                                                contenedor_input_limite_prenda,
                                                contenedor_input_identificador_carteras
                                                ],
                                className="contenedor-parametros")




    titulo_contenedor_resultador = html.H2("Resultados", className="panel__title")


    contenedor_importe_credito = html.Div(
        children=[
            html.P("Importe del Crédito"),
            dcc.Input(
                id="input-importe-credito-resultado-simulacion",
                type="text",
                disabled=True,
                style={},  
            ),
        ],
        className="contenedor-input-resultados",
    )


    contenedor_importe_maximo_prestable = html.Div(
        children=[
            html.P("Importe M. Prestable"),
            dcc.Input(
                id="input-importe-maximo-prestable-simulacion",
                type="text",
                disabled=True,
                style={},  
            ),
        ],
        className="contenedor-input-resultados",
    )

    contenedor_ltv = html.Div(
        children=[
            html.P("LTV Cartera (%)"),
            dcc.Input(id="input-ltv-resultado-simulacion", type="text", disabled=True),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_cobertura_inicial = html.Div(
        children=[
            html.P("Cobertura inicial (%)"),
            dcc.Input(id="input-cobertura-inicial-resultado-simulacion", type="text", disabled=True),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_margin_call = html.Div(
        children=[
            html.P("Margin Call (%)"),
            dcc.Input(
                id="input-margin-call-resultado-simulacion",
                type="text",
                disabled=True,
                style={},  
            ),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_stop_out = html.Div(
        children=[
            html.P("Stop Out (%)"),
            dcc.Input(
                id="input-stop-out-resultado-simulacion",
                type="text",
                disabled=True,
                style={}, 
            ),
        ],
        className="contenedor-input-resultados",
    )



    titulo_contenedor_resultador = html.H2("Resultados", className="panel__title")


    contenedor_resultados = html.Div(children = [titulo_contenedor_resultador,
                                                contenedor_importe_credito,
                                                contenedor_importe_maximo_prestable,
                                                contenedor_ltv,
                                                contenedor_cobertura_inicial,
                                                contenedor_margin_call,
                                                contenedor_stop_out],
                                    className = "contenedor-resultados")


    titulo_contenedor_cartera = html.H2("Cartera", className="panel__title")

    contenedor_valor_total = html.Div(
        children=[
            html.P("Valor Total"),
            dcc.Input(
                id="input-valor-total-resultado-simulacion",
                type="text",
                disabled=True,
                style={},  
            ),
        ],
        className="contenedor-input-resultados",
    )


    contenedor_fondos = html.Div(
        children=[
            html.P("Fondos de inversión"),
            dcc.Input(id="input-fondos-resultado-simulacion", type="text", disabled=True),
        ],
        className="contenedor-input-resultados",
        style={"marginLeft": "15px"}
    )

    contenedor_bonos = html.Div(
        children=[
            html.P("Bonos y Letras"),
            dcc.Input(id="input-bonos-resultado-simulacion", type="text", disabled=True),
        ],
        className="contenedor-input-resultados",
        style={"marginLeft": "15px"}
    )

    contenedor_acciones = html.Div(
        children=[
            html.P("Acciones"),
            dcc.Input(id="input-acciones-resultado-simulacion", type="text", disabled=True),
        ],
        className="contenedor-input-resultados",
        style={"marginLeft": "15px"}
    )

    contenedor_efectivo = html.Div(
        children=[
            html.P("Efectivo"),
            dcc.Input(id="input-efectivo-resultado-simulacion", type="text", disabled=True),
        ],
        className="contenedor-input-resultados",
        style={"marginLeft": "15px"}
    )


    contenedor_valor_recortado = html.Div(
        children=[
            html.P("Valor Recortado"),
            dcc.Input(
                id="input-valor-recortado-resultado-simulacion",
                type="text",
                disabled=True,
                style={},  
            ),
        ],
        className="contenedor-input-resultados",
    )

    contenedor_cartera = html.Div(children=[titulo_contenedor_cartera,
                                            contenedor_valor_total,
                                            contenedor_fondos,
                                            contenedor_bonos,
                                            contenedor_acciones,
                                            contenedor_efectivo,
                                            contenedor_valor_recortado
                                            ],
                                className = "contenedor-resultados")


    titulo_contenedor_cartera = html.H2("ROE", className="panel__title")


    contenedor_APR = html.Div(
        children=[
            html.P("APR"),
            dcc.Input(
                id="input-apr-resultado-simulacion",
                type="text",
                disabled=True
            ),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_consumo_K = html.Div(
        children=[
            html.P("Consumo K (18.24%)"),
            dcc.Input(
                id="input-consumo-k-resultado-simulacion",
                type="text",
                disabled=True
            ),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_tipo_interes = html.Div(
        children=[
            html.P("Tipo de Interés (%)"),
            dcc.Input(
                id="input-tipo-interes-resultado-simulacion",
                type="text",
                disabled=True
            ),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_intereses_anuales = html.Div(
        children=[
            html.P("Intereses Anuales"),
            dcc.Input(
                id="input-intereses-anuales-resultado-simulacion",
                type="text",
                disabled=True
            ),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_densidad = html.Div(
        children=[
            html.P("Densidad (%)"),
            dcc.Input(
                id="input-densidad-resultado-simulacion",
                type="text",
                disabled=True
            ),
        ],
        className="contenedor-input-resultados"
    )

    contenedor_ROE = html.Div(
        children=[
            html.P("ROE (Neto %)"),
            dcc.Input(
                id="input-roe-resultado-simulacion",
                type="text",
                disabled=True
            ),
        ],
        className="contenedor-input-resultados"
    )


    contenedor_roe = html.Div(children= [titulo_contenedor_cartera,
                                        contenedor_APR,
                                        contenedor_consumo_K,
                                        contenedor_tipo_interes,
                                        contenedor_intereses_anuales,
                                        contenedor_densidad,
                                        contenedor_ROE],
                            className = "contenedor-resultados")

    contenedor_intermedio = html.Div(children = [contenedor_resultados,
                                                contenedor_cartera,
                                                contenedor_roe],
                                    className="contenedor-intermedio")



    contenedor_nombre_simulacion = html.Div(children = [ html.P("Nombre de la simulación"),
                                                            dcc.Input(
                                                                id="input-nombre-simulacion",
                                                                placeholder="Indicar nombre",
                                                                type="text"
                                                            )
                                                        ])

    alerta_guardar = dbc.Alert(
        id="alerta-guardar-simulacion",
        children="",
        color="danger",
        dismissable=True,
        is_open=False,
        className="floating-alert",
    )


    boton_guardar = get_button(id = "boton_resultados_guardar",
                                text = "Guardar",
                                type = "add",
                                icon = "save")

    boton_mostrar_calculos = get_button(id = "boton_resultados_mostrar",
                            text = "Mostrar cálculos",
                            type = "see-more",
                            icon = "see-more")

    boton_salir = get_button(id = "boton_resultados_salir",
                            text = "Salir",
                            type = "back")



    contenedor_simulacion = html.Div(
        children=[
            contenedor_nombre_simulacion,
            boton_guardar,
            boton_mostrar_calculos,
            alerta_guardar,  
            boton_salir
        ],
        className="contenedor-simulacion"
    )


    contenedor_total = html.Div(children = [contenedor_parametros,
                                            contenedor_intermedio,
                                            contenedor_simulacion],
                                className="contenedor-total")


    contenedor_calculos = html.Div(id="contenedor-calculos")

    content = html.Div(
        [
            page_header(
                "Parámetros y resultados",
                subtitle="Ajusta las condiciones y revisa cobertura, cartera y rentabilidad.",
                breadcrumb=get_breadcrum(
                    names_component=breadcrum_names,
                    pathnames=breadcrum_urls,
                    id_name="breadcrum-simulador",
                ),
            ),
            stepper(SIMULATOR_STEPS, 2),
            contenedor_total,
            contenedor_calculos, 
        ],
        className="content"
    )


    layout = html.Div(
        children=[
            navbar,
            content,
            dcc.Store(id="input-importe-dispuesto-resultado-simulacion"),
            dcc.Store(id="input-importe-disponible-resultado-simulacion"),
            dcc.Store(id="store-df-calculos"),
            dcc.Store(id="store-visible-tabla", data=False),
        ]
    )


    return layout



##################################################
#########           FUNCTIONS           ##########
##################################################

# Funciones auxiliares de formato

def revertir_formato_europeo_columna(dataframe, columna):
    """
    Reconvierte toda la columna de formato europeo de números a valores numéricos originales.
    
    :param dataframe: DataFrame de pandas que contiene los datos.
    :param columna: Nombre de la columna que está en formato europeo.
    :return: DataFrame con la columna reconvertida a valores numéricos.
    """
    def revertir_formato(valor):
        # Si el valor ya es float, lo devolvemos tal cual
        if isinstance(valor, float):
            return valor
        try:
            if valor == "":
                return None
            # Reemplazar los separadores europeos por el formato interpretable por Python si es string
            if isinstance(valor, str):
                valor_revertido = valor.replace(".", "").replace(",", ".")
                return float(valor_revertido)
            return float(valor) 
        except ValueError:
            return None
    
    # Aplicar la reconversión directamente sobre la columna
    dataframe[columna] = dataframe[columna].map(revertir_formato)
    return dataframe



def formatear_numero_europeo(valor, decimales=3):
    """
    Formatea un número individual al formato europeo.
    :param valor: El número que se va a formatear.
    :param decimales: Número de decimales a mostrar en el formato.
    :return: Cadena con el número formateado.
    """
    try:
        if valor is None or (isinstance(valor, float) and np.isnan(valor)):
            return ""
        # Redondear al número de decimales deseado
        valor_redondeado = round(valor, decimales)
        # Formatear el número
        valor_formateado = f"{valor_redondeado:,.{decimales}f}"
        # Ajustar el formato a europeo
        valor_formateado = valor_formateado.replace(",", "X").replace(".", ",").replace("X", ".")
        return valor_formateado
    except (ValueError, TypeError):
        return ""
        


def revertir_numero(valor_formateado):
    """
    Convierte un número en formato europeo o lo devuelve tal cual si es ya un float.

    :param valor_formateado: Puede ser una cadena en formato europeo o un número tipo float.
    :return: El valor numérico original como float o el valor original preservado si no requiere conversión.
    """
    if isinstance(valor_formateado, float):
        # Si es un flotante, devolver directamente
        return valor_formateado
    
    try:
        if valor_formateado in ["", "Sin consumo de capital"]:
            return valor_formateado

        # Si es una cadena, reemplazar separadores europeos por anglosajones
        if isinstance(valor_formateado, str):
            valor_revertido = valor_formateado.replace(".", "").replace(",", ".")
            return float(valor_revertido)

        # Intentar conversión directa si no es string
        return float(valor_formateado)
    except (ValueError, TypeError):
        # Devolver None en caso de error de conversión
        return None
            


def revertir_numeros_europeos(lista_valores_formateados):
        """
        Convierte una lista de números en formato europeo a floats, manteniendo intactos los valores "Sin consumo de capital".

        :param lista_valores_formateados: Lista de cadenas que representan números en formato europeo.
        :return: Lista de valores numéricos originales como floats, preservando ciertos valores literales.
        """

        # Aplicar la función de reversión a cada valor de la lista
        return [revertir_numero(valor) for valor in lista_valores_formateados]



def procesar_lista_de_diccionarios(data, claves_a_convertir):
    """
    Aplica la conversión de formato europeo a float en una lista de diccionarios bajo claves específicas.

    :param data: Lista de diccionarios, donde cada uno puede contener varias claves con listas asociadas.
    :param claves_a_convertir: Lista de claves cuyo valor debe ser convertido.
    :return: La misma lista de diccionarios con los valores convertidos.
    """
    for categoria_dict in data:
        for categoria, lista_diccionarios in categoria_dict.items():
            for diccionario in lista_diccionarios:
                for clave in claves_a_convertir:
                    if clave in diccionario:
                        diccionario[clave] = revertir_numero(diccionario[clave])
    return data



##################################################
#########         FUNCTIONALITY         ##########
##################################################

@dash.callback(
    [
        Output("input-importe-credito-simulacion", "value"),
        Output("dropdown-tipo-cliente-simulacion", "value"),
        Output("dropdown-grupo-economico-simulacion", "value"),
        Output("dropdown-divisa-ingresos-simulacion", "value"),
        Output("dropdown-plazo-credito-simulacion", "value"),
        Output("input-tipo-simulacion", "value"),
        Output("input-margen-simulacion", "value"),
        Output("dropdown-modalidad_interes-simulacion", "value"),
        Output("input-nombre-simulacion", "value"),
        Output("input-contrato-simulacion", "value"),
        Output("input-MC-simulacion", "value"),
        Output("input-SO-simulacion", "value"),
        Output("input-LP-simulacion", "value"),
        Output("input-colaterales-simulacion", "value")
    ],
    [
        Input("data-dropdowns-options", "data"),        # código de cliente / contrato / colaterales
        State("store-selection-initial-option", "data"),      
    ]
)
def actualizar_parametros_credito(parametros_simulacion, value_selection):

    current_app.logger.info("ACTUALIZANDO PARAMETROS DE CRÉDITO") 

    client_id = parametros_simulacion.get('dni_selected', [])

    if value_selection == 'ficticia':

        current_app.logger.info('ENTRA COMO SI FUERA FICTICIA')
        return (None, None, None, None, None, None, None, None, None, None, None, None, None, None)
    
    elif value_selection == 'existente':

        current_app.logger.info('ENTRA COMO SI FUERA EXISTENTE')        

        contract_id = parametros_simulacion.get('contract_selected', [])
        collateral_id = parametros_simulacion.get('portfolio_selected', [])  

        # Llamadas a funciones

        tipo_cliente = get_tipo_cliente(client_id)
        grupo_economico = get_grupo_economico(client_id)
        divisa_ingresos = get_divisa_ingresos(client_id)
        datos_credito = get_datos_credito(contract_id)
        datos_colateral = get_datos_colateral(collateral_id)
        valor_colaterales = " / ".join(datos_colateral) 

        # Extraemos valores del contrato
        importe_credito = datos_credito.get("importe_credito_euros") if datos_credito else None
        plazo_credito = datos_credito.get("plazo_credito") if datos_credito else None
        tipo_credito = (datos_credito.get("tipo_credito") * 100) if datos_credito and datos_credito.get("tipo_credito") is not None else None
        margen_credito = (datos_credito.get("margen_credito") * 100) if datos_credito and datos_credito.get("margen_credito") is not None else 0
        tipo_credito = tipo_credito - margen_credito
        modalidad_interes = datos_credito.get("modalidad_interes") if datos_credito else None
        nombre_simulacion = None

        contrato_simulacion = datos_credito.get("contract_number") if datos_credito else None

        margin_call = formatear_numero_europeo(datos_credito.get("margin_call") * 100 if datos_credito.get("margin_call") is not None else None)
        stop_out = formatear_numero_europeo(datos_credito.get("stop_out") * 100 if datos_credito.get("stop_out") is not None else None)

        valuation_limit = formatear_numero_europeo(
            datos_credito.get("valuation_limit") if datos_credito else None,
            decimales=3
        )

        return (
            importe_credito,
            tipo_cliente,
            grupo_economico,
            divisa_ingresos,
            plazo_credito,
            tipo_credito,
            margen_credito,
            modalidad_interes,
            nombre_simulacion,
            contrato_simulacion,
            margin_call,
            stop_out,
            valuation_limit,
            valor_colaterales
        )
    
    elif value_selection == 'previa':

        simulacion_id = parametros_simulacion.get('portfolio_selected', [])

        datos_simulacion = get_datos_simulacion(simulacion_id)

        tipo_cliente = datos_simulacion.get("tipo_cliente") if datos_simulacion else None
        grupo_economico = datos_simulacion.get("grupo_economico") if datos_simulacion else None
        divisa_ingresos = datos_simulacion.get("divisa_ingresos") if datos_simulacion else None
        importe_credito = datos_simulacion.get("importe_credito_euros") if datos_simulacion else None
        plazo_credito = datos_simulacion.get("plazo_credito") if datos_simulacion else None
        tipo_credito = datos_simulacion.get("tipo_credito") if datos_simulacion else None
        margen_credito = datos_simulacion.get("margen_credito") if datos_simulacion else None
        modalidad_interes = datos_simulacion.get("modalidad_interes") if datos_simulacion else None

        nombre_simulacion = datos_simulacion.get("nombre_simulacion") if datos_simulacion else None
        contrato_simulacion = None

        if nombre_simulacion:
            antes, sep, despues = nombre_simulacion.partition("_")
            if sep:  
                contrato_simulacion = antes          
                nombre_simulacion = despues         
            else:
                contrato_simulacion = None  
        
        if contrato_simulacion != 'None':
            
            datos_contrato_previa = get_datos_credito_simulacion_previa(contrato_simulacion)

            margin_call = formatear_numero_europeo(datos_contrato_previa.get("margin_call") * 100 if datos_contrato_previa.get("margin_call") is not None else None)
            stop_out = formatear_numero_europeo(datos_contrato_previa.get("stop_out") * 100 if datos_contrato_previa.get("stop_out") is not None else None)

            valuation_limit = formatear_numero_europeo(
                datos_contrato_previa.get("valuation_limit") if datos_contrato_previa else None,
                decimales=3
            )

        else:

            margin_call = None
            stop_out = None
            valuation_limit = None

        collateral_id = get_colaterales_simulacion(simulacion_id)
        datos_colateral = get_datos_colateral(collateral_id)
        valor_colaterales = " / ".join(datos_colateral)

        return (
            importe_credito,
            tipo_cliente,
            grupo_economico,
            divisa_ingresos,
            plazo_credito,
            tipo_credito,
            margen_credito,
            modalidad_interes,
            nombre_simulacion,
            contrato_simulacion,
            margin_call,
            stop_out,
            valuation_limit,
            valor_colaterales
        )



@dash.callback(
    [
        *([Output(out_id, "value") for out_id in simulacion_output_fields]),
        Output("store-df-calculos", "data"),
        Output("input-tipo-simulacion", "disabled"),
        Output("input-margen-simulacion", "disabled"),
    ],
    State("store-selected-rows-simulacion", "data"),
    [Input(in_id, "value") for in_id in simulacion_input_fields] + [Input("data-dropdowns-options", "data")],
)
def actualizar_resultados(selected_rows_data, *inputs):

    tipo_disabled = False
    margen_disabled = False
    
    # Funciones para clasificar activos #

    def seleccionar_caracteristica_RF(row, tabla_datos):

        vencimiento = calcular_vencimiento(row)
        rating = row['rating']

        try:
            ltv = tabla_datos.loc[rating, vencimiento]

        except KeyError:
            ltv = 0

        return ltv
    
    def calcular_vencimiento(row):

        current_date = datetime.now().date()   

        if isinstance(row['vencimiento'], str):

            vencimiento_date = datetime.strptime(row['vencimiento'], '%Y-%m-%d').date()

        else:
            vencimiento_date = row['vencimiento']

        
        if vencimiento_date is None:

            vencimiento_dias = 5000

        else:
            
            vencimiento_dias = (vencimiento_date - current_date).days



        if vencimiento_dias <= 0:

            return 'Efectivo'
        
        elif 0 < vencimiento_dias <= 365:
            return '< 1 año'
        
        elif 365 < vencimiento_dias <= 365 * 3:
            return '1<x<3'
        
        elif 365 * 3 < vencimiento_dias <= 365 * 5:
            return '3<x<5'
        
        elif 365 * 5 < vencimiento_dias <= 365 * 10:
            return '5<x<10'
        
        else:
            return '10<x o perpetua'
        
    # Cálculo output simulador #

    importe_minimo_PYME = 2500000
    parametros_simulacion = inputs[-1] 
    otros_inputs = inputs[:-1]

    contract_id = parametros_simulacion.get('contract_selected', [])
    collateral_id = parametros_simulacion.get('portfolio_selected', []) 

    importe_credito, tipo_cliente, grupo_economico, divisa_ingresos, plazo_credito, tipo, margen, modalidad_interes, contrato_credito = otros_inputs

    if not contract_id:
        dispuesto = get_dispuesto_credito_by_contract_number(contrato_credito)  # Por si estoy en una simulación ficticia, donde no tengo contrato para traer un dispuesto
    else:  
        dispuesto = get_dispuesto_credito(contract_id)



    # Obtenemos matriz de activos financieros y sus características #
    lista_instrumentos = []
    for clase, registros in selected_rows_data.items():
        if registros:
            df_tipo = pd.DataFrame(registros)
            lista_instrumentos.append(df_tipo)

    # Comprobamos que existan activos como garantía #
    if not lista_instrumentos:
        current_app.logger.info("La simulación no contiene garantía alguna")
        return [dash.no_update] * len(simulacion_output_fields) + [dash.no_update] + [dash.no_update] + [dash.no_update]
    
    df_seleccion = pd.DataFrame()
    df_seleccion = pd.concat(lista_instrumentos, ignore_index=True)

    df_seleccion = revertir_formato_europeo_columna(df_seleccion, "Valor mercado")
    df_seleccion = revertir_formato_europeo_columna(df_seleccion, "Títulos pignorados")
    df_seleccion = revertir_formato_europeo_columna(df_seleccion, "Número títulos")
    df_seleccion = revertir_formato_europeo_columna(df_seleccion, "Valor posición")


    """
    Recuperamos el precio que da Singular para aquellos activos que tengamos en la base de datos
    """  
    df_calculos = pd.DataFrame()

    df_calculos['Isin'] = df_seleccion['isin']
    df_calculos['VtL'] = np.nan
    df_calculos['LtV'] = np.nan
    df_calculos['MC'] = np.nan
    df_calculos['SO'] = np.nan
    df_calculos['1-hc_volatilidad'] = np.nan
    df_calculos['1-hc_regulatorio'] = np.nan
    df_calculos['Valor Posición'] = df_seleccion['Valor posición']

    # Identificamos activos
    efectivo_mask = df_seleccion['desc_tipo_instrumento'].str.contains('Cash - Otro', case=False, na=False)
    fondo_mask = df_seleccion['desc_tipo_instrumento'].str.contains('Fondo', case=False, na=False)
    bono_mask = df_seleccion['desc_tipo_instrumento'].str.contains('Renta Fija|Renta Fija - Otro|Titulización', case=False, na=False)
    accion_mask = df_seleccion['desc_tipo_instrumento'].str.contains('Renta Variable|Renta Variable - Otro', case=False, na=False)

    resultado_valor_cartera = df_calculos['Valor Posición'].sum()
    df_calculos['Peso Cartera'] = df_calculos['Valor Posición'] / resultado_valor_cartera

    

    """ SE CALCULA EL VTL PARA LOS INSTRUMENTOS """

    # Cálculo LtV / VtL  - Fondos - Se compara HC Volatilidad con HC Regulatorio #

    # Fondos con elegibilidad negativa (LtV = 0 & VtL = 0).

    mask_elegibilidad_negativa = fondo_mask & df_seleccion['elegibilidad'] <= 0
    df_calculos.loc[mask_elegibilidad_negativa, 'LtV'] = 0

    # Fondos con volatilidad & elegibilidad postiva

    mask_hc_volatilidad = fondo_mask & df_seleccion['volatilidad'].notna() & df_seleccion['elegibilidad'] > 0

    df_calculos.loc[mask_hc_volatilidad, '1-hc_volatilidad'] = 1 / (1 + 4 * (df_seleccion.loc[mask_hc_volatilidad, 'volatilidad']))
    df_calculos.loc[fondo_mask, '1-hc_regulatorio'] = (df_seleccion.loc[fondo_mask, 'elegibilidad'] - ((df_seleccion.loc[fondo_mask, 'haircut_vol'] + df_seleccion.loc[fondo_mask, 'haircut_div']).clip(upper=1))).clip(lower=0)

    cond_1 = df_calculos.loc[mask_hc_volatilidad, '1-hc_regulatorio'] < df_calculos.loc[mask_hc_volatilidad, '1-hc_volatilidad']
    cond_2 = df_calculos.loc[mask_hc_volatilidad, '1-hc_volatilidad'] > 0.95

    LtV_values = np.where(
        cond_1,
        df_calculos.loc[mask_hc_volatilidad, '1-hc_regulatorio'] * 0.97,
        np.where(cond_2, 0.95, df_calculos.loc[mask_hc_volatilidad, '1-hc_volatilidad'])
    )

    df_calculos.loc[mask_hc_volatilidad, 'LtV'] = LtV_values

    # Fondos sin volatilidad & elegibilidad postiva
    mask_no_vol = fondo_mask & df_seleccion['volatilidad'].isna() & df_seleccion['elegibilidad'] > 0
    df_calculos.loc[mask_no_vol, 'LtV'] = df_calculos.loc[mask_no_vol, '1-hc_regulatorio'] * 0.97

    # VtL

    mask_fondo_ltv_cero = fondo_mask & (df_calculos['LtV'] == 0)
    mask_fondo_ltv_pos = fondo_mask & (df_calculos['LtV'] != 0) & df_calculos['LtV'].notna()

    df_calculos.loc[mask_fondo_ltv_cero, 'VtL'] = 0
    df_calculos.loc[mask_fondo_ltv_pos, 'VtL'] = 1 / df_calculos.loc[mask_fondo_ltv_pos, 'LtV']

      # Cálculo LtV  - Renta Fija #
    df_calculos.loc[bono_mask, 'LtV'] = df_seleccion.loc[bono_mask].apply(
        lambda row: seleccionar_caracteristica_RF(row, df_gubernamental) 
        if row['desc_bono'] == 'Gubernamental' 
        else seleccionar_caracteristica_RF(row, df_corporate),
        axis=1
    )

    # Cálculo LtV  - Renta Variable #
    df_calculos.loc[accion_mask, 'LtV'] = df_seleccion.loc[accion_mask, 'elegible_por'].map(df_accion['LtV'])

    # Cálculo LtV  - Efectivo #
    df_calculos.loc[efectivo_mask, 'LtV'] = 1

    """ SE CALCULA EL MARGIN CALL Y EL STOP OUT PARA LOS INSTRUMENTOS """

    # Cálculo MC - Fondos #
    df_calculos.loc[fondo_mask, 'MC'] = np.where(
    df_calculos.loc[fondo_mask, 'VtL'] != 0,
    np.where(
        df_seleccion.loc[fondo_mask, 'volatilidad'].notna() & ((df_seleccion.loc[fondo_mask, 'volatilidad']) < 0.175),
        np.where(
            (df_seleccion.loc[fondo_mask, 'volatilidad']) < 0.015,
            1 + 2 * 0.015,
            1 + 2 * (df_seleccion.loc[fondo_mask, 'volatilidad'])
        ),
        1.35
    ),
    df_seleccion.loc[fondo_mask, 'desc_clase_activo'].map(categoria_tip_MS).map(tipo_mc).fillna(1.25) # Siempre 1.25 ya que no tenemos las categorias de los fondos para mapear
    )

    # Cálculo MC - No fondos #
    df_calculos.loc[~fondo_mask, 'MC'] = df_calculos.loc[~fondo_mask, 'LtV'].map(df_MC_SO['MC'])

    # Cálculo SO - Fondos #
    df_calculos.loc[fondo_mask, 'SO'] = np.where(
    df_calculos.loc[fondo_mask, 'MC'] == 0,
    0,
    np.where(
        df_calculos.loc[fondo_mask, 'MC'] * 0.97 < 1.01,
        1.01,
        df_calculos.loc[fondo_mask, 'MC'] * 0.97
        )   
    )
    
    # Cálculo SO - No fondos #
    df_calculos.loc[~fondo_mask, 'SO'] = df_calculos.loc[~fondo_mask, 'LtV'].map(df_MC_SO['SO'])
      


    """
    BLOQUEMOS CONTENEDORES EN FUNCIÓN DEL TIPO DE INTERÉS DEL CRÉDITO

    """

    if modalidad_interes == 1:  # Fijo
        if margen not in [None, 0, ""]:
            margen = 0
        margen_disabled = True
        
    elif modalidad_interes == 4:  # No aplica
        tipo = 0
        if margen not in [None, 0, ""]:
            margen = 0
        tipo_disabled = True
        margen_disabled = True


    """
    SEPARAMOS ESTO PARA QUE PUEDAN VISUALIZARSE CAMPOS YA CALCULADOS

    """

    if margen is None and modalidad_interes is None:
        intereses_credito = 0
        resultado_tipo_interes = 0
    else:
        if margen is None:
            margen = 0

        if modalidad_interes == 1:
            margen = 0
            resultado_tipo_interes = round(tipo, 4) if tipo is not None else 0

        elif modalidad_interes == 2:
            resultado_tipo_interes = round(tipo + margen, 4) if tipo is not None and margen is not None else 0

        elif modalidad_interes == 3: 
            resultado_tipo_interes = round(tipo + margen, 4) if tipo is not None and margen is not None else 0

        elif modalidad_interes == 4:
            resultado_tipo_interes = 0

        else:
            # Por si modalidad_interes no tiene un valor esperado
            resultado_tipo_interes = 0  

    if importe_credito is None:
        importe_credito = 0

    resultado_importe_credito = round(importe_credito, 4)
    resultado_valor_cartera = round(resultado_valor_cartera, 4) if not df_calculos.empty else None
    resultado_ltv = round((df_calculos['LtV'] * df_calculos['Peso Cartera']).sum(), 4) * 100
    resultado_importe_m_prestable = round(resultado_valor_cartera * resultado_ltv / 100, 4)
    resultado_cobertura_inicial = round(resultado_valor_cartera / resultado_importe_credito, 4) * 100 if not df_calculos.empty else None
    resultado_margin_call = round((df_calculos['MC'] * df_calculos['Peso Cartera']).sum(), 4) * 100 if not df_calculos.empty else None
    resultado_stop_out = round((df_calculos['SO'] * df_calculos['Peso Cartera']).sum(), 4) * 100 if not df_calculos.empty else None
    resultado_valor_total = round(resultado_valor_cartera, 4) if not df_calculos.empty else None
    resultado_fondos = round(resultado_valor_total * df_calculos[df_seleccion['desc_tipo_instrumento'].str.contains('Fondo', case=False, na=False)]['Peso Cartera'].sum(), 4) if not df_calculos.empty else None
    resultado_bonos = round(resultado_valor_total * df_calculos[df_seleccion['desc_tipo_instrumento'].str.contains('Renta Fija|Titulización|Renta Fija - Otro', case=False, na=False)]['Peso Cartera'].sum(), 4) if not df_calculos.empty else None
    resultado_acciones = round(resultado_valor_total * df_calculos[df_seleccion['desc_tipo_instrumento'].str.contains('Renta Variable|Renta Variable - Otro', case=False, na=False)]['Peso Cartera'].sum(), 4) if not df_calculos.empty else None
    resultado_efectivo = round(resultado_valor_total * df_calculos[df_seleccion['desc_tipo_instrumento'].str.contains('Cash - Otro', case=False, na=False)]['Peso Cartera'].sum(), 4) if not df_calculos.empty else None
    
    filtro_elegible = (df_seleccion['elegibilidad'] > 0) & (df_seleccion['elegibilidad_hc'] > 0)

    valor_garantia_recortada = (
        (df_calculos.loc[filtro_elegible, 'Valor Posición'] * (df_seleccion.loc[filtro_elegible, 'elegibilidad'] - df_seleccion.loc[filtro_elegible, 'haircut_vol'] - df_seleccion.loc[filtro_elegible, 'haircut_div']))
        .sum()
    )
    
    resultado_valor_recortado = round(valor_garantia_recortada, 4) if not df_calculos.empty else None
    
    if None in [importe_credito, tipo_cliente, grupo_economico, divisa_ingresos, plazo_credito, tipo, margen]:

        # Prepara valores por defecto para los campos dependientes
        campos_cero = [0] * 6  

        # Si alguno de los resultados base no está definido, inicialízalo a 0 para evitar errores
        resultado_importe_credito = resultado_importe_credito if 'resultado_importe_credito' in locals() else 0
        resultado_importe_m_prestable = resultado_importe_m_prestable if 'resultado_importe_m_prestable' in locals() else 0
        resultado_ltv = resultado_ltv if 'resultado_ltv' in locals() else 0
        resultado_cobertura_inicial = resultado_cobertura_inicial if 'resultado_cobertura_inicial' in locals() else 0
        resultado_margin_call = resultado_margin_call if 'resultado_margin_call' in locals() else 0
        resultado_stop_out = resultado_stop_out if 'resultado_stop_out' in locals() else 0
        resultado_valor_cartera = resultado_valor_cartera if 'resultado_valor_cartera' in locals() else 0
        resultado_fondos = resultado_fondos if 'resultado_fondos' in locals() else 0
        resultado_bonos = resultado_bonos if 'resultado_bonos' in locals() else 0
        resultado_acciones = resultado_acciones if 'resultado_acciones' in locals() else 0
        resultado_efectivo = resultado_efectivo if 'resultado_efectivo' in locals() else 0
        resultado_valor_recortado = resultado_valor_recortado if 'resultado_valor_recortado' in locals() else 0

        variables = [
            resultado_importe_credito,
            resultado_importe_m_prestable,
            resultado_ltv,
            resultado_cobertura_inicial,
            resultado_margin_call,
            resultado_stop_out,
            resultado_valor_cartera,
            resultado_fondos,
            resultado_bonos,
            resultado_acciones,
            resultado_efectivo,
            resultado_valor_recortado,
        ]

        # Aplicar formateo con condicional para resultado_roe
        formateadas = [
            formatear_numero_europeo(var) if var != 'Sin consumo de capital' else var
            for var in variables
        ]

        (
            resultado_importe_credito,
            resultado_importe_m_prestable,
            resultado_ltv,
            resultado_cobertura_inicial,
            resultado_margin_call,
            resultado_stop_out,
            resultado_valor_cartera,
            resultado_fondos,
            resultado_bonos,
            resultado_acciones,
            resultado_efectivo,
            resultado_valor_recortado,
        ) = formateadas


        return [
            resultado_importe_credito,
            resultado_importe_m_prestable,
            resultado_ltv,
            resultado_cobertura_inicial,
            resultado_margin_call,
            resultado_stop_out,
            resultado_valor_cartera,
            resultado_fondos,
            resultado_bonos,
            resultado_acciones,
            resultado_efectivo,
            *campos_cero,   
            resultado_valor_recortado,
            dash.no_update,
            tipo_disabled,
            margen_disabled,  
        ]
    
    intereses_credito = importe_credito * resultado_tipo_interes / 100
    resultado_intereses_anuales = round(intereses_credito, 4)


    """ SE CALCULAN LOS APR PARA EL CONTRATO """

    # Exposición original y Disponible #
    
    # if dispuesto < 0:
        
    #     apr = 0

    # else:

    if dispuesto > 0:

        if importe_credito >= dispuesto:
            exposicion_original = importe_credito + intereses_credito
            disponible = importe_credito - dispuesto

        else:
            exposicion_original = dispuesto + intereses_credito
            disponible = 0

    else:

        exposicion_original = importe_credito + intereses_credito
        dispuesto = importe_credito
        disponible = 0


    # Cálculo ponderadores de la exposición #
    if (dispuesto + intereses_credito) > 1000000:
        ponderacion_minorista = 1
    else:
        if grupo_economico == 'Sí > 1M€': 
            ponderacion_minorista = 1
        else:
            if tipo_cliente in ["Persona física", "Pyme"]:
                ponderacion_minorista = 0.75
            else:
                ponderacion_minorista = 1


    if tipo_cliente in ["Pyme"]:
        if (dispuesto + intereses_credito) < importe_minimo_PYME:
            ponderacion_PYME = 0.7619
        else:
            ponderacion_PYME = (0.7619 * importe_minimo_PYME + ((dispuesto + intereses_credito) - importe_minimo_PYME) * 0.85) / (dispuesto + intereses_credito)
    else:
        ponderacion_PYME = 1



    if divisa_ingresos == 'Euro':
        ponderacion_divisa = 1
    else:
        ponderacion_divisa = 1.5

    if None in [exposicion_original, ponderacion_minorista, ponderacion_PYME, ponderacion_divisa]:
        raise ValueError("Una o más variables son `None`.")


    # Cálculo APR # 

    exposicion_recortada = (dispuesto + intereses_credito + disponible * 0.0) - valor_garantia_recortada

    if dispuesto > 0:
        
        if exposicion_recortada <= 0:

            apr = 0

        else:

            if dispuesto + intereses_credito - valor_garantia_recortada <= 0:
                    
                exposicion_dispuesto = 0
                valor_garantia_recortada = valor_garantia_recortada - (dispuesto + intereses_credito)
                        
                exposicion_disponible = (disponible - valor_garantia_recortada) * 0.0

            else:

                exposicion_dispuesto = dispuesto + intereses_credito - valor_garantia_recortada                
                exposicion_disponible = disponible * 0.0

            apr = (exposicion_dispuesto + exposicion_disponible) * ponderacion_minorista * ponderacion_PYME * ponderacion_divisa

    else: # En la calculadora se considera la exposción al 100% del importe del crédito, ya que si el dispuesto = 0 interpretamos que se va a disponer de la totalidad de la linea de crédito

        if exposicion_recortada <= 0:

            apr = 0

        else:
                    
            exposicion_dispuesto = dispuesto + intereses_credito - valor_garantia_recortada              
            exposicion_disponible = 0

            apr = (exposicion_dispuesto + exposicion_disponible) * ponderacion_minorista * ponderacion_PYME * ponderacion_divisa

    ###############################################################################################################################################  
  
    resultado_apr = round(apr, 4)
    resultado_consumo_k = round(apr * 0.1824, 4)

    
    if importe_credito != 0:
        resultado_densidad = round((apr / importe_credito) * 100, 4) if importe_credito else None
    else:
        resultado_densidad = 0


    if plazo_credito <= 5:
        coste_fondeo = 0.022
    else:
        coste_fondeo = 0.023


    if resultado_consumo_k == 0:
        resultado_roe = 'Sin consumo de capital'

    else:
        if modalidad_interes == 1:
            resultado_roe = round((importe_credito * ((tipo / 100) - coste_fondeo) / resultado_consumo_k) * 100, 4)

        elif modalidad_interes == 2:
            resultado_roe = round(((importe_credito * (margen / 100)) / resultado_consumo_k) * 100, 4)

        elif modalidad_interes == 3:
            current_app.logger.info('Queda por definir, mixta')
            resultado_roe = round(((importe_credito * (margen / 100)) / resultado_consumo_k) * 100, 4)

        elif modalidad_interes == 4:
            resultado_roe = 0
            
        else:
            resultado_roe = 0


    df_calculos_dict = df_calculos.to_dict("records")

    # Formateo de los outputs
    variables = [
        resultado_importe_credito,
        resultado_importe_m_prestable,
        resultado_ltv,
        resultado_cobertura_inicial,
        resultado_margin_call,
        resultado_stop_out,
        resultado_valor_cartera,
        resultado_fondos,
        resultado_bonos,
        resultado_acciones,
        resultado_efectivo,
        resultado_apr,
        resultado_consumo_k,
        resultado_tipo_interes,
        resultado_intereses_anuales,
        resultado_densidad,
        resultado_roe,
        resultado_valor_recortado,
    ]

    # Aplicar formateo con condicional para resultado_roe
    formateadas = [
        formatear_numero_europeo(var) if var != 'Sin consumo de capital' else var
        for var in variables
    ]

    (
        resultado_importe_credito,
        resultado_importe_m_prestable,
        resultado_ltv,
        resultado_cobertura_inicial,
        resultado_margin_call,
        resultado_stop_out,
        resultado_valor_cartera,
        resultado_fondos,
        resultado_bonos,
        resultado_acciones,
        resultado_efectivo,
        resultado_apr,
        resultado_consumo_k,
        resultado_tipo_interes,
        resultado_intereses_anuales,
        resultado_densidad,
        resultado_roe,
        resultado_valor_recortado,
    ) = formateadas

    return [
        resultado_importe_credito,
        resultado_importe_m_prestable,
        resultado_ltv,
        resultado_cobertura_inicial,
        resultado_margin_call,
        resultado_stop_out,
        resultado_valor_cartera,
        resultado_fondos,
        resultado_bonos,
        resultado_acciones,
        resultado_efectivo,
        resultado_apr,
        resultado_consumo_k,
        resultado_tipo_interes,
        resultado_intereses_anuales,
        resultado_densidad,
        resultado_roe,
        resultado_valor_recortado,

        df_calculos_dict,
        tipo_disabled,
        margen_disabled

    ]



@dash.callback(
    Output("alerta-guardar-simulacion", "children"),
    Output("alerta-guardar-simulacion", "color"),
    Output("alerta-guardar-simulacion", "is_open"),
    [State(out_id, "value") for out_id in simulacion_output_fields] +
    [State("input-nombre-simulacion", "value")] +
    [State("store-selected-rows-simulacion", "data")] +
    [State("data-dropdowns-options", "data")] +
    [State(in_id, "value") for in_id in simulacion_input_fields] +
    [Input("boton_resultados_guardar", "n_clicks")] +
    [State("store-selection-initial-option", "data")],
    prevent_initial_call=True
)
def guardar_simulacion(*args):  
    
    *parametros, n_clicks, value_selection = args

    if not n_clicks:
        return dash.no_update

    n_outputs = len(simulacion_output_fields)
    n_inputs = len(simulacion_input_fields)
    

    parametros_output_motor = parametros[0 : n_outputs]
    parametros_output_motor = revertir_numeros_europeos(parametros_output_motor)

    nombre_simulacion = parametros[n_outputs : n_outputs + 1] 
    selected_rows = parametros[n_outputs + 1 : n_outputs + 2] 
   
    claves_a_convertir = ['Valor mercado', 'Títulos pignorados', 'Número títulos']

    selected_rows = procesar_lista_de_diccionarios(selected_rows, claves_a_convertir) 

    data_dropdowns = parametros[n_outputs + 2 : n_outputs + 3]
    data_dropdowns = data_dropdowns[0]
    parametros_simulacion = parametros[n_outputs + 3 : n_outputs + 3 + n_inputs]

    contrato = parametros_simulacion[-1]

    # Validar que el nombre de la simulación no esté vacío
    if isinstance(nombre_simulacion, list):
        nombre_simulacion = nombre_simulacion[0] if nombre_simulacion else None

    if not nombre_simulacion or str(nombre_simulacion).strip().lower() == "none":
        return "Falta añadir nombre de simulación", "danger", True

    nombre_simulaciones = get_nombre_simulaciones_existentes()

    if nombre_simulacion in nombre_simulaciones:
        return "Nombre simulación ya existente", "danger", True
    
    prefix = str(contrato).strip() if contrato else "SF"
    nombre_simulacion = f"{prefix}_{nombre_simulacion}"

    
    ################################################
    ###  Guardar datos en simulacion_resultados  ###
    ################################################

    # Mapear campos del output a los nombres de variables del modelo:
    (   importe_credito,
        importe_maximo_prestable,
        ltv_cartera,
        cobertura_inicial,
        margin_call,
        stop_out,
        valor_total,
        valor_fondos,
        valor_bonos,
        valor_acciones,
        valor_efectivo,
        apr,
        consumo_k,
        tipo,
        intereses_anuales,
        densidad,
        roe,
        valor_cartera_recortado,
    ) = parametros_output_motor
    
    (   importe_credito,
        tipo_cliente,
        grupo_economico,
        divisa_ingresos,
        plazo_credito,
        tipo,
        margen,
        modalidad_interes,
        contrato,
    ) = parametros_simulacion

    if modalidad_interes == 1:
        margen = 0

    if modalidad_interes == 4:
        tipo = 0
        margen = 0

    # Crear instancia del modelo
    simulacion = SimulacionResultados(
        simulation_name=nombre_simulacion,
        importe_credito=importe_credito,
        valor_cartera=valor_total,
        valor_fondos=valor_fondos,
        valor_bonos=valor_bonos,
        valor_acciones=valor_acciones,
        valor_efectivo=valor_efectivo,
        valor_recortado_cartera = valor_cartera_recortado,
        importe_maximo_prestable = importe_maximo_prestable,
        ltv_cartera=ltv_cartera,
        cobertura_inicial=cobertura_inicial,
        margin_call=margin_call,
        stop_out=stop_out,
        apr=apr,
        consumo_k=consumo_k,
        tipo=tipo,
        intereses_anuales=intereses_anuales,
        densidad=densidad,
        roe=roe,
        tipo_cliente = tipo_cliente,
        grupo_economico = grupo_economico,
        divisa_ingresos = divisa_ingresos,
        plazo_credito = plazo_credito,
        margen = margen,
        modalidad_interes = modalidad_interes,
    )

    try:
        db.session.add(simulacion)
        db.session.commit()
        current_app.logger.info(f"Simulación guardada con id: {simulacion.id}")
    except Exception as e:
        db.session.rollback()
        current_app.logger.error("Error guardando la simulación:", e)

    ###########################################
    ###  Guardar datos en simulacion_isins  ###
    ###########################################

    if selected_rows and len(selected_rows) > 0:
        filas = selected_rows[0]   
        tipos_activos = ['Fondos', 'Bonos', 'Acciones', 'Efectivo']

    with current_app.app_context():
        for tipo in tipos_activos:
            activos = filas.get(tipo, [])
            for activo in activos:
                try:
                    # Buscar el objeto Invariante por ISIN
                    isin_obj = db.session.query(Invariante).filter_by(isin=activo.get('Isin')).first() 

                    if not isin_obj:
                        current_app.logger.info(f"No se encontró Invariante para ISIN {activo.get('Isin')}, se omite")
                        continue

                    sim_isin = SimulacionIsins(
                        id_simulacion=simulacion.id,  
                        isin=isin_obj.isin,                
                        numero_titulos=activo.get('Número títulos', 0),          
                        titulos_pignorados=activo.get('Títulos pignorados', 0)
                    )
                    db.session.add(sim_isin)
                except Exception as e:
                    current_app.logger.error(f"Error creando SimulacionIsins para {activo.get('Isin')}: {e}")

        try:
            db.session.commit()
            current_app.logger.info(f"Títulos pignorados guardados para simulación id={simulacion.id}")
        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Error guardando Títulos pignorados: {e}")


    ###########################################
    ##  Guardar datos en simulacion_cartera  ##
    ###########################################

    with current_app.app_context():  
        try:
            
            if value_selection == 'existente':
                
                dni_cliente = data_dropdowns.get("dni_selected", [])
                colaterales = data_dropdowns.get("portfolio_selected", [])

                if isinstance(colaterales, list):
                    for col_id in colaterales:
                        nueva_cartera = SimulacionCartera(
                            id_simulacion = simulacion.id,
                            id_cartera = col_id,
                            id_cliente = dni_cliente,
                        )
                        db.session.add(nueva_cartera)
                else:
                    # Si por alguna razón no es lista, lo tratamos como valor único
                    nueva_cartera = SimulacionCartera(
                        id_simulacion=simulacion.id,
                        id_cartera=colaterales
                    )
                    db.session.add(nueva_cartera)

            elif value_selection == 'previa':
                
                dni_cliente = data_dropdowns.get("dni_selected", [])
                simulacion_id = data_dropdowns.get("portfolio_selected", [])

                colaterales = get_colaterales_simulacion(simulacion_id)

                if isinstance(colaterales, list):
    
                    for col_id in colaterales:
                        nueva_cartera = SimulacionCartera(
                            id_simulacion = simulacion.id,
                            id_cartera = col_id,
                            id_cliente = dni_cliente,
                        )
                        db.session.add(nueva_cartera)
                else:

                    nueva_cartera = SimulacionCartera(
                        id_simulacion=simulacion.id,
                        id_cartera=colaterales
                    )
                    db.session.add(nueva_cartera)
            
            db.session.commit()
            current_app.logger.info(f"Guardadas relaciones Simulación–Cartera para simulación {simulacion.id}")

        except Exception as e:
            db.session.rollback()
            current_app.logger.error("Error guardando SimulacionCartera:", e)
    
    return "Simulación guardada correctamente", "success", True


@dash.callback(
    Output("url", "pathname"),
    Input("boton_resultados_salir", "n_clicks"),
    prevent_initial_call=True
)
def salir_simulacion(n_clicks):
    if n_clicks:
        return "/simulador"  
    return dash.no_update


@dash.callback(
    [
        Output("contenedor-calculos", "children"),
        Output("store-visible-tabla", "data")
    ],
    [
        Input("boton_resultados_mostrar", "n_clicks")
    ],
    [
        State("store-df-calculos", "data"),
        State("store-visible-tabla", "data"),
    ],
    prevent_initial_call=True,
)
def mostrar_ocultar_resultados(n_clicks, df_calculos_dict, visible_actual):
    if n_clicks is None or df_calculos_dict is None:
        raise dash.exceptions.PreventUpdate

    visible_nuevo = not visible_actual

    if visible_nuevo:

        df = pd.DataFrame(df_calculos_dict)

        # Multiplicar por 100 todos los datos salvo las columnas 'Isin' y 'Valor Posición'
        columnas_excluidas = ['Isin', 'Valor Posición']
        for col in df.columns:
            if col not in columnas_excluidas:
                # Solo multiplicar si la columna es numérica para evitar errores
                if pd.api.types.is_numeric_dtype(df[col]):
                    df[col] = df[col] * 100

        # Aplicar formateo
        for col in df.columns:
            if col.lower() != "isin":
                df[col] = df[col].apply(formatear_numero_europeo)

        estilo_tabla = table_props()
        estilo_tabla["style_table"] = {"overflowX": "auto", "overflowY": "auto", "maxWidth": "100%", "maxHeight": "400px"}
        estilo_tabla["style_cell"] = {**estilo_tabla["style_cell"], "textAlign": "right", "whiteSpace": "normal", "height": "auto"}
        estilo_tabla["style_cell_conditional"] = [
            {"if": {"column_id": "Isin"}, "textAlign": "left", "fontWeight": 600, "minWidth": "120px"},
        ]

        tabla = dash_table.DataTable(
            columns=[{"name": c, "id": c} for c in df.columns],
            data=df.to_dict("records"),
            page_size=10,
            fixed_columns={"headers": True, "data": 1},
            **estilo_tabla,
        )
        return html.Div(tabla, className="table-card"), visible_nuevo
    else:
        # Ocultar tabla
        return "", visible_nuevo



@dash.callback(
    [
        Output("input-margin-call-resultado-simulacion", "style"),
        Output("input-stop-out-resultado-simulacion", "style"),
        Output("input-importe-maximo-prestable-simulacion", "style"),
        Output("input-valor-total-resultado-simulacion", "style"),
        Output("input-importe-credito-resultado-simulacion", "style"),
    ],
    [
        Input("input-margin-call-resultado-simulacion", "value"),
        Input("input-stop-out-resultado-simulacion", "value"),
        Input("input-importe-maximo-prestable-simulacion", "value"),
        Input("input-importe-credito-resultado-simulacion", "value"),
        Input("input-valor-total-resultado-simulacion", "value"),
        Input("input-importe-credito-resultado-simulacion", "value"),
    ],
)
def actualizar_estilos(margin_call, stop_out, importe_m_prestable, importe_credito, valor_total, _):
    def estilo_rojo_granate(valor, comparar=None):
        try:
            if valor is None or valor == "":
                return {}
            val_float = float(str(valor).replace(".", "").replace(",", "."))
            if comparar is not None:
                comp_float = float(str(comparar).replace(".", "").replace(",", "."))
                if val_float < comp_float:
                    return {
                        "backgroundColor": "var(--danger-soft)", 
                        "fontWeight": "bold",
                        "color": "var(--danger)",  
                    }
                else:
                    return {}
            else:
                if val_float < 100:
                    return {
                        "backgroundColor": "var(--danger-soft)",
                        "fontWeight": "bold",
                        "color": "var(--danger)",
                    }
                else:
                    return {}
        except Exception:
            return {}

    def safe_float(valor):
        try:
            if valor is None or valor == "":
                return None
            return float(str(valor).replace(".", "").replace(",", "."))
        except Exception:
            return None

    style_margin_call = estilo_rojo_granate(margin_call)
    style_stop_out = estilo_rojo_granate(stop_out)
    style_importe_m_prestable = estilo_rojo_granate(importe_m_prestable, importe_credito)

    # Calcular ratio valor_total / importe_credito
    val_total = safe_float(valor_total)
    imp_credito = safe_float(importe_credito)
    margin = safe_float(margin_call)
    stop = safe_float(stop_out)

    ratio = None
    if val_total is not None and imp_credito and imp_credito != 0:
        ratio = (val_total / imp_credito) * 100

    # Definir estilo para valor_total e importe_credito según ratio comparado con margin_call y stop_out
    def estilo_amarillo_rojo_por_ratio(ratio, margin_call, stop_out):
        if ratio is None or margin_call is None or stop_out is None:
            return {}

        if stop_out <= ratio < margin_call:
            return {
                "backgroundColor": "var(--warning-soft)", 
                "fontWeight": "bold",
                "color": "var(--warning)",  
            }
        elif ratio < stop_out:
            return {
                "backgroundColor": "var(--danger-soft)",  
                "fontWeight": "bold",
                "color": "var(--danger)",  
            }
        else:
            return {}

    style_valor_total = estilo_amarillo_rojo_por_ratio(ratio, margin, stop)
    style_importe_credito = estilo_amarillo_rojo_por_ratio(ratio, margin, stop)

    return style_margin_call, style_stop_out, style_importe_m_prestable, style_valor_total, style_importe_credito
  


@dash.callback(
    Output("url", "href", allow_duplicate=True),
    Input({"type": "breadcrum-simulador", "index": ALL}, "n_clicks"),
    State({"type": "breadcrum-simulador", "index": ALL}, "title"),
    State("store-selection-initial-option", "data"),  # <- añadimos el state
    prevent_initial_call=True,
)
def navegar_desde_breadcrumb(n_clicks_list, titles, selection_type):
    if not n_clicks_list or not titles:
        raise dash.exceptions.PreventUpdate

    clicked_indices = [i for i, n in enumerate(n_clicks_list) if n]
    if not clicked_indices:
        raise dash.exceptions.PreventUpdate

    idx = clicked_indices[-1]
    destino = titles[idx]  # el title de tu botón es la URL de destino, p.ej. "/simulador/instrumentos"
    if not destino:
        raise dash.exceptions.PreventUpdate

    # Si el destino es Selección Instrumentos, añade ?type y resume=1
    if destino.rstrip("/") == "/simulador/instrumentos":
        # valor por defecto prudente si por lo que sea no hubiera state
        t = selection_type or "ficticia"
        # resume=1 para no perder la selección
        return f"/simulador/instrumentos?type={t}&resume=1"

    return destino



ratings_nivel_0 = ["aaa", "Aaa", "AAA"]
ratings_nivel_1 = [
    "Aa1", "Aa2", "Aa3", "AA+", "AA", "AA-", "A-1+", "(P)Aa1",
    "(P)Aa2", "(P)Aa3", "(P)Aaa", "(P)P-1", "a-1", "A1+", "a-1+", "AA(cl)",
    "AA(dom)", "AA-(pol)", "AA(RU)", "AA+(arg)", "AA+(cl)", "AA+(gtm)",
    "Aa1(cr)", "Aa2(cr)", "Aa2.za", "AAA(arg)", "AAA(cl)", "AAA(col)",
    "AAA(ken)", "AAA(mex)", "AAA(pan)", "AAA(RU)", "AAA(tha)", "AAAp",
    "AAAspc", "CARE AAA (Is)", "CCR AA+", "F1", "F1+", "F1+(mex)", "HR AA-",
    "idAA-", "idAAA", "IND AA", "IND AA+", "IND AAA", "IrAAA", "P-1",
    "SGL-1", "twAA+", "VMIG 1", "AA (low)", "aa1", "AA2", "aa2",
    "aa3", "Aa3(cr)"
]
ratings_nivel_2 = [
    "A1", "A2", "A3", "P-2", "A+", "A", "A-", "F1", "A-1",
    "(P)A2", "(P)P-2", "A (low)", "A-(EXP)", "A(idn)", "A(mex)", "A+(cl)",
    "A1(cr)", "A1.tr", "a-2", "A2(cr)", "A3(cr)", "F2", "HR A", "idA+",
    "IND A1+", "J-1+", "SGL-2", "twA", "(P)A1", "(P)A3", "A (high)",
    "a1", "a2", "a3"
]
ratings_nivel_3 = [
    "Baa1", "Baa2", "Baa3", "P-3", "BBB+", "BBB", "BBB-", "F2", "F3",
    "A-2", "(P)Baa2", "(P)Baa3", "(P)P-3", "Baa1(cr)",
    "Baa2(cr)", "Baa3(cr)", "BBB (low)", "idBBB", "IND BBB",
    "R-1 (low)", "SGL-3", "(P)Baa1", "baa1", "baa2", "baa3", "BBB (high)"
]


data_gubernamental = {
    'Rating': ratings_nivel_0 + ratings_nivel_1 + ratings_nivel_2 + ratings_nivel_3,
    'Efectivo': [1] * (len(ratings_nivel_0) + len(ratings_nivel_1) + len(ratings_nivel_2) + len(ratings_nivel_3)), # 1 a los bonos vencidos, actúan como cash
    '< 1 año': [],
    '1<x<3': [],
    '3<x<5': [],
    '5<x<10': [],
    '10<x o perpetua': []
}

# Valores por nivel
valores_gubernamental = {
    0: {'< 1 año': 0.95, '1<x<3': 0.85, '3<x<5': 0.80, '5<x<10': 0.75, '10<x o perpetua': 0},
    1: {'< 1 año': 0.90, '1<x<3': 0.80, '3<x<5': 0.75, '5<x<10': 0.70, '10<x o perpetua': 0},
    2: {'< 1 año': 0.90, '1<x<3': 0.80, '3<x<5': 0.75, '5<x<10': 0.70, '10<x o perpetua': 0},
    3: {'< 1 año': 0.85, '1<x<3': 0.75, '3<x<5': 0.70, '5<x<10': 0.60, '10<x o perpetua': 0},
}

for nivel, lista in [(0, ratings_nivel_0), (1, ratings_nivel_1), (2, ratings_nivel_2), (3, ratings_nivel_3)]:
    for _ in lista:
        for venc in ['< 1 año', '1<x<3', '3<x<5', '5<x<10', '10<x o perpetua']:
            data_gubernamental[venc].append(valores_gubernamental[nivel][venc])

df_gubernamental = pd.DataFrame(data_gubernamental)
df_gubernamental.set_index('Rating', inplace=True)


data_corporate = {
    'Rating': ratings_nivel_0 + ratings_nivel_1 + ratings_nivel_2 + ratings_nivel_3,
    'Efectivo': [1] * (len(ratings_nivel_0) + len(ratings_nivel_1) + len(ratings_nivel_2) + len(ratings_nivel_3)), # 1 a los bonos vencidos, actúan como cash
    '< 1 año': [],
    '1<x<3': [],
    '3<x<5': [],
    '5<x<10': [],
    '10<x o perpetua': []
}

valores_corporate = {
    0: {'< 1 año': 0.90, '1<x<3': 0.80, '3<x<5': 0.75, '5<x<10': 0.70, '10<x o perpetua': 0},
    1: {'< 1 año': 0.85, '1<x<3': 0.75, '3<x<5': 0.70, '5<x<10': 0.65, '10<x o perpetua': 0},
    2: {'< 1 año': 0.80, '1<x<3': 0.70, '3<x<5': 0.65, '5<x<10': 0.60, '10<x o perpetua': 0},
    3: {'< 1 año': 0.75, '1<x<3': 0.65, '3<x<5': 0.60, '5<x<10': 0.55, '10<x o perpetua': 0},
}

for nivel, lista in [(0, ratings_nivel_0), (1, ratings_nivel_1), (2, ratings_nivel_2), (3, ratings_nivel_3)]:
    for _ in lista:
        for venc in ['< 1 año', '1<x<3', '3<x<5', '5<x<10', '10<x o perpetua']:
            data_corporate[venc].append(valores_corporate[nivel][venc])


df_corporate = pd.DataFrame(data_corporate)
df_corporate.set_index('Rating', inplace=True)


data_accion = {
    'Índice' : [
        "Índice", "Índice - No Principal", "Mercado - No Principal", "Mercado", "N.E.", "T.A.NE."],
    'LtV' : [0.6, 0.6, 0.5, 0.5, 0, 0]
}

df_accion = pd.DataFrame(data_accion)
df_accion.set_index('Índice', inplace=True)


categoria_tip_MS = {
    "Alt - Arbitraje de deuda": "A",
    "Alt - Event Driven": "B",
    "Alt - Long/Short RV Europa": "B",
    "Alt - Long/Short RV Global": "F",
    "Alt - Long/Short RV RU": "A",
    "Alt - Market Neutral - RV": "B",
    "Alt - Multiestrategia": "B",
    "Alt - Volatilidad": "B",
    "Alternatives Macro Trading USD": "C",
    "Alternativo Market Neutral - RV USD": "B",
    "Alternativo Multiestrategia USD": "B",
    "EUR Deuda Subordinada": "B",
    "Inmobiliario - Indirecto Europa": "D",
    "Materias Primas - Diversificado": "C",
    "Materias Primas - Metales Preciosos": "E",
    "Mercado Monetario CHF": "B",
    "Mercado Monetario Corto Plazo EUR": "A",
    "Mercado Monetario Corto Plazo GBP": "B",
    "Mercado Monetario Corto Plazo USD": "B",
    "Mercado Monetario EUR": "A",
    "Mercado Monetario Otros": "C",
    "Mercado Monetario USD": "B",
    "Mixtos Agresivos  EUR - Global": "C",
    "Mixtos Agresivos EUR": "C",
    "Mixtos Agresivos USD": "C",
    "Mixtos Defensivos EUR": "B",
    "Mixtos Defensivos EUR - Global": "B",
    "Mixtos Defensivos GBP": "B",
    "Mixtos Defensivos USD": "B",
    "Mixtos Flexibles EUR": "B",
    "Mixtos Flexibles EUR - Global": "B",
    "Mixtos Flexibles GBP": "B",
    "Mixtos Gran China": "D",
    "Mixtos Moderadamente Defensivos GBP": "B",
    "Mixtos Moderados EUR": "B",
    "Mixtos Moderados EUR - Global": "B",
    "Mixtos Moderados USD": "C",
    "Mixtos Otros": "B",
    "Otros": "F",
    "Renta Fija Global Bonos Ligados a la Inflación": "B",
    "Renta Fija Global Bonos Ligados a la Inflación - EUR Cubierto": "B",
    "Renta Fija Global Bonos Ligados a la Inflación - USD Cubierto": "B",
    "RF Bonos Alto Rendimiento EUR": "A",
    "RF Bonos Alto Rendimiento Global": "B",
    "RF Bonos Alto Rendimiento USD": "B",
    "RF Bonos Ligados Inflación EUR": "B",
    "RF Convertibles Global - EUR Cubierto": "B",
    "RF Convertibles Global - USD Cubierto": "C",
    "RF Deuda A Plazo Fijo": "A",
    "RF Deuda Corporativa Corto Plazo EUR": "A",
    "RF Deuda Corporativa Corto Plazo USD": "B",
    "RF Deuda Corporativa EUR": "B",
    "RF Deuda Corporativa Global": "B",
    "RF Deuda Corporativa Global - USD Cubierto": "B",
    "RF Deuda Corporativa Global Emergente": "B",
    "RF Deuda Corporativa USD": "B",
    "RF Deuda Pública Corto Plazo - USD": "B",
    "RF Deuda Pública Corto Plazo EUR": "A",
    "RF Deuda Pública EUR": "B",
    "RF Deuda Pública USD": "B",
    "RF Diversificada Corto Plazo EUR": "A",
    "RF Diversificada Corto Plazo USD": "B",
    "RF Diversificada EUR": "B",
    "RF Diversificada USD": "B",
    "RF Flexible EUR": "A",
    "RF Flexible Global": "B",
    "RF Flexible Global-EUR Cubierto": "B",
    "RF Flexible Global-GBP Cubierto": "B",
    "RF Flexible Global-USD Cubierto": "B",
    "RF Flexible USD": "A",
    "RF Global": "B",
    "RF Global - EUR Cubierto": "B",
    "RF Global - USD Cubierto": "B",
    "RF Global Emergente": "B",
    "RF Global Emergente - Moneda Local": "C",
    "RF Largo Plazo EUR": "C",
    "RF Otros": "A",
    "RF Ultra Corto Plazo EUR": "A",
    "RV Alemania Cap. Grande": "C",
    "RV Asia (ex-Japón)": "D",
    "RV Asia Pacífico (ex-Japón)": "D",
    "RV Asia Pacífico (incl. Japón)": "C",
    "RV Brasil": "E",
    "RV China": "F",
    "RV China - A Shares": "E",
    "RV España": "D",
    "RV Europa Alto Dividendo": "C",
    "RV Europa Cap. Flexible": "D",
    "RV Europa Cap. Grande Blend": "C",
    "RV Europa Cap. Grande Growth": "C",
    "RV Europa Cap. Grande Value": "C",
    "RV Europa Cap. Mediana": "D",
    "RV Europa Cap. Pequeña": "D",
    "RV Europa ex-RU Cap. Grande": "C",
    "RV Global  Cap. Flexible": "D",
    "RV Global Alto Dividendo": "C",
    "RV Global Cap. Grande Blend": "C",
    "RV Global Cap. Grande Growth": "C",
    "RV Global Cap. Grande Value": "C",
    "RV Global Cap. Pequeña y Mediana": "D",
    "RV Global Emergente": "C",
    "RV Global Emergente Cap. Peq/Med": "C",
    "RV Global Mercados Frontera": "C",
    "RV Gran China": "E",
    "RV India": "D",
    "RV Japón Cap. Flexible": "C",
    "RV Japón Cap. Grande": "C",
    "RV Japón Cap. Med/Peq": "C",
    "RV Latinoamérica": "D",
    "RV Otros": "C",
    "RV Pacífico (ex-Japón)": "D",
    "RV RU Alto Dividendo": "C",
    "RV RU Cap. Grande Blend": "C",
    "RV Sector Agricultura": "C",
    "RV Sector Agua": "D",
    "RV Sector BioTecnología": "E",
    "RV Sector Capital Riesgo": "B",
    "RV Sector Consumo": "D",
    "RV Sector Ecología": "C",
    "RV Sector Energía": "D",
    "RV Sector Energía Alternativa": "D",
    "RV Sector Finanzas": "D",
    "RV Sector Infraestructura": "D",
    "RV Sector Materiales Industriales": "D",
    "RV Sector Oro y Metales Preciosos": "F",
    "RV Sector Recursos Naturales": "D",
    "RV Sector Salud": "D",
    "RV Sector Tecnología": "D",
    "RV Suiza Cap. Grande": "D",
    "RV USA Cap. Flexible": "F",
    "RV USA Cap. Grande Blend": "D",
    "RV USA Cap. Grande Growth": "D",
    "RV USA Cap. Grande Value": "D",
    "RV USA Cap. Pequeña": "E",
    "RV USA Dividendo": "C",
    "RV Zona Euro Cap. Grande": "C",
    "RV Zona Euro Cap. Mediana": "D",
    "Trading - Apalancados/Inversos RV": "D",
    "Alt - Long/Short RV Otros": "C"
}


tipo_mc = {
    "A": 1.05,
    "B": 1.10,
    "C": 1.14,
    "D": 1.16,
    "E": 1.20,
    "F": 1.25
}


data_MC_SO = {
    'LtV' : [
        1, 0.95, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50, 0.45, 0.40, 0],
    'MC' : [1, 1.03, 1.05, 1.08, 1.10, 1.12, 1.14, 1.15, 1.16, 1.18, 1.20, 1.23, 1.25, 1.14],
    'SO' : [1, 1.01, 1.02, 1.04, 1.06, 1.09, 1.11, 1.12, 1.12, 1.14, 1.16, 1.19, 1.21, 1.11]
}

df_MC_SO = pd.DataFrame(data_MC_SO)
df_MC_SO.set_index('LtV', inplace=True)
