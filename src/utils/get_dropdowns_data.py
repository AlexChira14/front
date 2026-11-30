from typing import List 
from sqlalchemy import func, case, distinct, and_, or_, asc
import dash 
from sqlalchemy.orm import aliased
from sqlalchemy.sql import column
from flask import current_app

from src.extensions import db
from src.models.account_detail import AccountDetail
from src.models.client import Client
from src.models.contract import Contract

from src.models.client_contract import ClientContract
from src.models.collateral import Collateral
from src.models.constants.company_type import Company
from src.models.constants.currency import Currency
from src.models.constants.document_type import DocumentType
from src.models.constants.intervention_nature import InterventionNature
from src.models.constants.intervention_type import InterventionType
from src.models.constants.risky_product import RiskyProduct
from src.models.constants.status import Status
from src.models.constants.guarantee_type import GuaranteeType
from src.models.constants.deadline_unit import DeadlineUnit
from src.models.constants.interest_rate_model import InterestRateMode
from src.models.constants.deprecation_rate import DepreciationRate
from src.models.constants.periodicity import Periodicity
from src.models.constants.valuation_type import ValuationType
from src.models.constants.asset_type import AssetType
from src.models.constants.collateral_type import CollateralType

from src.models.security_price import SecurityPrice  
from src.models.economic_group import EconomicGroup
from src.models.guarantee import Guarantee
from src.models.pledged_assets import PledgedAssets
from src.models.simulacion_resultados import SimulacionResultados
from src.models.simulacion_cartera import SimulacionCartera
from src.models.client_collateral import ClientCollateral
from src.models.prmt_repricing import RepricingPrmtr
from src.models.notice import Notice


def get_client_data(search_term):
    if not search_term or len(search_term) < 3:
        return dash.no_update

    search_term = f"%{search_term}%"
    client_list = []

    try:
        results = (
            db.session.query(
                Client.id,
                func.coalesce(Client.code, ""),
                func.coalesce(Client.client_name, ""),
                func.coalesce(Client.first_surname, ""),
                func.coalesce(Client.second_surname, "")
            )
            .filter(
                func.concat(
                    func.coalesce(Client.code, ""),
                    " ",
                    func.coalesce(Client.client_name, ""),
                    " ",
                    func.coalesce(Client.first_surname, ""),
                    " ",
                    func.coalesce(Client.second_surname, "")
                ).ilike(search_term)
            )
            .all()
        )

        for client in results:
            full_name = " ".join([client[1], client[2], client[3], client[4]]).strip()
            client_list.append({"label": full_name, "value": client[0]})

    except Exception as e:
        current_app.logger.error(f"Error querying clients: {e}")
        return dash.no_update



    return client_list

def get_dni_data(value_selection, search_term):
    client_list = []

    if value_selection == 'previa':
        client_list.append({"label": "No DNI", "value": "No DNI"})

    if not search_term or len(search_term) < 3:
        return dash.no_update

    search_term = f"%{search_term}%"

    try:
        results = (
            db.session.query(
                Client.id,
                Client.code,
                Client.document_number
            )
            .filter(
                or_(
                    Client.code.ilike(search_term),
                    Client.document_number.ilike(search_term)
                )
            )
            .all()
        )

        for client in results:
            label_text = f"{client.code} {client.document_number}".strip()
            client_list.append({"label": label_text, "value": client.id})

    except Exception as e:
        current_app.logger.error(f"Error querying clients: {e}")
        return dash.no_update



    return client_list


def get_contract_data(search_term):
    if not search_term or len(search_term) < 3:
        return dash.no_update

    search_term = f"%{search_term}%"
    contract_list = []

    try:
        results = (
            db.session.query(
                Contract.id,
                Contract.contract_number
            )
            .filter(Contract.contract_number.ilike(search_term))
            .all()
        )

        for contract in results:
            contract_list.append({"label": contract.contract_number, "value": contract.id})

    except Exception as e:
        current_app.logger.error(f"Error querying contracts: {e}")
        return dash.no_update



    return contract_list


def get_dni_from_contract(contract_id):
    try:
        result = (
            db.session.query(ClientContract)
            .outerjoin(InterventionType, InterventionType.id == ClientContract.intervention_type_id)
            .join(Contract, ClientContract.contract_id == Contract.id)
            .filter(Contract.id == contract_id)
            .order_by(asc(InterventionType.id))
            .limit(1)
            .one_or_none()
        )
        return result.client_id if result else None

    except Exception as e:
        current_app.logger.error(f"Error querying DNI from contract {contract_id}: {e}")
        return None




