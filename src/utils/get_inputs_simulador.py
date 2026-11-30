from sqlalchemy import func

from src.extensions import db
from src.models.client import Client
from src.models.contract import Contract
from src.models.collateral import Collateral
from src.models.economic_group import EconomicGroup
from src.models.constants.company_type import Company
from src.models.constants.currency import Currency
from src.models.simulacion_resultados import SimulacionResultados
from src.models.simulacion_cartera import SimulacionCartera
from src.models.outstanding_balance import OutstandingBalance

from src.models.account_detail import AccountDetail
from src.models.pledged_assets import PledgedAssets
from src.models.guarantee import Guarantee
from src.models.security_price import SecurityPrice
from src.models.invariante import Invariante
from src.models.client_contract import ClientContract
from flask import current_app

def get_tipo_cliente(client_id):
    
    client_id_str = str(client_id)

    with current_app.app_context():  
        document_number = db.session.query(Client.document_number).filter(Client.id == client_id).scalar()
        
        if document_number and (document_number[0].upper() in ("X", "Y", "Z") or document_number[0].isdigit()):
            return 'Persona física'
        
        # Si no es persona física, obtenemos Company.description
        tipo_cliente = db.session.query(Company.description) \
            .join(Client, Client.company_type_id == Company.id) \
            .filter(Client.code == client_id_str).first()
        
        
    if tipo_cliente:
        return tipo_cliente[0]  
    
    else:
        tipo_cliente = 'Mediana Empresa'
        return tipo_cliente
    


def get_grupo_economico(client_id):

    with current_app.app_context():  
        # 0. Comprobar si tiene grupo económico
        grupo_obj = (
            db.session.query(EconomicGroup.description)
            .join(Client.economic_group)
            .filter(Client.id == client_id)
            .first()
        )
        
        grupo_economico = grupo_obj[0] if grupo_obj else None 
        
        if not grupo_economico:
            return 'No'
        
        # 1. Obtener todos los clientes del grupo económico
        economic_group_id_subq = (
            db.session.query(Client.economic_group_id)
            .filter(Client.id == client_id)
            .scalar()
        )

        ids_clients_subq = (
            db.session.query(Client.id)
            .filter(Client.economic_group_id == economic_group_id_subq)
            .all()
        )
        client_ids = [c[0] for c in ids_clients_subq]

        if not client_ids:
            return 'No'

        # 2. Obtener contratos activos de los clientes del grupo
        filtered_contracts_subq = (
            db.session.query(ClientContract.contract_id)
            .join(Contract, ClientContract.contract_id == Contract.id)
            .filter(
                ClientContract.client_id.in_(client_ids),
                Contract.status_id == 1
            )
            .all()
        )
        contract_ids = [c[0] for c in filtered_contracts_subq]

        if not contract_ids:
            return 'No'

        # 3. Último outstanding_balance por contrato
        subq = (
            db.session.query(
                OutstandingBalance.contract_id,
                OutstandingBalance.outstanding_balance,
                func.row_number()
                    .over(
                        partition_by=OutstandingBalance.contract_id,
                        order_by=OutstandingBalance.id.desc()
                    )
                    .label('rn')
            )
            .filter(OutstandingBalance.contract_id.in_(contract_ids))
        ).subquery()

        latest_outstanding = (
            db.session.query(
                subq.c.contract_id,
                subq.c.outstanding_balance,
            )
            .filter(subq.c.rn == 1)
            .all()
        )

        # Diccionario: {contract_id: outstanding_balance > 0}
        dispuestos_por_contrato = {
            row.contract_id: (row.outstanding_balance or 0)
            for row in latest_outstanding
            if row.outstanding_balance and row.outstanding_balance > 0
        }

        # 4. Datos del contrato para cálculo de intereses
        contracts_data = (
            db.session.query(
                Contract.id,
                Contract.amount_granted_euros,
                Contract.spread,
                Contract.value_of_annual_interest_rate,
                Contract.interest_rate_mode_id
            )
            .filter(Contract.id.in_(contract_ids))
            .all()
        )

        def calcular_intereses(importe_credito, margen, tipo, modalidad_interes):
            """
            Calcula intereses anuales según la lógica:
            - modalidad_interes == 1 -> usa margen
            - modalidad_interes == 2 o 3 -> usa tipo + margen
            - modalidad_interes == 4 -> 0
            - en casos nulos o inesperados devuelve 0
            """
            if margen is None and modalidad_interes is None:
                return 0

            margen_valor = margen if margen is not None else 0
            tipo_valor = tipo if tipo is not None else 0

            if modalidad_interes == 1:
                resultado_tipo_interes = margen_valor
            elif modalidad_interes in [2, 3]:
                resultado_tipo_interes = tipo_valor + margen_valor
            elif modalidad_interes == 4:
                resultado_tipo_interes = 0
            else:
                resultado_tipo_interes = 0

            return (importe_credito or 0) * resultado_tipo_interes

        intereses_por_contrato = {}
        for contract in contracts_data:
            contract_id, importe_credito, margen, tipo, modalidad_interes = contract
            intereses_por_contrato[contract_id] = calcular_intereses(
                importe_credito, margen, tipo, modalidad_interes
            )

        # 5. Saldo pignorado residencial por contrato
        saldo_pignorado_query = (
            db.session.query(
                Guarantee.contract_id,
                func.coalesce(func.sum(Collateral.appraisal_value), 0).label('saldo_pignorado_residencial')
            )
            .join(Collateral, Guarantee.collateral_id == Collateral.id)
            .filter(
                Guarantee.contract_id.in_(contract_ids),
                Collateral.asset_type_id.in_([1, 2, 3, 4])
            )
            .group_by(Guarantee.contract_id)
        )

        resultados_garantias = saldo_pignorado_query.all()

        garantias_por_contrato = {
            contract_id: saldo
            for contract_id, saldo in resultados_garantias
        }

        # 6. Exposición ajustada por contrato (corte a 0 si es negativa)
        exposicion_ajustada_grupo_economico = 0

        for contract_id in contract_ids:
            dispuesto = dispuestos_por_contrato.get(contract_id, 0)
            intereses = intereses_por_contrato.get(contract_id, 0)
            garantias = garantias_por_contrato.get(contract_id, 0)

            exposicion_contrato = dispuesto + intereses - garantias

            # Cortar a 0 si exposición negativa a nivel contrato
            if exposicion_contrato < 0:
                exposicion_contrato = 0

            exposicion_ajustada_grupo_economico += exposicion_contrato

        # 7. Clasificación según umbral
        if exposicion_ajustada_grupo_economico > 1_000_000:
            return 'Sí > 1M€'
        else:
            return 'Sí < 1M€'

    
    

