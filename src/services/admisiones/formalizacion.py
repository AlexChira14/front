"""Alta de una solicitud formalizada en los módulos de Contratos y Clientes.

Crea el contrato (estado "Activo"), localiza o crea el cliente por número de
documento y lo vincula como interviniente titular. Si la base de datos no está
disponible, devuelve el error para que quede registrado en el historial y pueda
reintentarse desde la propia solicitud.
"""
import datetime as dt

from flask import current_app

from src.services.admisiones import store


def _fecha(value):
    try:
        return dt.date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def enviar_a_contratos(sol: dict) -> dict:
    """Devuelve {"ok": bool, "contrato_id": int|None, "cliente_id": int|None, "mensaje": str}."""
    from src.extensions import db
    from src.models._model_contract import Contract
    from src.models.client import Client
    from src.models.client_contract import ClientContract
    from src.models.constants.intervention_type import InterventionType
    from src.models.constants.status import Status

    s, form = sol["solicitud"], sol.get("formalizacion", {})
    cli, op = s["cliente"], s["operacion"]
    numero = form.get("numero_contrato")
    firma = _fecha(form.get("fecha_firma")) or dt.date.today()
    aprobacion = _fecha(sol.get("comite", {}).get("fecha_comite"))
    plazo = int(store.to_float(op.get("plazo_meses"), 0)) or None
    importe = store.to_float(op.get("importe"))

    try:
        if db.session.query(Contract.id).filter(Contract.contract_number == numero).first():
            return {"ok": False, "contrato_id": None, "cliente_id": None,
                    "mensaje": f"Ya existe un contrato con número {numero}."}

        status_id = db.session.query(Status.id).filter(Status.name == "Activo").scalar()
        contrato = Contract(
            contract_number=numero,
            source_system="ADMISIONES",
            operation_destination=op.get("finalidad"),
            operation_currency=op.get("divisa") or "EUR",
            amount_granted_currency=importe,
            amount_granted_euros=importe,
            deadline=plazo,
            banker=s.get("banquero"),
            office=s.get("oficina"),
            request_date=_fecha(sol.get("creada")),
            approval_date=aprobacion,
            notary_sign_date=firma,
            formalization_date=firma,
            expiry_date=store.sumar_meses(firma, plazo) if plazo else None,
            operation_without_maturity=not plazo,
            approval_user=sol.get("comite", {}).get("responsable"),
            formalization_user=form.get("usuario"),
            initial_annual_interest_rate=(store.to_float(op.get("tipo_interes")) / 100) if op.get("tipo_interes") else None,
            credit_proposal=sol["id"],
            status_id=status_id,
        )
        db.session.add(contrato)
        db.session.flush()

        cliente = None
        if cli.get("documento"):
            cliente = db.session.query(Client).filter(Client.document_number == cli["documento"]).first()
        if cliente is None:
            cliente = Client(
                code=f"ADM-{cli.get('documento') or sol['id']}",
                source_system="ADMISIONES",
                document_number=cli.get("documento"),
                client_name=cli.get("nombre"),
                country_of_residence=cli.get("residencia"),
                income_amount=store.to_float(s["economicos"].get("ingresos_anuales")) or None,
                is_active=True,
                start_date=firma,
            )
            db.session.add(cliente)
            db.session.flush()

        titular = db.session.query(InterventionType.id).filter(InterventionType.name.ilike("%titular%")).scalar()
        db.session.add(ClientContract(
            contract_id=contrato.id,
            client_id=cliente.id,
            intervention_type_id=titular,
            order_of_intervention=1,
            percentage_guaranteed=100.0,
            start_date_of_intervention=firma,
        ))
        db.session.commit()
        return {"ok": True, "contrato_id": contrato.id, "cliente_id": cliente.id,
                "mensaje": f"Contrato {numero} dado de alta y cliente vinculado como titular."}
    except Exception as exc:  # BD no disponible o datos maestros incompletos
        try:
            db.session.rollback()
        except Exception:
            pass
        try:
            current_app.logger.exception("Error dando de alta la solicitud %s en Contratos", sol.get("id"))
        except Exception:
            pass
        return {"ok": False, "contrato_id": None, "cliente_id": None,
                "mensaje": f"No se pudo dar de alta en Contratos: {type(exc).__name__}."}
