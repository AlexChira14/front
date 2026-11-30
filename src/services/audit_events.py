from sqlalchemy import event, inspect
from datetime import datetime
from src.extensions import db
from flask import current_app
from src.models.contract import Contract
from src.models.contract_aud import ContractAud
from flask import current_app
from datetime import datetime

def create_contract_audit(target, revtype):
    """
    Crea un registro de auditoría en contract_aud
    
    Args:
        target: Instancia del modelo Contract
        revtype: 0=INSERT, 1=UPDATE, 2=DELETE
    """
    try:
        # Obtener el siguiente número de revisión
        with current_app.app_context():  
            max_rev = db.session.query(db.func.max(ContractAud.rev)).scalar() or 0
        new_rev = max_rev + 1
        
        current_app.logger.info(f"Creando auditoría para contrato {target.id} - Rev: {new_rev} - Tipo: {revtype}")
        
        # Crear registro de auditoría copiando todos los campos
        audit = ContractAud(
            id=target.id,
            rev=new_rev,
            revtype=revtype,
            
            # Fechas
            created_date=target.created_date,
            modified_date=datetime.now(),
            request_date=target.request_date,
            approval_date=target.approval_date,
            notary_sign_date=target.notary_sign_date,
            formalization_date=target.formalization_date,
            expiry_date=target.expiry_date,
            next_tacit_renewal_date=target.next_tacit_renewal_date,
            end_date_of_the_initial_interest_rate=target.end_date_of_the_initial_interest_rate,
            next_repricing_date=target.next_repricing_date,
            date_of_the_next_instalment_of_principal=target.date_of_the_next_instalment_of_principal,
            date_of_the_next_interest_payment=target.date_of_the_next_interest_payment,
            date_of_the_next_maintenance_commission=target.date_of_the_next_maintenance_commission,
            date_of_the_next_non_disposition_commission=target.date_of_the_next_non_disposition_commission,
            date_of_the_next_commission=target.date_of_the_next_commission,
            
            # Identificación y básicos
            contract_number=target.contract_number,
            sequence=target.sequence,
            source_system=target.source_system,
            risky_sub_product=target.risky_sub_product,
            operation_destination=target.operation_destination,
            operation_currency=target.operation_currency,
            
            # Montos
            amount_granted_currency=target.amount_granted_currency,
            amount_granted_euros=target.amount_granted_euros,
            
            # Plazos
            deadline=target.deadline,
            
            # Personal
            banker=target.banker,
            office=target.office,
            formalization_user=target.formalization_user,
            approval_user=target.approval_user,
            
            # Características
            operation_without_maturity=target.operation_without_maturity,
            
            # Tasas de interés
            initial_annual_interest_rate=target.initial_annual_interest_rate,
            reference_index=target.reference_index,
            value_of_annual_interest_rate=target.value_of_annual_interest_rate,
            interest_rate_floor=target.interest_rate_floor,
            interest_rate_cap=target.interest_rate_cap,
            spread=target.spread,
            
            # Bonificaciones
            bonuses_life_insurance=target.bonuses_life_insurance,
            bonuses_investment_product_pension_fund=target.bonuses_investment_product_pension_fund,
            bonuses_payroll_recurring_income=target.bonuses_payroll_recurring_income,
            bonuses_step_up_clause=target.bonuses_step_up_clause,
            bonuses_other=target.bonuses_other,
            
            # Step-up
            portfolio_amount_under_step_up=target.portfolio_amount_under_step_up,
            maximum_allowable_drop=target.maximum_allowable_drop,
            
            # Amortización
            principal_balloon=target.principal_balloon,
            
            # Comisiones
            opening_commission=target.opening_commission,
            study_commission=target.study_commission,
            maintenance_commission=target.maintenance_commission,
            non_availability_fee=target.non_availability_fee,
            change_of_conditions_fee=target.change_of_conditions_fee,
            partial_cancellation_fee=target.partial_cancellation_fee,
            total_cancellation_fee=target.total_cancellation_fee,
            commission=target.commission,
            
            # Margin y garantías
            margin_call=target.margin_call,
            stop_out=target.stop_out,
            valuation_limit_in_euro=target.valuation_limit_in_euro,
            
            # Documentos
            credit_proposal=target.credit_proposal,
            pdf_contract=target.pdf_contract,
            
            # Foreign Keys (IDs)
            risky_product_id=target.risky_product_id,
            guarantee_type_id=target.guarantee_type_id,
            deadline_unit_id=target.deadline_unit_id,
            tactical_renewal_periodicity_id=target.tactical_renewal_periodicity_id,
            interest_rate_mode_id=target.interest_rate_mode_id,
            periodicity_id=target.periodicity_id,
            depreciation_rate_id=target.depreciation_rate_id,
            interest_instalments_periodicity_id=target.interest_instalments_periodicity_id,
            principal_repayments_periodicity_id=target.principal_repayments_periodicity_id,
            maintenance_fee_periodicity_id=target.maintenance_fee_periodicity_id,
            availability_commission_periodicity_id=target.availability_commission_periodicity_id,
            periodicity_of_the_guarantee_commission_id=target.periodicity_of_the_guarantee_commission_id,
            rating_frequency_id=target.rating_frequency_id,
            status_id=target.status_id,
        )
        with current_app.app_context():  
            db.session.add(audit)
        current_app.logger.info(f"Auditoría creada exitosamente para contrato {target.id}")  
        
    except Exception as e:
        current_app.logger.error(f"Error al crear auditoría para contrato {target.id}: {e}") 
        raise


@event.listens_for(Contract, 'after_insert')
def audit_contract_insert(mapper, connection, target):
    """Se ejecuta automáticamente después de insertar un Contract"""
    try:
        current_app.logger.info(f" Evento INSERT detectado para contrato {target.contract_number}")
        create_contract_audit(target, revtype=0)
    except Exception as e:
        current_app.logger.error(f"Error en audit_contract_insert: {e}") 


@event.listens_for(Contract, 'after_update')
def audit_contract_update(mapper, connection, target):
    """Se ejecuta automáticamente después de actualizar un Contract"""
    try:
        current_app.logger.info(f" Evento UPDATE detectado para contrato {target.contract_number}") 
        create_contract_audit(target, revtype=1)
    except Exception as e:
        current_app.logger.error(f"Error en audit_contract_update: {e}") 


@event.listens_for(Contract, 'after_delete')
def audit_contract_delete(mapper, connection, target):
    """Se ejecuta automáticamente después de eliminar un Contract"""
    try:
        current_app.logger.info(f" Evento DELETE detectado para contrato {target.contract_number}") 
        create_contract_audit(target, revtype=2)
    except Exception as e:
        current_app.logger.error(f"Error en audit_contract_delete: {e}") 