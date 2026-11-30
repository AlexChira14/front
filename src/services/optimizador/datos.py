"""Fuente de datos del optimizador de elegibilidad.

Fuente (variable OPTIMIZADOR_FUENTE):
- "auto" (por defecto): PostgreSQL si responde y la tabla del universo tiene datos; si no, JSON.
- "bbdd": siempre PostgreSQL.
- "json": siempre los ficheros de data/optimizador (OPTIMIZADOR_DATA_DIR para cambiar la carpeta).

Con PostgreSQL se leen las mismas tablas que usa el módulo de Colaterales (collateral, account_detail,
guarantee, pledged_assets, client_collateral, client) y el universo yyyymmdd_universo_isin_enriquecido.
Los JSON tienen esas mismas columnas, así que ambas fuentes pasan por el mismo código.

Los títulos pignorados siguen la regla de InvarianteRepository.get_elegibles: pignoración ISIN a ISIN
(pledged_assets) si existe; si no, % aplicado de la garantía (percentage_applied o amount_applied / valor).
"""
from __future__ import annotations

import functools
import json
import logging
import os
import socket
import threading
import time
from collections import OrderedDict
from pathlib import Path

import pandas as pd

from src.services.optimizador import motor, semilla

class _Log:
    """Logger de la aplicación Flask (current_app.logger, el que tiene los handlers del proyecto);
    fuera de una aplicación, el del módulo."""

    def __getattr__(self, nombre):
        try:
            from flask import current_app
            logger = current_app.logger
        except RuntimeError:
            logger = logging.getLogger(__name__)
        return getattr(logger, nombre)


log = _Log()

_DEFAULT_DIR = Path(__file__).resolve().parents[3] / "data" / "optimizador"
_TTL_FUENTE = 120      # segundos entre comprobaciones con PostgreSQL disponible
_TTL_SIN_BBDD = 600    # sin PostgreSQL se vuelve a probar con menos frecuencia
_TTL_CONTEXTO = 300    # segundos de vida del análisis con PostgreSQL
_lock = threading.RLock()
_cache: dict = {}

TABLAS_CARTERAS = ["collateral_type", "client", "collateral", "client_collateral", "account_detail", "guarantee",
                   "pledged_assets"]


def directorio_datos() -> Path:
    return Path(os.getenv("OPTIMIZADOR_DATA_DIR", str(_DEFAULT_DIR)))


# --------------------------------------------------------------------------
# Fuente
# --------------------------------------------------------------------------

def _probar_bbdd():
    from sqlalchemy import text

    from src.config import Config
    from src.extensions import db
    from src.models.invariante import Invariante

    host = (Config.DB_HOST or "localhost").strip()
    port = int(str(Config.DB_PORT or "5432").strip())
    try:
        socket.create_connection((host, port), timeout=1.0).close()
    except OSError:
        return False, f"Sin conexión con PostgreSQL ({host}:{port})"
    try:
        fila = db.session.execute(text(f"SELECT 1 FROM {Invariante.__tablename__} LIMIT 1")).first()
        if fila is None:
            return False, f"La tabla {Invariante.__tablename__} está vacía en PostgreSQL"
        return True, f"PostgreSQL · {str(Config.POSTGRES_DB).strip()}"
    except Exception as exc:  # tabla inexistente, credenciales, esquema...
        db.session.rollback()
        log.warning("Optimizador: PostgreSQL no disponible (%s)", exc)
        return False, f"PostgreSQL no disponible ({exc.__class__.__name__})"


def fuente(refrescar: bool = False) -> dict:
    """{"tipo": "bbdd" | "json", "detalle": texto para la interfaz}."""
    modo = os.getenv("OPTIMIZADOR_FUENTE", "auto").strip().lower()
    if modo == "json":
        return {"tipo": "json", "detalle": "Datos locales (OPTIMIZADOR_FUENTE=json)"}
    if modo == "bbdd":
        return {"tipo": "bbdd", "detalle": "PostgreSQL (OPTIMIZADOR_FUENTE=bbdd)"}
    with _lock:
        cache = _cache.get("fuente")
        if cache and not refrescar:
            ttl = _TTL_FUENTE if cache[1]["tipo"] == "bbdd" else _TTL_SIN_BBDD
            if time.monotonic() - cache[0] < ttl:
                return cache[1]
        ok, detalle = _probar_bbdd()
        valor = {"tipo": "bbdd", "detalle": detalle} if ok else {
            "tipo": "json", "detalle": f"{detalle}: se usan los datos locales de data/optimizador"}
        _cache["fuente"] = (time.monotonic(), valor)
        return valor