def get_colateral_data(id_contrato: int):
    collateral_list = []

    try:
        subquery_clientes = (
            db.session.query(ClientContract)
            .filter(ClientContract.contract_id == id_contrato)
            .subquery()
        )

        results = (
            db.session.query(Collateral.id, Collateral.code)
            .join(ClientCollateral, ClientCollateral.collateral_id == Collateral.id)
            .join(subquery_clientes, subquery_clientes.c.client_id == ClientCollateral.client_id)
            .all()
        )

        results_external = (
            db.session.query(Collateral.id, Collateral.code)
            .filter(or_(Collateral.is_external == True, Collateral.type_id == 1))
            .all()
        )

        for colateral in results + results_external:
            collateral_list.append({"label": colateral.code, "value": colateral.id})

    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error querying collaterals for contract {id_contrato}: {e}")
        return []


    return collateral_list


def get_isin_data(id_colateral=None, get_dropdown=True, reverse_dict=False):
    try:
        results = (
            db.session.query(AccountDetail.id, AccountDetail.isin)
            .filter(AccountDetail.collateral_id == id_colateral)
            .distinct()
            .all()
        )

        isin_list = [{"label": "Seleccionar todos", "value": "__ALL__"}]
        for id_val, isin_val in results:
            isin_list.append({"label": isin_val, "value": id_val})

        if get_dropdown:
            return isin_list
        else:
            dict_data = {entry["label"]: entry["value"] for entry in isin_list}
            if reverse_dict:
                dict_data = {v: k for k, v in dict_data.items()}
            return dict_data

    except Exception as e:
        current_app.logger.error(f"Error in get_isin_data: {e}")
        return [] if get_dropdown else {}


def get_isin_id(isin_list, collateral_id):
    try:
        results = (
            db.session.query(AccountDetail.id, AccountDetail.isin)
            .filter(AccountDetail.isin.in_(isin_list))
            .filter(AccountDetail.collateral_id == collateral_id)
            .all()
        )
        return {isin: id_val for id_val, isin in results}

    except Exception as e:
        current_app.logger.error(f"Error in get_isin_id: {e}")
        return {}




def get_client_contract_id(contract_id):
    try:
        results = (
            db.session.query(ClientContract.client_id, ClientContract.intervention_type_id)
            .filter(ClientContract.contract_id == contract_id)
            .all()
        )
        return results

    except Exception as e:
        current_app.logger.error(f"Error in get_client_contract_id: {e}")
        return []



def get_contracts_from_dni(dni):
    contract_list = []
    try:
        results = (
            db.session.query(Contract.id, Contract.contract_number)
            .join(ClientContract, ClientContract.contract_id == Contract.id)
            .join(Client, ClientContract.client_id == Client.id)
            .filter(Client.id == dni)
            .all()
        )
        for contract_id, contract_number in results:
            contract_list.append({"label": contract_number, "value": contract_id})
        return contract_list

    except Exception as e:
        current_app.logger.error(f"Error in get_contracts_from_dni: {e}")
        return []



def get_client_from_contract(contract_number):
    contract_list = []
    try:
        results = (
            db.session.query(Client.id, Client.code, Client.document_number)
            .join(ClientContract, ClientContract.client_id == Client.id)
            .join(Contract, ClientContract.contract_id == Contract.id)
            .filter(Contract.contract_number == str(contract_number))
            .all()
        )
        for client_id, code, document_number in results:
            contract_list.append({"label": code, "value": client_id})
        return contract_list

    except Exception as e:
        current_app.logger.error(f"Error in get_client_from_contract: {e}")
        return []



def get_collateral_from_contract(contrato):
    collateral_list = []
    try:
        results = (
            db.session.query(Collateral.id, Collateral.code)
            .join(Guarantee, Guarantee.collateral_id == Collateral.id)
            .join(Contract, Contract.id == Guarantee.contract_id)
            .filter(Contract.id == contrato)
            .all()
        )
        for col_id, col_code in results:
            collateral_list.append({"label": col_code, "value": col_id})
        return collateral_list

    except Exception as e:
        current_app.logger.error(f"Error in get_collateral_from_contract: {e}")
        return []




def get_simulaciones(dni):
    simulaciones_data = []
    try:
        if dni == "No DNI":
            subquery = db.session.query(SimulacionCartera.id_simulacion)
            results = (
                db.session.query(SimulacionResultados.simulation_name, SimulacionResultados.id)
                .filter(~SimulacionResultados.id.in_(subquery))
                .all()
            )
        else:
            results = (
                db.session.query(SimulacionResultados.simulation_name, SimulacionResultados.id)
                .join(SimulacionCartera, SimulacionCartera.id_simulacion == SimulacionResultados.id)
                .filter(SimulacionCartera.id_cliente == dni)
                .all()
            )

        for simulation_name, simulation_id in results:
            simulaciones_data.append({"label": simulation_name, "value": simulation_id})

        return simulaciones_data

    except Exception as e:
        current_app.logger.error(f"Error in get_simulaciones: {e}")
        return []






