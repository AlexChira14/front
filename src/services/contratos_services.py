from src.models._model_contract import Contract 
from flask import current_app
from src.models.repository.outstanding_balance_repository import OutstandingBalanceRepository
from src.models.repository.contract_repository import ContractRepository
from src.extensions import db
from src.models.outstanding_balance import OutstandingBalance
from typing import Dict, Optional

def update_avales_dispuestos(contract_info: Dict[str, str]) -> None:
    logger = current_app.logger
    logger.info("Attempting to store backed guarantee value")

    contract_code: str = contract_info.get("numero-contrato", "").strip()
    if not contract_code:
        logger.warning("Contract number missing")
        return

    # Only process backed guarantees
    if not contract_code.startswith(("10", "00")):
        logger.info("Not a backed guarantee; update of outstanding balance skipped")
        return

    valuation_limit_raw: Optional[str] = contract_info.get("importe-concedido-euros")
    if valuation_limit_raw is None:
        logger.info("Limit undefined; cannot update outstanding balance")
        return

    try:
        valuation_limit = float(valuation_limit_raw)
    except (TypeError, ValueError):
        logger.error("Invalid valuation limit value: %r", valuation_limit_raw)
        return

    session = db.session
    repo_contract = ContractRepository(session)
    repo_outstanding = OutstandingBalanceRepository(session)

    try:
        contract = repo_contract.find_contract_by_contract_number(contract_code)
        if not contract:
            logger.error(
                "Outstanding balance generation failed: contract %s not found",
                contract_code
            )
            return

        balance = OutstandingBalance(
            outstanding_balance=valuation_limit,
            contract_id=contract.id
        )

        repo_outstanding.save(balance)

        logger.info(
            "Outstanding balance saved successfully | contract=%s | amount=%s",
            contract_code,
            valuation_limit
        )

    except Exception:
        logger.exception(
            "Failed updating backed guarantee value | contract=%s",
            contract_code
        )