# --------------------------------------------------------------------------
# JSON
# --------------------------------------------------------------------------

def asegurar_datos() -> None:
    """Genera los JSON de demostración que falten (no sobrescribe los existentes)."""
    directorio = directorio_datos()
    if all((directorio / f"{t}.json").exists() for t in semilla.TABLAS):
        return
    with _lock:
        try:
            escritos = semilla.escribir(directorio)
        except OSError as exc:  # carpeta sin permiso de escritura: se usan en memoria (leer_tabla)
            log.warning("Optimizador: no se pueden escribir los datos de demostración en %s (%s); se usan en "
                        "memoria", directorio, exc)
            return
        if escritos:
            log.info("Optimizador: generados datos de demostración %s", escritos)


@functools.lru_cache(maxsize=1)
def _semilla_en_memoria() -> dict:
    return semilla.construir()[0]


def leer_tabla(tabla: str) -> list:
    asegurar_datos()
    try:
        with open(directorio_datos() / f"{tabla}.json", encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:   # no existe o no se puede leer: datos de demostración en memoria
        return _semilla_en_memoria()[tabla]


def _firma_json():
    directorio = directorio_datos()
    return tuple((directorio / f"{t}.json").stat().st_mtime_ns for t in semilla.TABLAS
                 if (directorio / f"{t}.json").exists())


# --------------------------------------------------------------------------
# PostgreSQL
# --------------------------------------------------------------------------

def _universo_bbdd() -> pd.DataFrame:
    """Universo de activos, solo con las columnas que usa el optimizador."""
    from sqlalchemy import select

    from src.extensions import db
    from src.models.invariante import Invariante

    columnas = [getattr(Invariante, c) for c in motor.COLUMNAS_UNIVERSO if hasattr(Invariante, c)]
    return pd.read_sql(select(*columnas), db.session.connection())


def _tablas_bbdd() -> dict:
    from sqlalchemy import select

    from src.extensions import db
    from src.models.account_detail import AccountDetail
    from src.models.client import Client
    from src.models.client_collateral import ClientCollateral
    from src.models.collateral import Collateral
    from src.models.constants.collateral_type import CollateralType
    from src.models.guarantee import Guarantee
    from src.models.pledged_assets import PledgedAssets

    session, conn = db.session, db.session.connection()

    def leer(query):
        return pd.read_sql(query.statement, conn)

    ad = leer(session.query(AccountDetail.id, AccountDetail.collateral_id, AccountDetail.isin,
                            AccountDetail.number_of_titles, AccountDetail.description)
              .filter(AccountDetail.number_of_titles > 0, AccountDetail.isin.isnot(None)))
    con_posiciones = select(AccountDetail.collateral_id).where(AccountDetail.number_of_titles > 0)
    return {
        "account_detail": ad,
        "collateral": leer(session.query(Collateral.id, Collateral.code, Collateral.type_id, Collateral.comment)
                           .filter(Collateral.id.in_(con_posiciones))),
        "collateral_type": leer(session.query(CollateralType.id, CollateralType.name)),
        "guarantee": leer(session.query(Guarantee.id, Guarantee.collateral_id, Guarantee.percentage_applied,
                                        Guarantee.amount_applied).filter(Guarantee.collateral_id.in_(con_posiciones))),
        "pledged_assets": leer(session.query(PledgedAssets.guarantee_id, PledgedAssets.account_detail_id,
                                             PledgedAssets.quantity)),
        "client_collateral": leer(session.query(ClientCollateral.collateral_id, ClientCollateral.client_id)
                                  .filter(ClientCollateral.collateral_id.in_(con_posiciones))),
        "client": leer(session.query(Client.id, Client.client_name, Client.first_surname, Client.second_surname)
                       .join(ClientCollateral, ClientCollateral.client_id == Client.id)
                       .filter(ClientCollateral.collateral_id.in_(con_posiciones))),
    }


# --------------------------------------------------------------------------
# Carteras del módulo de Colaterales
# --------------------------------------------------------------------------

def _df(filas, columnas) -> pd.DataFrame:
    df = filas if isinstance(filas, pd.DataFrame) else pd.DataFrame(filas)
    for col in columnas:
        if col not in df.columns:
            df[col] = None
    return df


def _num(valor):
    try:
        valor = float(valor)
    except (TypeError, ValueError):
        return None
    return None if valor != valor else valor


def construir_carteras(tablas: dict, universo: pd.DataFrame) -> list:
    """Carteras de valores en garantía a partir de las tablas (DataFrames o listas de filas)."""
    ad = _df(tablas["account_detail"], ["id", "collateral_id", "isin", "number_of_titles", "description"])
    col = _df(tablas["collateral"], ["id", "code", "type_id", "comment"])
    tipos = _df(tablas["collateral_type"], ["id", "name"])
    gar = _df(tablas["guarantee"], ["id", "collateral_id", "percentage_applied", "amount_applied"])
    pa = _df(tablas["pledged_assets"], ["guarantee_id", "account_detail_id", "quantity"])
    cc = _df(tablas["client_collateral"], ["collateral_id", "client_id"])
    cli = _df(tablas["client"], ["id", "client_name", "first_surname", "second_surname"])

    precios = {}
    for isin, nombre, precio in universo[["isin", "nombre_activo", "precio"]].itertuples(index=False):
        if isinstance(isin, str):
            precios[isin.strip().upper()] = (nombre, _num(precio))

    pignorado_isin = pa.groupby("account_detail_id")["quantity"].sum().to_dict() if len(pa) else {}
    # Si un colateral respalda varias garantías se toma la de id mayor, como InvarianteRepository
    garantia = ({r["collateral_id"]: r for r in gar.sort_values("id").drop_duplicates("collateral_id", keep="last")
                 .to_dict("records")} if len(gar) else {})
    nombre_tipo = dict(zip(tipos["id"], tipos["name"]))
    nombre_cliente = {
        r.id: " ".join(str(p) for p in (r.client_name, r.first_surname, r.second_surname) if p and p == p)
        for r in cli.itertuples(index=False)
    }
    titular = {}
    for r in cc.itertuples(index=False):
        titular.setdefault(r.collateral_id, nombre_cliente.get(r.client_id))

    # Posiciones agrupadas por colateral en una sola pasada (puede haber cientos de miles)
    posiciones_de = {}
    for f in ad.itertuples(index=False):
        posiciones_de.setdefault(f.collateral_id, []).append(f)

    carteras = []
    for c in col.sort_values("code").itertuples(index=False):
        filas = posiciones_de.get(c.id)
        if not filas:
            continue
        valor_cuenta = sum((_num(f.number_of_titles) or 0) * (precios.get(str(f.isin).strip().upper(), (None, 0))[1] or 0)
                           for f in filas)
        g = garantia.get(c.id)
        pct, regla = None, "Sin garantía registrada: se considera la posición completa"
        if g:
            p, importe = _num(g.get("percentage_applied")), _num(g.get("amount_applied"))
            if p is not None:
                pct = p / 100 if p > 1 else p
                regla = f"{pct * 100:.0f} % de la cuenta pignorado".replace(".", ",")
            elif importe is not None and valor_cuenta > 0:
                pct = min(1.0, importe / valor_cuenta)
                regla = f"Importe pignorado ({pct * 100:.0f} % de la cuenta)".replace(".", ",")
            else:
                regla = "Garantía sin % ni importe: se considera la posición completa"

        posiciones, isin_a_isin = [], False
        for f in filas:
            isin = str(f.isin).strip().upper()
            titulos = _num(f.number_of_titles) or 0.0
            nombre, precio = precios.get(isin, (None, None))
            if f.id in pignorado_isin:
                pignorados, isin_a_isin = float(pignorado_isin[f.id] or 0), True
            elif pct is not None:
                pignorados = titulos * pct
            else:
                pignorados = titulos
            posiciones.append({
                "isin": isin,
                "nombre": nombre or f.description or isin,
                "titulos": titulos,
                "titulos_pignorados": pignorados,
                "precio": precio,
                "valor_garantia": pignorados * precio if precio else None,
                "elegibilidad_hc": None,  # se toma del universo
            })
        if isin_a_isin:
            regla = "Pignoración ISIN a ISIN (pledged_assets)"
        if not any(p["precio"] for p in posiciones):
            continue  # no es una cartera de valores del universo (inmuebles, efectivo...)
        carteras.append({
            "origen": "col", "id": str(c.code), "codigo": str(c.code), "titular": titular.get(c.id),
            "tipo": nombre_tipo.get(c.type_id) or "Colateral", "descripcion": c.comment if c.comment == c.comment else None,
            "pignoracion": regla, "posiciones": posiciones,
        })
    return carteras


# --------------------------------------------------------------------------
# Contexto: universo + análisis de las carteras de Colaterales (con caché)
# --------------------------------------------------------------------------
# Con la base de datos real el cálculo puede tardar (universo de cientos de miles de ISIN, miles de
# colaterales), así que se hace en un hilo:
# - la primera vez la página muestra el progreso mientras se calcula;
# - cuando la caché caduca se sigue sirviendo la anterior y se recalcula en segundo plano.

_calculo = {"hilo": None, "error": None, "t_error": 0.0, "hechas": 0, "total": 0, "fase": "", "version": 0}
_detalles: "OrderedDict" = OrderedDict()   # últimos análisis completos abiertos (LRU)
_MAX_DETALLES = 64
_CAMPOS_RESUMEN = ("origen", "id", "codigo", "titular", "tipo", "descripcion", "pignoracion", "metricas")
_CAMPOS_POSICION = ("isin", "nombre", "titulos", "titulos_pignorados", "precio", "valor_garantia")


def _resumen(analisis: dict) -> dict:
    """Lo que necesitan el resumen, los KPI, la búsqueda y la ordenación."""
    return {k: analisis.get(k) for k in _CAMPOS_RESUMEN}


def _compactar(cartera: dict) -> dict:
    compacta = {k: v for k, v in cartera.items() if k != "posiciones"}
    compacta["posiciones"] = [tuple(p.get(k) for k in _CAMPOS_POSICION) for p in cartera["posiciones"]]
    return compacta


def _expandir(compacta: dict) -> dict:
    cartera = {k: v for k, v in compacta.items() if k != "posiciones"}
    cartera["posiciones"] = [dict(zip(_CAMPOS_POSICION, p), elegibilidad_hc=None) for p in compacta["posiciones"]]
    return cartera


def analisis_colateral(cartera_id: str):
    """Análisis completo (sustituciones, alternativas, criterios) de una cartera de Colaterales."""
    ctx = contexto()
    compacta = ctx["carteras"].get(cartera_id)
    if compacta is None:
        return None
    clave = (ctx["version"], cartera_id)
    with _lock:
        if clave in _detalles:
            _detalles.move_to_end(clave)
            return _detalles[clave]
    analisis = motor.analizar_cartera(_expandir(compacta), ctx["universo"])
    with _lock:
        _detalles[clave] = analisis
        while len(_detalles) > _MAX_DETALLES:
            _detalles.popitem(last=False)
    return analisis
_REINTENTO_TRAS_ERROR = 15   # segundos durante los que se muestra el último error sin recalcular


def _clave(f: dict):
    return f["tipo"], (_firma_json() if f["tipo"] == "json" else "bbdd")


def _calcular(f: dict, clave) -> dict:
    t0 = time.perf_counter()
    _calculo.update(hechas=0, total=0, fase="Leyendo el universo de activos y los colaterales")
    if f["tipo"] == "bbdd":
        df = _universo_bbdd()
        tablas = _tablas_bbdd()
    else:
        asegurar_datos()
        df = pd.DataFrame(leer_tabla(semilla.TABLA_UNIVERSO))
        tablas = {t: leer_tabla(t) for t in TABLAS_CARTERAS}
    t_lectura = time.perf_counter() - t0
    _calculo["fase"] = "Preparando el universo de activos"
    universo = motor.Universo(df)
    carteras = construir_carteras(tablas, df)
    _calculo.update(total=len(carteras), fase="Buscando activos similares con más elegibilidad para cada posición")
    # En memoria solo queda el resumen de cada cartera y sus posiciones compactas: con decenas de miles
    # de colaterales el análisis completo ocuparía gigas. El detalle se recalcula al abrir una cartera.
    resumenes, por_id = [], {}
    for c in carteras:
        resumenes.append(_resumen(motor.analizar_cartera(c, universo)))
        por_id.setdefault(c["id"], _compactar(c))
        _calculo["hechas"] += 1
    universo.compactar()
    _calculo["version"] += 1
    valor = {"fuente": f, "universo": universo, "colaterales": resumenes, "carteras": por_id,
             "version": _calculo["version"], "generado": time.strftime("%d/%m/%Y %H:%M")}
    _cache["contexto"] = {"clave": clave, "t": time.monotonic(), "valor": valor}
    log.info("Optimizador: %d carteras analizadas con un universo de %d activos (%s) en %.1f s "
             "(lectura %.1f s)", len(resumenes), len(universo), f["tipo"], time.perf_counter() - t0, t_lectura)
    return valor


def _lanzar(f: dict, clave):
    """Arranca el cálculo en un hilo, si no hay ya uno en marcha. Devuelve el hilo (o None si no hay
    aplicación Flask activa: entonces el que llama calcula directamente)."""
    try:
        from flask import current_app
        app = current_app._get_current_object()
    except RuntimeError:
        return None
    with _lock:
        hilo = _calculo["hilo"]
        if hilo is not None and hilo.is_alive():
            return hilo

        def trabajo():
            with app.app_context():
                try:
                    _calcular(f, clave)
                except Exception as exc:  # se muestra en la página
                    log.exception("Optimizador: error calculando el análisis de carteras")
                    _calculo.update(error=exc, t_error=time.monotonic())
                finally:
                    if f["tipo"] == "bbdd":
                        from src.extensions import db
                        db.session.remove()

        _calculo["error"] = None
        hilo = threading.Thread(target=trabajo, name="optimizador-contexto", daemon=True)
        _calculo["hilo"] = hilo
        hilo.start()
        return hilo


def contexto(refrescar: bool = False, espera: float | None = None) -> dict | None:
    """{"fuente", "universo" (motor.Universo), "colaterales" [resúmenes], "carteras" {id: cartera},
    "version", "generado"}. El análisis completo de una cartera se obtiene con analisis_colateral(id).

    - Caché vigente: se devuelve.
    - Caché caducada: se devuelve y se recalcula en segundo plano.
    - Sin caché (o refrescar=True): se calcula y se espera como mucho `espera` segundos (None: lo que
      haga falta). Si no termina a tiempo devuelve None; el progreso se consulta con estado().
    """
    f = fuente(refrescar)
    clave = _clave(f)
    cache = _cache.get("contexto")
    if cache and cache["clave"] == clave and not refrescar:
        if time.monotonic() - cache["t"] >= _TTL_CONTEXTO:
            _lanzar(f, clave)
        return cache["valor"]
    if refrescar:
        _cache.pop("contexto", None)
    hilo = _calculo["hilo"]
    if (_calculo["error"] is not None and not (hilo and hilo.is_alive())
            and time.monotonic() - _calculo["t_error"] < _REINTENTO_TRAS_ERROR):
        raise _calculo["error"]   # acaba de fallar: se informa en vez de relanzarlo en bucle

    for _intento in range(2):   # el hilo en marcha podía ser de otra fuente: se espera y se relanza
        hilo = _lanzar(f, clave)
        if hilo is None:
            return _calcular(f, clave)
        hilo.join(espera)
        cache = _cache.get("contexto")
        if cache and cache["clave"] == clave:
            return cache["valor"]
        if hilo.is_alive():
            return None
        if _calculo["error"] is not None:
            raise _calculo["error"]
    raise RuntimeError("No se ha podido calcular el análisis de carteras")


def estado() -> dict:
    """Progreso del cálculo: {"listo", "calculando", "error", "hechas", "total", "fase"}."""
    cache = _cache.get("contexto")
    hilo = _calculo["hilo"]
    calculando = hilo is not None and hilo.is_alive()
    return {"listo": bool(cache) and cache["clave"] == _clave(fuente()), "calculando": calculando,
            "error": None if calculando else _calculo["error"],
            "hechas": _calculo["hechas"], "total": _calculo["total"], "fase": _calculo["fase"]}