def get_all_simulations():
    try:
        results = db.session.query(SimulacionResultados.id, SimulacionResultados.simulation_name).all()
        return [{"value": sim_id, "label": name} for sim_id, name in results]
    except Exception as e:
        current_app.logger.error(f"Error in get_all_simulations: {e}")
        return []



def obtener_clientes_por_simulacion(id_simulacion):
    try:
        result = (
            db.session.query(SimulacionCartera.id_cliente)
            .filter(SimulacionCartera.id_simulacion == id_simulacion)
            .first()
        )
        return result[0] if result else None
    except Exception as e:
        current_app.logger.error(f"Error in obtener_clientes_por_simulacion: {e}")
        return None



def get_intervention_nature_data(get_dropdown=True):
    try:
        results = db.session.query(InterventionNature.id, InterventionNature.name).all()
        if get_dropdown:
            return [{"label": name, "value": id_} for id_, name in results]
        else:
            return {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_intervention_nature_data: {e}")
        return [] if get_dropdown else {}



def get_intervention_type_data(get_dropdown=True):
    try:
        results = db.session.query(InterventionType.id, InterventionType.name).all()
        if get_dropdown:
            return [{"label": name, "value": id_} for id_, name in results]
        else:
            return {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_intervention_type_data: {e}")
        return [] if get_dropdown else {}



def get_status_data(get_dropdown=True, reverse_dict=False):
    try:
        results = db.session.query(Status.id, Status.name).all()
        if get_dropdown:
            return [{"label": name, "value": id_} for id_, name in results]
        else:
            dict_data = {name: id_ for id_, name in results}
            if reverse_dict:
                dict_data = {v: k for k, v in dict_data.items()}
            return dict_data
    except Exception as e:
        current_app.logger.error(f"Error in get_status_data: {e}")
        return [] if get_dropdown else {}



def get_pignorado_data(
    id_collateral: int, 
    id_contrato: int = None, 
    ids_isins: List[int] = None, 
    whole_account: bool = False
):
    try:
        pa = aliased(PledgedAssets)
        g = aliased(Guarantee)
        sp = aliased(SecurityPrice)
        ad = aliased(AccountDetail)

        # --- max security price per account_detail ---
        max_security_price_cte = (
            db.session.query(
                sp.account_detail_id,
                func.max(sp.id).label("max_id")
            )
            .filter(sp.account_detail_id.in_(
                db.session.query(ad.id).filter(ad.collateral_id == id_collateral)
            ))
            .group_by(sp.account_detail_id)
            .cte("max_security_price")
        )

        account_detail_valuation_cte = (
            db.session.query(
                sp.account_detail_id,
                sp.id,
                sp.valuation,
                sp.date
            )
            .join(max_security_price_cte, 
                  (sp.account_detail_id == max_security_price_cte.c.account_detail_id) & 
                  (sp.id == max_security_price_cte.c.max_id))
            .cte("account_detail_valuation")
        )

        # --- total pledged calculations ---
        total_plegged_no_contract_no_por_cte = (
            db.session.query(
                pa.account_detail_id,
                func.sum(
                    case(
                        (g.contract_id == id_contrato, 0),
                        else_=pa.quantity
                    )
                ).label("total_pledged_quantity")
            )
            .join(g, g.id == pa.guarantee_id)
            .group_by(pa.account_detail_id)
            .cte("total_plegged_no_contract_no_por")
        )

        total_plegged_no_contract_por_cte = (
            db.session.query(
                ad.id.label('account_detail_id'),
                func.sum(
                    case(
                        (g.contract_id == id_contrato, 0),
                        else_=g.percentage_applied * ad.number_of_titles
                    )
                ).label("total_pledged_quantity")
            )
            .select_from(g)
            .outerjoin(ad, g.collateral_id == ad.collateral_id)
            .filter(g.percentage_applied.isnot(None))
            .group_by(ad.id)
            .cte("total_plegged_no_contract_por")
        )

        total_plegged_no_contract_cte = (
            db.session.query(
                column('account_detail_id'),
                func.sum(column('total_pledged_quantity')).label('total_pledged_quantity')
            )
            .select_from(
                total_plegged_no_contract_no_por_cte.select()
                .union_all(total_plegged_no_contract_por_cte.select())
                .subquery()
            )
            .group_by('account_detail_id')
            .cte("total_pledged_no_contract")
        )

        total_plegged_contract_no_por_cte = (
            db.session.query(
                pa.account_detail_id,
                pa.quantity.label("total_pledged_quantity_contract")
            )
            .outerjoin(g, g.id == pa.guarantee_id)
            .filter(g.contract_id == id_contrato)
            .cte("total_plegged_contract_no_por")
        )

        total_plegged_contract_por_cte = (
            db.session.query(
                ad.id.label('account_detail_id'),
                (g.percentage_applied * ad.number_of_titles).label('total_pledged_quantity_contract')
            )
            .select_from(g)
            .outerjoin(ad, g.collateral_id == ad.collateral_id)
            .filter(g.contract_id == id_contrato, g.percentage_applied.isnot(None))
            .cte("total_plegged_contract_por")
        )

        total_plegged_contract_cte = (
            db.session.query(
                column('account_detail_id'),
                func.sum(column('total_pledged_quantity_contract')).label('total_pledged_quantity_contract')
            )
            .select_from(
                total_plegged_contract_no_por_cte.select()
                .union_all(total_plegged_contract_por_cte.select())
                .subquery()
            )
            .group_by('account_detail_id')
            .cte("total_pledged_contract")
        )

        # --- final query ---
        results_query = (
            db.session.query(
                ad.collateral_id.label("id_collateral"),
                ad.id.label("id_account_detail"),
                ad.isin,
                ad.number_of_titles,
                total_plegged_no_contract_cte.c.total_pledged_quantity.label("pledged_quantity"),
                func.coalesce(account_detail_valuation_cte.c.valuation, 0).label("valuation"),
                case(
                    (ad.number_of_titles == 0, 0),
                    else_=account_detail_valuation_cte.c.valuation / ad.number_of_titles
                ).label("price"),
                (ad.number_of_titles - func.coalesce(total_plegged_no_contract_cte.c.total_pledged_quantity, 0)).label("available_titles"),
                total_plegged_contract_cte.c.total_pledged_quantity_contract
            )
            .outerjoin(total_plegged_no_contract_cte, total_plegged_no_contract_cte.c.account_detail_id == ad.id)
            .outerjoin(account_detail_valuation_cte, account_detail_valuation_cte.c.account_detail_id == ad.id)
            .outerjoin(total_plegged_contract_cte, total_plegged_contract_cte.c.account_detail_id == ad.id)
            .filter(ad.collateral_id == id_collateral)
            .distinct()
        )

        if not whole_account and ids_isins:
            results_query = results_query.filter(ad.id.in_(ids_isins))

        return [row._asdict() for row in results_query]

    except Exception as e:
        current_app.logger.error(f"Error in get_pignorado_data: {e}")
        return []



def get_tipo_tasacion(get_dropdown=True):
    try:
        results = db.session.query(ValuationType.id, ValuationType.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_tipo_tasacion: {e}")
        return [] if get_dropdown else {}



def get_tipo_documento_data(get_dropdown=True):
    try:
        results = db.session.query(DocumentType.id, DocumentType.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_tipo_documento_data: {e}")
        return [] if get_dropdown else {}



def get_divisa_data(get_dropdown=True):
    try:
        results = db.session.query(Currency.id, Currency.description).all()
        if get_dropdown:
            divisa_list = [{"label": "Otra", "value": "otro"}]
            divisa_list += [{"label": desc, "value": id_} for id_, desc in results]
            return divisa_list
        else:
            return {desc: id_ for id_, desc in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_divisa_data: {e}")
        return [] if get_dropdown else {}



def get_tipo_empresa_data(get_dropdown=True):
    try:
        results = db.session.query(Company.id, Company.description).all()
        return [{"label": desc, "value": id_} for id_, desc in results] if get_dropdown else {desc: id_ for id_, desc in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_tipo_empresa_data: {e}")
        return [] if get_dropdown else {}



def get_grupo_economico_data(get_dropdown=True):
    try:
        results = db.session.query(EconomicGroup.id, EconomicGroup.description).all()
        if get_dropdown:
            grupo_list = [{"label": "No", "value": "no"}, {"label": "Otro", "value": "otro"}]
            grupo_list += [{"label": desc, "value": id_} for id_, desc in results]
            return grupo_list
        else:
            return {desc: id_ for id_, desc in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_grupo_economico_data: {e}")
        return [] if get_dropdown else {}



def get_risky_product_data(get_dropdown=True):
    try:
        results = db.session.query(RiskyProduct.id, RiskyProduct.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_risky_product_data: {e}")
        return [] if get_dropdown else {}



def get_guarantee_type_data(get_dropdown=True):
    try:
        results = db.session.query(GuaranteeType.id, GuaranteeType.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_guarantee_type_data: {e}")
        return [] if get_dropdown else {}



def get_periodicity_data(get_dropdown=True):
    try:
        results = db.session.query(Periodicity.id, Periodicity.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_periodicity_data: {e}")
        return [] if get_dropdown else {}



def get_deadline_unit_data(get_dropdown=True):
    try:
        results = db.session.query(DeadlineUnit.id, DeadlineUnit.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_deadline_unit_data: {e}")
        return [] if get_dropdown else {}



def get_interest_rate_model_data(get_dropdown=True):
    try:
        results = db.session.query(InterestRateMode.id, InterestRateMode.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_interest_rate_model_data: {e}")
        return [] if get_dropdown else {}



def get_asset_type_data(get_dropdown=True):
    try:
        results = db.session.query(AssetType.id, AssetType.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_asset_type_data: {e}")
        return [] if get_dropdown else {}



def get_collateral_type_data(get_dropdown=True):
    try:
        results = db.session.query(CollateralType.id, CollateralType.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_collateral_type_data: {e}")
        return [] if get_dropdown else {}



def get_depreciation_rate_data(get_dropdown=True):
    try:
        results = db.session.query(DepreciationRate.id, DepreciationRate.name).all()
        return [{"label": name, "value": id_} for id_, name in results] if get_dropdown else {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_depreciation_rate_data: {e}")
        return [] if get_dropdown else {}



def get_status_data(get_dropdown=True):
    try:
        results = db.session.query(Status.id, Status.name).all()
        if get_dropdown:
            return [{"label": name, "value": id_} for id_, name in results]
        else:
            return {name: id_ for id_, name in results}
    except Exception as e:
        current_app.logger.error(f"Error in get_status_data: {e}")
        return [] if get_dropdown else {}



def get_banquero_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results = db.session.query(Contract.banker).distinct().order_by(Contract.banker).all()
        options = [{"label": "Otro", "value": "otro"}]
        options += [{"label": data[0], "value": data[0]} for data in results if data[0] is not None]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_banquero_dropdown_options: {e}")
        return []



def get_oficinas_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results = db.session.query(Contract.office).distinct().order_by(Contract.office).all()
        options = [{"label": "Otro", "value": "otro"}]
        options += [{"label": data[0], "value": data[0]} for data in results if data[0] is not None]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_oficinas_dropdown_options: {e}")
        return []



def get_usuario_aprobacion_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results = db.session.query(Contract.approval_user).distinct().order_by(Contract.approval_user).all()
        options = [{"label": "Otro", "value": "otro"}]
        options += [{"label": data[0], "value": data[0]} for data in results if data[0] is not None]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_usuario_aprobacion_dropdown_options: {e}")
        return []



def get_usuario_formalizacion_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results = db.session.query(Contract.formalization_user).distinct().order_by(Contract.formalization_user).all()
        options = [{"label": "Otro", "value": "otro"}]
        options += [{"label": data[0], "value": data[0]} for data in results if data[0] is not None]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_usuario_formalizacion_dropdown_options: {e}")
        return []



def get_indice_referencia_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results_1 = db.session.query(RepricingPrmtr.reference_index).distinct().all()
        results_2 = db.session.query(Contract.reference_index).distinct().all()
        valores_unicos = sorted(set([r[0] for r in results_1 if r[0] is not None]).union(
                                 set([r[0] for r in results_2 if r[0] is not None])))
        options = [{"label": "Otro", "value": "otro"}] + [{"label": val, "value": val} for val in valores_unicos]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_indice_referencia_dropdown_options: {e}")
        return []



def get_destino_operacion_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results = db.session.query(Contract.operation_destination).distinct().order_by(Contract.operation_destination).all()
        options = [{"label": data[0], "value": data[0]} for data in results if data[0] is not None]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_destino_operacion_dropdown_options: {e}")
        return []



def get_avisos_dropdown_options(get_dropdown=True):
    if not get_dropdown:
        return []
    try:
        results = db.session.query(Notice.name).distinct().all()
        options = [{"label": "Otro", "value": "otro"}] + [{"label": data[0], "value": data[0]} for data in results if data[0] is not None]
        return options
    except Exception as e:
        current_app.logger.error(f"Error in get_avisos_dropdown_options: {e}")
        return []
