"""Indicadores de cartera para la vista de inicio."""
from typing import Optional

from flask import current_app
from sqlalchemy import func

from src.extensions import db
from src.models.client import Client
from src.models.collateral import Collateral
from src.models.constants.risky_product import RiskyProduct
from src.models.constants.status import Status
from src.models.contract import Contract
from src.models.notice import Notice

CONS_ACTIVE_STATUS = "Activo"
CONS_MAX_RECENT_NOTICES = 4


def get_portfolio_summary() -> Optional[dict]:
    """Resumen de la cartera, o None si no se puede consultar.

    La vista de inicio también da acceso a la operativa diaria, así que un fallo
    aquí nunca debe impedir que se pinte: quien llama muestra un estado vacío.
    """
    try:
        status_rows = (
            db.session.query(
                Status.name,
                func.count(Contract.id),
                func.coalesce(func.sum(Contract.amount_granted_euros), 0),
            )
            .select_from(Contract)
            .outerjoin(Status, Contract.status_id == Status.id)
            .group_by(Status.name)
            .all()
        )

        product_rows = (
            db.session.query(RiskyProduct.name, func.sum(Contract.amount_granted_euros).label("amount"))
            .select_from(Contract)
            .join(RiskyProduct, Contract.risky_product_id == RiskyProduct.id)
            .join(Status, Contract.status_id == Status.id)
            .filter(Status.name == CONS_ACTIVE_STATUS)
            .group_by(RiskyProduct.name)
            .order_by(func.sum(Contract.amount_granted_euros).desc())
            .all()
        )

        notice_rows = (
            db.session.query(Notice.name, Notice.date, Contract.id, Contract.contract_number)
            .join(Contract, Notice.contract_id == Contract.id)
            .order_by(Notice.date.desc().nulls_last(), Notice.id.desc())
            .limit(CONS_MAX_RECENT_NOTICES)
            .all()
        )

        active = next((row for row in status_rows if row[0] == CONS_ACTIVE_STATUS), (None, 0, 0))

        return {
            "active_contracts": active[1],
            "active_amount": float(active[2]),
            "total_contracts": sum(row[1] for row in status_rows),
            "clients": db.session.query(func.count(Client.id)).scalar(),
            "collaterals": db.session.query(func.count(Collateral.id)).scalar(),
            "by_status": [(row[0], row[1]) for row in status_rows if row[0]],
            "by_product": [(row[0], float(row[1] or 0)) for row in product_rows],
            "notices": [
                {"name": row[0], "date": row[1], "contract_id": row[2], "contract_number": row[3]}
                for row in notice_rows
            ],
        }
    except Exception:
        current_app.logger.exception("No se ha podido calcular el resumen de cartera")
        db.session.rollback()
        return None
