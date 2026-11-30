import pandas as pd
from src.utils.get_dropdowns_data import get_pignorado_data
import numpy as np


def get_pignoracion_equiponderada(contract_kwargs, porcentage_aplicado=None, importe_aplicado=None):
    """
    Compute an equal-weighted mix up to a target percentage of the total portfolio,
    ensuring no ticker exceeds its available value.
    """ 
    cartera = get_pignorado_data(id_collateral = contract_kwargs["collateral_id"],
                                 id_contrato = contract_kwargs["contract_id"],
                                whole_account= True) 
 
    df_cartera = pd.DataFrame(cartera) 
 
    df_cartera["value"] = df_cartera["price"] * df_cartera["number_of_titles"]
    total_value = df_cartera["value"].sum() 

    if importe_aplicado is not None:
        porcentage_aplicado = importe_aplicado / total_value

    target_total_value = total_value * porcentage_aplicado 

    df_cartera = df_cartera.copy()
    df_cartera['available_titles'] = df_cartera['available_titles'].fillna(df_cartera['number_of_titles'])
    df_cartera['allocated_titles'] = 0.0 

    df_cartera['weight'] = df_cartera['value'] / total_value 

    remaining_value = target_total_value
    remaining_tickers = df_cartera.index.tolist()

    while remaining_value > 0 and remaining_tickers:
        # Recalcular pesos para los tickers restantes 
        weights = df_cartera.loc[remaining_tickers, 'value'] 
        weights = weights / weights.sum() 

        # Asignar el valor según sus pesos
        assign_values = weights * remaining_value 
        # Convertimos valor a cantidad
        assign_qty = assign_values / df_cartera.loc[remaining_tickers, 'price'] 

        # Comprobar disponibilidad
        available = df_cartera.loc[remaining_tickers, 'available_titles'] - df_cartera.loc[remaining_tickers, 'allocated_titles'] 

        # Determinar cuánto se puede asignar (mínimo entre asignado y disponible)
        assign_qty_limited = assign_qty.clip(upper=available) 

        # Actualizar la asignación
        df_cartera.loc[remaining_tickers, 'allocated_titles'] += assign_qty_limited 

        # Valor efectivamente asignado
        assigned_value = (assign_qty_limited * df_cartera.loc[remaining_tickers, 'price']).sum() 

        # Restar el asignado al total restante
        remaining_value -= assigned_value 

        # Eliminar tickers que ya no tienen capacidad para más asignación
        remaining_tickers = [idx for idx in remaining_tickers if (df_cartera.loc[idx, 'allocated_titles'] < df_cartera.loc[idx, 'available_titles'])] 

        if assigned_value == 0: 
            break

    df_cartera['target_qty'] = df_cartera['allocated_titles']
    df_cartera['target_value'] = df_cartera['target_qty'] * df_cartera['price']   

    return df_cartera