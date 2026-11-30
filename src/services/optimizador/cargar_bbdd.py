"""Carga en PostgreSQL los datos de demostración de data/optimizador.

Uso (desde la raíz del proyecto, con el .env apuntando a la base de datos):
    python -m src.services.optimizador.cargar_bbdd              # simulación: informa sin escribir
    python -m src.services.optimizador.cargar_bbdd --ejecutar   # inserta y confirma (commit)

Es idempotente y no modifica filas existentes:
- Universo: inserta los ISIN que no existan (los datos reales tienen prioridad).
- collateral_type: se reutiliza el tipo con el mismo nombre; si no existe, se crea.
- client y collateral: se identifican por `code`; account_detail por (colateral, ISIN);
  guarantee por colateral sin contrato; pledged_assets por (garantía, posición).
Los id de los JSON solo sirven para relacionar las filas: en la base de datos los asigna la secuencia.
"""
from __future__ import annotations

import datetime as dt
import sys

from sqlalchemy import Date, DateTime


def _app():
    from flask import Flask

    from src.config import Config
    from src.extensions import db

    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    return app


def _valor(columna, valor):
    if valor is None or valor == "":
        return None
    if isinstance(columna.type, DateTime) and isinstance(valor, str):
        return dt.datetime.fromisoformat(valor)
    if isinstance(columna.type, Date) and isinstance(valor, str):
        return dt.date.fromisoformat(valor[:10])
    return valor


def _nuevo(modelo, fila: dict, **forzados):
    obj = modelo()
    columnas = modelo.__table__.columns
    for clave, valor in {**fila, **forzados}.items():
        if clave == "id" and clave not in forzados:
            continue
        if clave in columnas:
            setattr(obj, clave, _valor(columnas[clave], valor))
    return obj


def cargar(ejecutar: bool = False) -> dict:
    from src.extensions import db
    from src.models.account_detail import AccountDetail
    from src.models.client import Client
    from src.models.client_collateral import ClientCollateral
    from src.models.collateral import Collateral
    from src.models.constants.collateral_type import CollateralType
    from src.models.guarantee import Guarantee
    from src.models.invariante import Invariante
    from src.models.pledged_assets import PledgedAssets
    from src.services.optimizador import datos, semilla

    s = db.session
    tabla = datos.leer_tabla
    resumen = {}

    # Universo
    existentes = {i for (i,) in s.query(Invariante.isin)}
    nuevos = [f for f in tabla(semilla.TABLA_UNIVERSO) if f["isin"] not in existentes]
    s.add_all(_nuevo(Invariante, f, isin=f["isin"]) for f in nuevos)
    resumen[semilla.TABLA_UNIVERSO] = (len(nuevos), len(existentes & {f["isin"] for f in tabla(semilla.TABLA_UNIVERSO)}))

    # Tipos de colateral (por nombre)
    tipo_id = {}
    for f in tabla("collateral_type"):
        existente = s.query(CollateralType).filter(CollateralType.name == f["name"]).first()
        if existente is None:
            existente = CollateralType(name=f["name"])
            s.add(existente)
            s.flush()
        tipo_id[f["id"]] = existente.id

    def por_codigo(modelo, filas, **mapeos):
        ids, insertados = {}, 0
        for f in filas:
            obj = s.query(modelo).filter(modelo.code == f["code"]).first()
            if obj is None:
                obj = _nuevo(modelo, f, **{k: m(f) for k, m in mapeos.items()})
                s.add(obj)
                s.flush()
                insertados += 1
            ids[f["id"]] = obj.id
        return ids, insertados

    cliente_id, n = por_codigo(Client, tabla("client"))
    resumen["client"] = (n, len(cliente_id) - n)
    colateral_id, n = por_codigo(Collateral, tabla("collateral"), type_id=lambda f: tipo_id.get(f["type_id"]))
    resumen["collateral"] = (n, len(colateral_id) - n)

    n = 0
    for f in tabla("client_collateral"):
        col, cli = colateral_id[f["collateral_id"]], cliente_id[f["client_id"]]
        if s.get(ClientCollateral, (col, cli)) is None:
            s.add(_nuevo(ClientCollateral, f, collateral_id=col, client_id=cli))
            n += 1
    resumen["client_collateral"] = (n, len(tabla("client_collateral")) - n)

    posicion_id, n = {}, 0
    for f in tabla("account_detail"):
        col = colateral_id[f["collateral_id"]]
        obj = s.query(AccountDetail).filter(AccountDetail.collateral_id == col, AccountDetail.isin == f["isin"]).first()
        if obj is None:
            obj = _nuevo(AccountDetail, f, collateral_id=col)
            s.add(obj)
            s.flush()
            n += 1
        posicion_id[f["id"]] = obj.id
    resumen["account_detail"] = (n, len(posicion_id) - n)

    garantia_id, n = {}, 0
    for f in tabla("guarantee"):
        col = colateral_id[f["collateral_id"]]
        obj = s.query(Guarantee).filter(Guarantee.collateral_id == col, Guarantee.contract_id.is_(None)).first()
        if obj is None:
            obj = _nuevo(Guarantee, f, collateral_id=col, contract_id=None)
            s.add(obj)
            s.flush()
            n += 1
        garantia_id[f["id"]] = obj.id
    resumen["guarantee"] = (n, len(garantia_id) - n)

    n = 0
    for f in tabla("pledged_assets"):
        g, ad = garantia_id[f["guarantee_id"]], posicion_id[f["account_detail_id"]]
        if s.query(PledgedAssets).filter(PledgedAssets.guarantee_id == g, PledgedAssets.account_detail_id == ad).first() is None:
            s.add(_nuevo(PledgedAssets, f, guarantee_id=g, account_detail_id=ad))
            n += 1
    resumen["pledged_assets"] = (n, len(tabla("pledged_assets")) - n)

    if ejecutar:
        s.commit()
    else:
        s.rollback()
    return resumen


if __name__ == "__main__":
    ejecutar = "--ejecutar" in sys.argv
    with _app().app_context():
        resultado = cargar(ejecutar=ejecutar)
    print("Carga ejecutada (commit)." if ejecutar else "Simulación: no se ha escrito nada (usa --ejecutar).")
    for tabla, (insertadas, existentes) in resultado.items():
        print(f"  {tabla:40} nuevas: {insertadas:5}   ya existían: {existentes:5}")
