import json
import pandas as pd
import dash
from dash import ALL, Input, Output, State, ctx
import time
from src.extensions import db
from src.pages.gestion.contratos.gestion_contrato.garantias.utils_garantias import get_pignoracion_equiponderada
from src.models.collateral import Collateral
from src.models.guarantee import Guarantee
from src.models.pledged_assets import PledgedAssets
from src.utils.get_dropdowns_data import  get_isin_id, get_pignorado_data
from src.utils.mapping_campos import garantias_field_mapping
from src.utils.utils import get_url_params
from flask import current_app
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from sqlalchemy import func, exists



# Callback para actualizar el titulo del modal de garantías
@dash.callback(
    Output("titulo-modal-garantia", "children", allow_duplicate=True),
    Output("añadir-colateral", "disabled"),
    Input("modo-formulario-garantia", "data"),
    prevent_initial_call=True,
)
def actualizar_titulo_modal_garantia(modo):
    try:
        if modo == "editar":
            current_app.logger.info("El modal de garantías está en modo de edición.")
            return "Modificar Garantía", True
        current_app.logger.info("El modal de garantías está en modo de añadir.")
        return "Añadir Garantía", False
    except Exception as e:
        current_app.logger.error("Error al actualizar el título del modal de garantía: %s", e)
        return "Añadir Garantia", False