def get_divisa_ingresos(client_id):
    
    with current_app.app_context():  
        divisa_ingresos = (db.session.query(Currency.description)
                        .join(Client.currency)
                        .filter(Client.id == client_id)
                        .first())
    if divisa_ingresos:
        return divisa_ingresos[0]
    
    else:

        divisa_ingresos = 'Euro'
        return divisa_ingresos

    

def get_datos_credito(contract_id):
    """
    Devuelve un diccionario con los datos del contrato:
    importe_credito_euros, plazo_credito, tipo_credito, margen_credito
    """
    with current_app.app_context():  
        contrato = db.session.query(
            Contract.amount_granted_euros,
            Contract.deadline,
            Contract.value_of_annual_interest_rate,
            Contract.spread,
            Contract.interest_rate_mode_id,
            Contract.reference_index,
            Contract.contract_number,
            Contract.margin_call,
            Contract.stop_out,
            Contract.valuation_limit_in_euro
        ).where(Contract.id == contract_id).first()
 

    if contrato:
        return {
            "importe_credito_euros": contrato[0],
            "plazo_credito": contrato[1],
            "tipo_credito": contrato[2],
            "margen_credito": contrato[3],
            "modalidad_interes": contrato[4],
            "contract_number": contrato[6],
            "margin_call": contrato[7],
            "stop_out": contrato[8],
            "valuation_limit": contrato[9]
        }
    else:
        return None
    


