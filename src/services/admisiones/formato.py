"""Formato español de importes, porcentajes y fechas para el módulo de admisiones."""
import datetime as dt

VACIO = "—"


def num(value, decimals=0) -> str:
    if value in (None, ""):
        return VACIO
    text = f"{float(value):,.{decimals}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def eur(value, decimals=0) -> str:
    return VACIO if value in (None, "") else f"{num(value, decimals)} €"


def eur_compacto(value) -> str:
    if value in (None, ""):
        return VACIO
    value = float(value)
    if abs(value) >= 1_000_000:
        return f"{num(value / 1_000_000, 1)} M€"
    if abs(value) >= 1_000:
        return f"{num(value / 1_000)} k€"
    return f"{num(value)} €"


def pct(value, decimals=1) -> str:
    return VACIO if value in (None, "") else f"{num(value, decimals)} %"


def fecha(value) -> str:
    if not value:
        return VACIO
    try:
        return dt.date.fromisoformat(str(value)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(value)


def fecha_hora(value) -> str:
    if not value:
        return VACIO
    try:
        return dt.datetime.fromisoformat(str(value)).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(value)


def texto(value) -> str:
    return VACIO if value in (None, "") else str(value)