# Callbakcs para abrir formularios de añadir o modificar avisos
@dash.callback(
    [Output(id_, "value") for id_ in garantias_field_mapping]
    + [
        Output("modal-delete-garantia", "is_open", allow_duplicate=True),
        Output("modal-garantia", "is_open", allow_duplicate=True),
        Output("modo-formulario-garantia", "data", allow_duplicate=True),
        Output("store-delete-garantia", "data", allow_duplicate=True),
    ],
    Input("btn-add-garantia", "n_clicks"),
    Input({"type": "editar-btn-garantia", "index": dash.dependencies.ALL}, "n_clicks"),
    Input({"type": "eliminar-btn-garantia", "index": dash.dependencies.ALL}, "n_clicks"),
    State("garantias-accordion", "children"),
    prevent_initial_call=True,
)  
def abrir_modal_garantia(n_add, n_edit, n_delete, children_accordion): 
    try:
        empty_answer = [None] * len(garantias_field_mapping)
        ctx = dash.callback_context 
        if not ctx.triggered:
            raise dash.exceptions.PreventUpdate
         
        if not (n_add or any(n_edit or []) or any(n_delete or [])): 
            return *empty_answer, False, False, "editar", {}

        trigger_id = ctx.triggered[0]["prop_id"].split(".")[0] 
        if trigger_id == "btn-add-garantia" and n_add: 
            current_app.logger.info("Abriendo modal para añadir una nueva garantía.")
            return *empty_answer, False, True, "nuevo", {}  # Modo nuevo

        elif ("eliminar-btn-garantia" in trigger_id or "editar-btn-garantia" in trigger_id):   
            trigger_id_dict = json.loads(trigger_id) 
            boton_index = trigger_id_dict["index"] 
            target_children = children_accordion[boton_index] 
            current_app.logger.info("Procesando botón de eliminar o editar para la garantía.")  
            code = target_children["props"]["title"]["props"]["children"]["props"]["children"].split(" - ")[1]  
            with current_app.app_context():
                collateral_id = (db.session.query(Collateral, Collateral.id).filter(Collateral.code == code).first().id)
                is_external = (db.session.query(Collateral, Collateral.is_external).filter(Collateral.code == code).first().is_external)
                collateral_type = (db.session.query(Collateral, Collateral.type_id).filter(Collateral.code == code).first().type_id) 
            target_children_dict = target_children["props"]["children"]["props"]["children"] 

            if collateral_type == 3:
                pignoracion_total_cuenta = True
                porcentage_garantia = target_children_dict[3]["props"]["children"].replace("Porcentaje aplicado como garantía (%): ", "")
                porcentage_garantia = porcentage_garantia if porcentage_garantia == "N/A" else float(porcentage_garantia) 
                importe_garantia = target_children_dict[4]["props"]["children"].replace("Importe aplicado como garantía: ", "").replace(" €", "")
                importe_garantia = importe_garantia if importe_garantia == "N/A" else float(importe_garantia.replace(".", "").replace(",", ".")) 

            elif is_external or collateral_type == 1:
                pignoracion_total_cuenta = True
                porcentage_garantia = target_children_dict[1]["props"]["children"].replace("Porcentaje aplicado como garantía (%): ", "")
                porcentage_garantia = porcentage_garantia if porcentage_garantia == "N/A" else float(porcentage_garantia) 
                importe_garantia = target_children_dict[2]["props"]["children"].replace("Importe aplicado como garantía: ", "").replace(" €", "")
                importe_garantia = importe_garantia if importe_garantia == "N/A" else float(importe_garantia.replace(".", "").replace(",", ".")) 
            
            else:
                pignoracion_total_cuenta = target_children_dict[2]["props"]["children"].replace("Pignoración total de la cuenta: ", "") 
                porcentage_garantia = target_children_dict[3]["props"]["children"].replace("Porcentaje aplicado como garantía (%): ", "")
                porcentage_garantia = porcentage_garantia if porcentage_garantia == "N/A" else float(porcentage_garantia) 
                importe_garantia = target_children_dict[4]["props"]["children"].replace("Importe aplicado como garantía: ", "").replace(" €", "")
                importe_garantia = importe_garantia if importe_garantia == "N/A" else float(importe_garantia.replace(".", "").replace(",", ".")) 

            tabla_isins = []
            if importe_garantia == "N/A" and porcentage_garantia == "N/A": 
                tabla_isins = target_children_dict[6]["props"]["children"]["props"]["data"] 
            current_app.logger.info("Tipo de garantía e importes procesados: Pignoración total cuenta: %s, Porcentaje: %s, Importe: %s", pignoracion_total_cuenta,porcentage_garantia,importe_garantia,)
            tipo_aplicacion_garantia = None 

            if (pignoracion_total_cuenta == "Sí" ):  
                pignoracion_total_cuenta = True 
                if porcentage_garantia != "N/A":  
                    tipo_aplicacion_garantia = "porcentaje"
                    importe_garantia = None
                elif importe_garantia != "N/A":
                    tipo_aplicacion_garantia = "importe"
                    porcentage_garantia = None 
            else:
                pignoracion_total_cuenta = False 

            data_dict = {
                "añadir-colateral": collateral_id,
                "is_pledge_whole_account": pignoracion_total_cuenta,
                "tipo-aplicacion-garantia": tipo_aplicacion_garantia,
                "percentage_applied": porcentage_garantia,
                "amount_applied": importe_garantia,
                "informacion_isins": tabla_isins,
            } 
            
            if "editar-btn-garantia" in trigger_id:  
                answer = [
                    collateral_id,
                    pignoracion_total_cuenta,
                    tipo_aplicacion_garantia,
                    porcentage_garantia,
                    importe_garantia,
                ]
                current_app.logger.info("Abriendo modal para editar la garantía con datos: %s", data_dict) 
                return *answer, False, True, "editar", data_dict

            elif "eliminar-btn-garantia" in trigger_id: 
                current_app.logger.info("Abriendo modal de eliminación para la garantía con datos: %s",data_dict,)
                return *empty_answer, True, False, dash.no_update, data_dict
            
        current_app.logger.warning("No se procesó una acción válida para abrir un modal.")
        raise dash.exceptions.PreventUpdate

    except Exception as e: 
        current_app.logger.error("Error al abrir el modal de garantía: %s", e) 
        empty_answer = [dash.no_update] * len(garantias_field_mapping)
        return *empty_answer, False, False, dash.no_update, dash.no_update