def get_datos_credito_simulacion_previa(contract_number):
    """
    Devuelve un diccionario con los datos del contrato:
    importe_credito_euros, plazo_credito, tipo_credito, margen_credito
    """
    with current_app.app_context():  
        contrato = db.session.query(
            Contract.margin_call,
            Contract.stop_out,
            Contract.valuation_limit_in_euro
        ).where(Contract.contract_number == contract_number).first()
 

    if contrato:
        return {
            "margin_call": contrato[0],
            "stop_out": contrato[1],
            "valuation_limit": contrato[2]
        }
    else:
        return None
    

def get_datos_colateral(collateral_id):
    """
    Devuelve un diccionario con los datos de los collaterales:
    """
    with current_app.app_context():  
        collateral = (db.session.query(Collateral.code)
                        .where(Collateral.id.in_(collateral_id))
                        .all())
 
        collateral_codes = [v[0] for v in collateral if v[0] is not None]

        return collateral_codes
            


def get_datos_simulacion(simulacion_id):
    """
    Devuelve un diccionario con los datos de la simulación:
    """
    with current_app.app_context():  
        simulacion = db.session.query(
            SimulacionResultados.tipo_cliente,
            SimulacionResultados.grupo_economico,
            SimulacionResultados.divisa_ingresos,
            SimulacionResultados.importe_credito,
            SimulacionResultados.plazo_credito,
            SimulacionResultados.tipo,
            SimulacionResultados.margen,
            SimulacionResultados.modalidad_interes,
            SimulacionResultados.simulation_name
        ).where(SimulacionResultados.id == simulacion_id).first() 

    if simulacion:
        return {
            "tipo_cliente": simulacion[0],
            "grupo_economico": simulacion[1],
            "divisa_ingresos": simulacion[2],
            "importe_credito_euros": simulacion[3],
            "plazo_credito": simulacion[4],
            "tipo_credito": simulacion[5],
            "margen_credito": simulacion[6],
            "modalidad_interes": simulacion[7],
            "nombre_simulacion": simulacion[8],
        }
    else:
        return None
    


def get_colaterales_simulacion(simulacion_id):

    with current_app.app_context():  
        colaterales = (
            db.session.query(Collateral.id)
            .select_from(SimulacionCartera)
            .join(Collateral, Collateral.id == SimulacionCartera.id_cartera)
            .filter(SimulacionCartera.id_simulacion == simulacion_id)
            .all()
        )

    return [col[0] for col in colaterales]
    


def get_nombre_simulaciones_existentes():
    with current_app.app_context():
        resultados = db.session.query(SimulacionResultados.simulation_name).all()
    
    nombre_simulaciones = []
    for nombre in resultados:
        original = nombre[0]
        if original and "_" in original:
            nombre_simulaciones.append(original.split("_", 1)[1])
        else:
            nombre_simulaciones.append(original)

    return nombre_simulaciones



def get_valor_activo_hipotecario(collateral_id):


    with current_app.app_context():  
        resultados = (db.session.query(Collateral.appraisal_value)
                    .where(Collateral.id.in_(collateral_id))
                    .all()
                )
    
    appraisal_values = [v[0] for v in resultados if v[0] is not None]

    return appraisal_values



def get_dispuesto_credito(contract_id):

    with current_app.app_context():  
        dispuesto = (db.session.query(OutstandingBalance.outstanding_balance)
                    .where(OutstandingBalance.contract_id == contract_id)
                    .order_by(OutstandingBalance.id.desc())
                    .first()
                    )
    
    if dispuesto == None:
        dispuesto = 0
        return dispuesto
    
    return dispuesto[0]


def get_dispuesto_credito_by_contract_number(contract_number):

    with current_app.app_context():  

        contract_id_row = (
            db.session.query(Contract.id)
            .filter(Contract.contract_number == contract_number)
            .first()
        )
        contract_id = contract_id_row[0] if contract_id_row else None
        
        if contract_id is None: 
            return 0
        
        dispuesto_row = (db.session.query(OutstandingBalance.outstanding_balance)
                    .where(OutstandingBalance.contract_id == contract_id)
                    .order_by(OutstandingBalance.id.desc())
                    .first()
                    ) 
    
    return dispuesto_row[0] if dispuesto_row else 0