# Callback para añadir o cancelar la edicion de garantias de contratos
@dash.callback(
    Output("modal-garantia", "is_open", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Output("tabs-store", "data", allow_duplicate=True),
    Output("contenedor-noguardado-colateral", "children"),
    Input("btn-añadir-garantia", "n_clicks"),
    Input("btn-canc-añadir-garantia", "n_clicks"),
    State("añadir-colateral","value"),
    State("modo-formulario-garantia", "data"),
    State("url", "search"),
    State("url", "href"),
    State({"type": "input-dynamic", "index": ALL}, "value"),
    State({"type": "input-dynamic", "index": ALL}, "id"),
    *[State(id_, "value") for id_ in garantias_field_mapping],
    prevent_initial_call=True,
)
def close_modal_cancel_conf_garantia(confirm_click, cancel_click, colateral, modo, url, current_url, cantidad_isin, isins, *values):   
    try:
        if ctx.triggered_id == "btn-canc-añadir-garantia": 
            return False, dash.no_update, dash.no_update, ""
        
        elif (ctx.triggered_id not in ["btn-añadir-garantia", "btn-canc-añadir-garantia"]  or not confirm_click): 
            return False, dash.no_update, dash.no_update, ""   
 
        params = get_url_params(url)
        id_contrato = params["id_contrato"][0] 
        input_isins = {id["index"]: value for id, value in zip(isins, cantidad_isin)} 
        contrato_info = dict(zip(garantias_field_mapping.keys(), values))

        contract_kwargs = {
            model_field: contrato_info[component_id]
            for component_id, model_field in garantias_field_mapping.items()
            if model_field is not None
        }  

        isin_dict = get_isin_id(isin_list=list(input_isins.keys()),
                                collateral_id=contract_kwargs["collateral_id"] )  

        contract_kwargs["contract_id"] = id_contrato 
        if contract_kwargs["percentage_applied"] or contract_kwargs["amount_applied"]:
            contract_kwargs["is_pledge_whole_account"] = True
        else:
            contract_kwargs["is_pledge_whole_account"] = False 
         
        porcentage_aplicado = contract_kwargs["percentage_applied"]
        if porcentage_aplicado is not None:
            contract_kwargs["percentage_applied"] = porcentage_aplicado / 100
        importe_aplicado = contract_kwargs["amount_applied"]
        

        try:
            collateral_type = (db.session.query(Collateral, Collateral.type_id).filter(Collateral.id == colateral).first().type_id)
            

            if modo == "nuevo":
                current_app.logger.info("Guardando nueva garantia")
                is_already_in_contract = (
                            db.session.query(Guarantee.collateral_id)
                            .where(Guarantee.contract_id == id_contrato)
                            .where(Guarantee.collateral_id == colateral)
                                ).scalar()    
    
                is_in_other_contract = (
                            db.session.query(exists()
                            .where(Guarantee.contract_id != id_contrato)
                            .where(Guarantee.collateral_id == colateral))
                                ).scalar()    

                total_percentage_applied = (
                                db.session.query(func.sum(Guarantee.percentage_applied))
                                .filter(
                                    Guarantee.contract_id != id_contrato,
                                    Guarantee.collateral_id == colateral
                                )
                                .scalar()
                            ) or 0  

                total_amount_applied = (
                                db.session.query(func.sum(Guarantee.amount_applied))
                                .filter(
                                    Guarantee.contract_id != id_contrato,
                                    Guarantee.collateral_id == colateral
                                )
                                .scalar()
                            ) or 0  

                if is_already_in_contract:
                    return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: el colateral seleccionado ya forma parte del contrato."
                
                else:
                    porcentage_aplicado = contract_kwargs.get("percentage_applied") 
                    importe_aplicado = contract_kwargs.get("amount_applied")  
                    is_external = (
                        db.session.query(Collateral.is_external).where(Collateral.id == colateral)
                    ).scalar()   
                    if (is_external or collateral_type == 1) and collateral_type != 3: 
                        total_available_value = (
                            db.session.query(Collateral.appraisal_value).where(Collateral.id == colateral)
                            ).scalar() or 0  
                        total_percentage = (
                            db.session.query(func.sum(Guarantee.percentage_applied)).where(Guarantee.collateral_id == colateral)
                            ).scalar() or 0 
                        total_amount = (
                            db.session.query(func.sum(Guarantee.amount_applied)).filter(Guarantee.collateral_id == colateral)
                            ).scalar() or 0 
                        total_value = total_available_value
                        total_available_value = (total_available_value - total_amount) * (1 - total_percentage) 
                        if total_value == 0:
                            porcentaje_disponible = 0
                        else:
                            porcentaje_disponible = total_available_value / total_value
                    else:  
                        cartera = get_pignorado_data(id_collateral=colateral, id_contrato=id_contrato, whole_account=True) 
                        df_cartera = pd.DataFrame(cartera) 
                        df_cartera["available_value"] = df_cartera["available_titles"] * df_cartera["price"]  
                        total_available_value = df_cartera["available_value"].sum()
                        total_value = df_cartera["valuation"].sum()
                        if total_value == 0:
                            porcentaje_disponible = 0
                        else:
                            porcentaje_disponible = total_available_value / total_value  
                    if porcentage_aplicado is not None and not (0 <= porcentage_aplicado <= 1): 
                        return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: porcentaje fuera de rango."
                    # elif porcentage_aplicado is not None and is_in_other_contract and total_percentage_applied and (porcentage_aplicado + total_percentage_applied > 1): 
                    #     return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: el colateral seleccionado se está usando al {:.2f}% para otros contratos.".format((1-porcentaje_disponible)*100)
                    # elif porcentage_aplicado is not None and is_in_other_contract and porcentaje_disponible and (porcentage_aplicado > porcentaje_disponible): 
                    #     return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: el colateral seleccionado se está usando al {:.2f}% para otros contratos.".format((1-porcentaje_disponible)*100)
                    # elif importe_aplicado is not None and (importe_aplicado < 0 or importe_aplicado > total_available_value): 
                    #     return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: importe mayor que el disponible."
                    if (porcentage_aplicado is not None 
                        and is_in_other_contract 
                        and porcentaje_disponible is not None
                        and porcentage_aplicado > porcentaje_disponible):
                        return True, dash.no_update, dash.no_update, (
                            "No es posible guardar la garantía: el colateral seleccionado se está usando al "
                            "{:.2f}% para otros contratos (disponible: {:.2f}%)."
                        ).format((1-porcentaje_disponible)*100, porcentaje_disponible*100)

                    if (importe_aplicado is not None 
                        and total_available_value is not None
                        and (importe_aplicado < 0 or importe_aplicado > total_available_value)):
                        return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: importe mayor que el disponible."
                     
                    else: 
                        ####################################
                        ####### Pignoracion de ISINs #######
                        ####################################
                        ####### Pignoracion completa de cartera
                        if (porcentage_aplicado is not None or importe_aplicado is not None) and ((not is_external and collateral_type != 1) or (is_external and collateral_type == 3)): ## Si se pignora toda la cuenta no se guarda nada en pledged assets
                             
                            guarante = Guarantee(
                                percentage_applied=contract_kwargs["percentage_applied"],
                                amount_applied=contract_kwargs["amount_applied"],
                                is_pledge_whole_account=contract_kwargs["is_pledge_whole_account"],
                                contract_id=contract_kwargs["contract_id"],
                                collateral_id=contract_kwargs["collateral_id"],
                            ) 
                            db.session.add(guarante) 
                            db.session.flush() 
                            current_app.logger.info("Se ha añadido una nueva garantía al contrato ID:{id_contrato}")
                            if importe_aplicado is not None: 
                                df_cartera = get_pignoracion_equiponderada(contract_kwargs, porcentage_aplicado, importe_aplicado)  
                                for index, row in df_cartera.iterrows(): 
                                    account_detail_id = row["id_account_detail"]
                                    quantity = row["target_qty"] 
                                    pledgedassets = PledgedAssets(
                                        account_detail_id=account_detail_id,
                                        quantity=quantity,
                                        collateral_id=contract_kwargs["collateral_id"],
                                        guarantee_id=guarante.id,
                                    ) 
                                    db.session.add(pledgedassets)
                                    db.session.flush() 
                                    current_app.logger.info("Se ha añadido AccountDetail para ISIN: {account_detail_id}, Títulos: {quantity}")
                        ####### Pignoracion titulos concretos de cartera
                        elif importe_aplicado is None and porcentage_aplicado is None:   
                            isin_ids = list(isin_dict.values())  
                            titulos_disponibles = get_pignorado_data(id_collateral = contract_kwargs["collateral_id"],
                                                id_contrato = id_contrato, ids_isins= isin_ids)   
                            disp_por_isin = {item['isin']: item['available_titles'] for item in titulos_disponibles}   
                            exceeded_isins = []
                            for isin, quantity in input_isins.items():  
                                disponibles = disp_por_isin.get(isin, 0)  
                                if pd.isna(disponibles):
                                    disponibles = 0 
                                if pd.isna(quantity):
                                    quantity = 0 
                                if quantity is not None and disponibles is not None and quantity > disponibles: 
                                    exceeded_isins.append(isin) 
                            if exceeded_isins:
                                isins_str = ', '.join(exceeded_isins)
                                mensaje = f"No es posible guardar la garantía: la cantidad supera el disponible para estos ISIN(s): {isins_str}."
                                return True, dash.no_update, dash.no_update, mensaje
                            else:
                                guarante = Guarantee(
                                    percentage_applied=contract_kwargs["percentage_applied"],
                                    amount_applied=contract_kwargs["amount_applied"],
                                    is_pledge_whole_account=contract_kwargs["is_pledge_whole_account"],
                                    contract_id=contract_kwargs["contract_id"],
                                    collateral_id=contract_kwargs["collateral_id"],
                                ) 
                                db.session.add(guarante) 
                                db.session.flush() 
                                current_app.logger.info("Se ha añadido una nueva garantía al contrato ID: %s", id_contrato)

                                for isin, quantity in input_isins.items(): 
                                    pledgedassets = PledgedAssets(
                                        account_detail_id=isin_dict[isin],
                                        quantity=quantity,
                                        collateral_id=contract_kwargs["collateral_id"],
                                        guarantee_id=guarante.id,
                                    ) 
                                    db.session.add(pledgedassets)
                                    db.session.flush() 
                                    current_app.logger.info("Se ha añadido AccountDetail para ISIN: {isin}, Títulos: {quantity}")
                        else:
                            guarante = Guarantee(
                                percentage_applied=contract_kwargs["percentage_applied"],
                                amount_applied=contract_kwargs["amount_applied"],
                                is_pledge_whole_account=contract_kwargs["is_pledge_whole_account"],
                                contract_id=contract_kwargs["contract_id"],
                                collateral_id=contract_kwargs["collateral_id"],
                            ) 
                            db.session.add(guarante) 
                            db.session.flush() 
                            current_app.logger.info("Se ha añadido una nueva garantía al contrato ID: %s", id_contrato)   
                            
            elif modo == "editar":
                current_app.logger.info("Editando garantia")
                current_app.logger.info("Editando el contrato ID: %s", id_contrato)
                is_in_other_contract = (
                            db.session.query(exists()
                            .where(Guarantee.contract_id != id_contrato)
                            .where(Guarantee.collateral_id == colateral))
                                ).scalar()   
                total_percentage_applied = (
                                db.session.query(func.sum(Guarantee.percentage_applied))
                                .filter(
                                    Guarantee.contract_id != id_contrato,
                                    Guarantee.collateral_id == colateral
                                )
                                .scalar()
                            ) or 0 
                total_amount_applied = (
                                db.session.query(func.sum(Guarantee.amount_applied))
                                .filter(
                                    Guarantee.contract_id != id_contrato,
                                    Guarantee.collateral_id == colateral
                                )
                                .scalar()
                            ) or 0 
                ####################################
                ####### Pignoracion de ISINs #######
                ####################################
                ####### Pignoracion completa de cartera
                if porcentage_aplicado is not None or importe_aplicado is not None:   
                    porcentage_aplicado = contract_kwargs.get("percentage_applied") 
                    importe_aplicado = contract_kwargs.get("amount_applied")  
                    is_external = (
                        db.session.query(Collateral.is_external).where(Collateral.id == colateral)
                    ).scalar()   
                    if (is_external or collateral_type == 1) and collateral_type != 3: 
                        total_available_value = (
                            db.session.query(Collateral.appraisal_value).where(Collateral.id == colateral)
                            ).scalar()  
                        total_percentage = (
                            db.session.query(func.sum(Guarantee.percentage_applied))
                            .filter(Guarantee.collateral_id == colateral, 
                                    Guarantee.contract_id != id_contrato)
                            ).scalar() or 0  
                        total_amount = (
                            db.session.query(func.sum(Guarantee.amount_applied))
                            .filter(Guarantee.collateral_id == colateral, 
                                    Guarantee.contract_id != id_contrato)
                            ).scalar() or 0  
                        total_value = total_available_value
                        total_available_value = (total_available_value - total_amount) * (1 - total_percentage) 
                        if total_value == 0:
                            porcentaje_disponible = 0
                        else:
                            porcentaje_disponible = total_available_value / total_value
                    else:
                        cartera = get_pignorado_data(id_collateral=colateral, id_contrato=id_contrato, whole_account=True) 
                        df_cartera = pd.DataFrame(cartera) 
                        df_cartera["available_value"] = df_cartera["available_titles"] * df_cartera["price"]  
                        total_available_value = df_cartera["available_value"].sum()
                        total_value = df_cartera["valuation"].sum()
                        if total_value == 0:
                            porcentaje_disponible = 0
                        else:
                            porcentaje_disponible = total_available_value / total_value 
                    if porcentage_aplicado is not None and (porcentage_aplicado < 0 or porcentage_aplicado > 1):
                        return True, dash.no_update, dash.no_update, "No es posible modificar la garantía: porcentaje fuera de rango."
                    elif porcentage_aplicado is not None and is_in_other_contract and total_percentage_applied is not None and (porcentage_aplicado + total_percentage_applied > 1): 
                        return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: el colateral seleccionado se está usando al {:.2f}% para otros contratos.".format((1-porcentaje_disponible)*100)
                    elif porcentage_aplicado is not None and is_in_other_contract and porcentaje_disponible is not None and (porcentage_aplicado > porcentaje_disponible): 
                        return True, dash.no_update, dash.no_update, "No es posible guardar la garantía: el colateral seleccionado se está usando al {:.2f}% para otros contratos.".format((1-porcentaje_disponible)*100)
                    elif importe_aplicado is not None and (importe_aplicado < 0 or importe_aplicado > total_available_value):
                        return True, dash.no_update, dash.no_update, "No es posible modificar la garantía: importe fuera de rango."
                    
                    else: 
        
                        guarante = (db.session.query(Guarantee)
                            .filter(
                                Guarantee.collateral_id == contract_kwargs["collateral_id"],
                                Guarantee.contract_id == contract_kwargs["contract_id"],
                            ).first())
                        if guarante:
                            for component_id, model_field in garantias_field_mapping.items(): 
                                if model_field is not None: 
                                    value = contract_kwargs.get(model_field)
                                    value = None if value == "" else value  
                                    setattr(guarante, model_field, value) 
                            
                            db.session.commit()
                            current_app.logger.info(f"Guarante  actualizado con nueva información. Id collateral: {guarante.collateral_id}, Id contrato: , {guarante.contract_id}")
                        if ((not is_external and collateral_type != 1) or (is_external and collateral_type == 3)):  
                            df_cartera = get_pignoracion_equiponderada(contract_kwargs, porcentage_aplicado, importe_aplicado) 
                            db.session.query(PledgedAssets).filter_by(guarantee_id=guarante.id).delete() 
                ####### Pignoracion titulos concretos de cartera
                elif input_isins:  
                    isin_ids = list(isin_dict.values())  
                    titulos_disponibles = get_pignorado_data(id_collateral = contract_kwargs["collateral_id"],
                                        id_contrato = id_contrato, ids_isins= isin_ids)   
                    disp_por_isin = {item['isin']: item['available_titles'] for item in titulos_disponibles}  
                    exceeded_isins = []
                    for isin, quantity in input_isins.items(): 
                        disponibles = disp_por_isin.get(isin, 0) 
                        if pd.isna(disponibles):
                            disponibles = 0 
                        if pd.isna(quantity):
                            quantity = 0  
                        if quantity is not None and disponibles is not None and quantity > disponibles:  
                            exceeded_isins.append(isin) 
                    if exceeded_isins:
                        isins_str = ', '.join(exceeded_isins)
                        mensaje = f"No es posible editar la garantía: la cantidad supera el disponible para estos ISIN(s): {isins_str}."
                        return True, dash.no_update, dash.no_update, mensaje
                    
                    else:
                        guarante = (db.session.query(Guarantee)
                            .filter(
                                Guarantee.collateral_id == contract_kwargs["collateral_id"],
                                Guarantee.contract_id == contract_kwargs["contract_id"],
                            ).first())
                        if guarante:
                            for component_id, model_field in garantias_field_mapping.items(): 
                                if model_field is not None: 
                                    value = contract_kwargs.get(model_field)
                                    value = None if value == "" else value  
                                    setattr(guarante, model_field, value) 
                            current_app.logger.info(f"Guarante  actualizado con nueva información. Id collateral: {guarante.collateral_id}, Id contrato: , {guarante.contract_id}")
                        current_app.logger.info("Se entra en pignoracion de titulos concretos para editar garantia")
                        for isin, quantity in input_isins.items(): 
                            pledged_assets = (
                                db.session.query(PledgedAssets)
                                .filter(PledgedAssets.guarantee_id == guarante.id,
                                    PledgedAssets.account_detail_id == isin_dict[isin],
                                ).first())
                            if pledged_assets:
                                setattr(pledged_assets, "quantity", quantity)
                                for (component_id,  model_field,) in garantias_field_mapping.items():
                                    if model_field is not None:
                                        value = contrato_info.get(component_id) 
                                        value = None if value == "" else value
                                        setattr(pledged_assets, model_field, value)
                            elif not pledged_assets:
                                pledgedassets = PledgedAssets(
                                    account_detail_id=isin_dict[isin],
                                    quantity=quantity,
                                    collateral_id=contract_kwargs["collateral_id"],
                                    guarantee_id=guarante.id,
                                )
                                db.session.add(pledgedassets)
                        #### Borramos todos los ISINs que no apliquen
                        existing_assets = (
                            db.session.query(PledgedAssets)
                            .filter(PledgedAssets.guarantee_id == guarante.id)
                            .all())
                        # Find which account_detail_ids should remain
                        valid_account_ids = set(isin_dict[isin] for isin in input_isins)
                        # Delete the ones that are not in the new input_isins
                        for asset in existing_assets:
                            if asset.account_detail_id not in valid_account_ids:
                                db.session.delete(asset)
                        
                        current_app.logger.info("Removed unnecessary pledged assets ")
                        db.session.commit()
                else:
                    current_app.logger.info("Simplemente entra a editar garantía")
                    guarante = (db.session.query(Guarantee)
                        .filter(
                            Guarantee.collateral_id == contract_kwargs["collateral_id"],
                            Guarantee.contract_id == contract_kwargs["contract_id"],
                        ).first())
                    if guarante:
                        for component_id, model_field in garantias_field_mapping.items(): 
                            if model_field is not None: 
                                value = contract_kwargs.get(model_field)
                                value = None if value == "" else value 
                                current_app.logger.info("model_field, value", model_field, value)
                                setattr(guarante, model_field, value)
                        db.session.commit()
                        current_app.logger.info("Se ha actualizado la garantia con nueva informacion")
                        current_app.logger.info(f"Guarante  actualizado con nueva información. Id collateral: {guarante.collateral_id}, Id contrato: , {guarante.contract_id}")
            parsed_url = urlparse(current_url)
            query_params = parse_qs(parsed_url.query)
            query_params["_"] = int(time.time())  
            new_query = urlencode(query_params, doseq=True)
            forced_url = urlunparse(parsed_url._replace(query=new_query))
            db.session.commit()
            current_app.logger.info("Los cambios han sido guardados para el contrato ID: %s", id_contrato) 
            return False, forced_url, "garantias", ""   

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Error realizando cambios en el contrato {e}") 
        
        return False, forced_url, "garantias", ""   
    
    except Exception as e: 
        db.session.rollback()
        current_app.logger.error("Error al guardar la garantía: %s", e)
        return True, dash.no_update, dash.no_update, ""   


# Callback para abrir el modal de eliminacion de garantias
@dash.callback(
    Output("modal-delete-garantia", "is_open", allow_duplicate=True),
    Output("modal-delete-garantia", "data-garantia-id"),  
    Input({"type": "eliminar-btn-garantia", "index": dash.dependencies.ALL}, "n_clicks"),
    State("modal-delete-garantia", "is_open"),
    prevent_initial_call=True,
)
def toggle_modal_delete_garantia(n_clicks_list, is_open):
    try:
        ctx = dash.callback_context
        if not ctx.triggered:
            return is_open, dash.no_update
        triggered_id = ctx.triggered[0]["prop_id"].split(".")[0]
        garantia_index = json.loads(triggered_id)["index"]
        current_app.logger.info(
            "Abriendo el modal de eliminación para la garantía en el índice: %d",
            garantia_index,
        )
        return True, garantia_index
    except Exception as e:
        current_app.logger.error(
            "Error al intentar abrir el modal de eliminación de garantía: %s", e
        )
        return False, dash.no_update


# Callback para cerrar el modal de eliminación de garantias
@dash.callback(
    Output("modal-delete-garantia", "is_open", allow_duplicate=True),
    Output("url", "href", allow_duplicate=True),
    Output("tabs-store", "data", allow_duplicate=True),
    Input("confirm-delete-garantia", "n_clicks"),
    Input("cancel-delete-garantia", "n_clicks"),
    State("store-delete-garantia", "data"),
    State("url", "search"),
    State("url", "href"),
    prevent_initial_call=True,
)
def close_modal_delete_garantia(confirm_click, cancel_click, data, url, current_url):
    try:
        if cancel_click:
            current_app.logger.info("Cancelando la eliminación de la garantía.")
            return False, dash.no_update, dash.no_update
        if confirm_click:
            url_params = get_url_params(url)
            id_contrato = url_params["id_contrato"][0]

            current_app.logger.info("Confirmando la eliminación de la garantía.")

            id_colateral = data["añadir-colateral"]

            with current_app.app_context():
                try:
                    guarantee = (
                        db.session.query(Guarantee)
                        .filter_by(contract_id=id_contrato, collateral_id=id_colateral)
                        .first()
                    )
                    if guarantee:
                        pledgedassets = (
                            db.session.query(PledgedAssets)
                            .filter_by(guarantee_id=guarantee.id)
                            .all()
                        )
                        for asset in pledgedassets:
                            db.session.delete(asset)

                        db.session.delete(guarantee)

                    db.session.commit()

                except Exception:
                    db.session.rollback() 

            parsed_url = urlparse(current_url)
            query_params = parse_qs(parsed_url.query)
            query_params["_"] = int(time.time())   
            new_query = urlencode(query_params, doseq=True)
            forced_url = urlunparse(parsed_url._replace(query=new_query))

            return False, forced_url, "garantias"
        return dash.no_update, dash.no_update, dash.no_update
    except Exception as e: 
        current_app.logger.error("Error al cerrar el modal de eliminación de garantía: %s", e)
        return False, dash.no_update, dash.no_update