def descarga_ltv_fondos_function():

    with current_app.app_context():  
        fondos_query = (
            db.session.query(
                Invariante.isin,
                Invariante.nombre_activo,
                Invariante.volatilidad,
                Invariante.elegibilidad,
                Invariante.haircut_vol,
                Invariante.haircut_div
            )
            .filter(Invariante.desc_tipo_instrumento == 'Fondo')
        )

    fondos_list = [dict(row._mapping) for row in fondos_query.all()]

    return fondos_list




def get_precio_instrumentos():
    # Subconsulta: LatestSecurityPrice con row_number partitioned by isin
    with current_app.app_context():  
        latest_sp = (
            db.session.query(
                SecurityPrice.account_detail_id.label("account_detail_id"),
                SecurityPrice.valuation.label("valuation"),
                SecurityPrice.date.label("date"),
                func.row_number().over(
                    partition_by=AccountDetail.isin,
                    order_by=SecurityPrice.created_date.desc()
                ).label("rn")
            )
            .join(AccountDetail, SecurityPrice.account_detail_id == AccountDetail.id)
            .subquery()
        )

        # Subconsulta: MaxDate
        md = db.session.query(func.max(SecurityPrice.date).label("latest_date")).subquery()

        # Alias para acceder a columnas de la subconsulta latest_sp
        lsp = latest_sp.c
 
        q = (
            db.session.query(
                AccountDetail.isin.label("isin"),
                AccountDetail.number_of_titles.label("number_of_titles"),
                lsp.valuation.label("valuation"),
                lsp.date.label("date"),
                (lsp.valuation / AccountDetail.number_of_titles).label("precio_unitario")
            )
            .outerjoin(latest_sp, AccountDetail.id == lsp.account_detail_id)    
            .join(md, lsp.date == md.c.latest_date)                            
            .filter(lsp.rn == 1)                                                
            .filter(AccountDetail.number_of_titles > 0, lsp.valuation > 0)      
        )

    
 

    query_text = q.statement 

    results = q.all()
    if not results:
        return []

    # Opcional: mapear a lista de diccionarios
    mapped = [
        {
            "isin": r.isin,
            "number_of_titles": r.number_of_titles,
            "valuation": r.valuation,
            "date": r.date,
            "precio_unitario": r.precio_unitario,
        }
        for r in results
    ]

    return mapped



def get_precio_instrumentos_seleccionados(isin_list): 

    with current_app.app_context():  
        latest_sp = (
            db.session.query(
                SecurityPrice.account_detail_id.label("account_detail_id"),
                SecurityPrice.valuation.label("valuation"),
                SecurityPrice.date.label("date"),
                func.row_number().over(
                    partition_by=AccountDetail.isin,
                    order_by=SecurityPrice.created_date.desc()
                ).label("rn")
            )
            .join(AccountDetail, SecurityPrice.account_detail_id == AccountDetail.id)
            .filter(AccountDetail.isin.in_(isin_list))  
            .subquery()
        )

        # Subconsulta: MaxDate
        md = db.session.query(func.max(SecurityPrice.date).label("latest_date")).subquery()

        # Alias para acceder a columnas de la subconsulta latest_sp
        lsp = latest_sp.c
 
        q = (
            db.session.query(
                AccountDetail.isin.label("isin"),
                AccountDetail.number_of_titles.label("number_of_titles"),
                lsp.valuation.label("valuation"),
                lsp.date.label("date"),
                (lsp.valuation / AccountDetail.number_of_titles).label("precio_unitario")
            )
            .outerjoin(latest_sp, AccountDetail.id == lsp.account_detail_id)    
            .join(md, lsp.date == md.c.latest_date)                            
            .filter(lsp.rn == 1)                                               
            .filter(AccountDetail.number_of_titles > 0, lsp.valuation > 0)     
        )

        # Devuelve todos los resultados como lista de dicts (o adapta a tus necesidades)
        results = q.all()
        
    if not results:
        return []

    # Opcional: mapear a lista de diccionarios
    mapped = [
        {
            "isin": r.isin,
            "number_of_titles": r.number_of_titles,
            "valuation": r.valuation,
            "date": r.date,
            "precio_unitario": r.precio_unitario,
        }
        for r in results
    ]

    return mapped


    
    
    