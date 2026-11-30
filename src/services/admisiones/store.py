"""Persistencia y reglas del workflow de admisión.

Las solicitudes se guardan en un fichero JSON (ADMISIONES_DATA_PATH, por defecto
data/admisiones.json). Cada lectura va al disco para que los workers de gunicorn
compartan estado, y cada escritura es atómica y va protegida por un cerrojo de fichero.
Si el fichero no existe se genera con solicitudes de demostración.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path

try:  # Linux (Docker)
    import fcntl
except ImportError:  # Windows en local
    fcntl = None


# --------------------------------------------------------------------------
# Catálogo del workflow
# --------------------------------------------------------------------------

FASES = ["solicitud", "riesgos", "legal", "comite", "formalizacion"]
FASE_LABELS = {
    "solicitud": "Solicitud",
    "riesgos": "Riesgos",
    "legal": "Legal",
    "comite": "Comité",
    "formalizacion": "Formalización",
}

ESTADO_BORRADOR = "Borrador"
ESTADO_RIESGOS = "Pdte. riesgos"
ESTADO_LEGAL = "Pdte. legal"
ESTADO_COMITE = "Pdte. comité"
ESTADO_FORMALIZACION = "Pdte. formalización"
ESTADO_FORMALIZADA = "Formalizada"
ESTADO_DENEGADA = "Denegada"

ESTADOS = [
    ESTADO_BORRADOR, ESTADO_RIESGOS, ESTADO_LEGAL, ESTADO_COMITE,
    ESTADO_FORMALIZACION, ESTADO_FORMALIZADA, ESTADO_DENEGADA,
]
ESTADOS_EN_CURSO = [ESTADO_BORRADOR, ESTADO_RIESGOS, ESTADO_LEGAL, ESTADO_COMITE, ESTADO_FORMALIZACION]

# Fase que se puede editar en cada estado
FASE_DE_ESTADO = {
    ESTADO_BORRADOR: "solicitud",
    ESTADO_RIESGOS: "riesgos",
    ESTADO_LEGAL: "legal",
    ESTADO_COMITE: "comite",
    ESTADO_FORMALIZACION: "formalizacion",
}

ESTADO_TONO = {
    ESTADO_BORRADOR: "",
    ESTADO_RIESGOS: "info",
    ESTADO_LEGAL: "info",
    ESTADO_COMITE: "warning",
    ESTADO_FORMALIZACION: "warning",
    ESTADO_FORMALIZADA: "success",
    ESTADO_DENEGADA: "danger",
}

TIPOS_GARANTIA = ["Cartera de valores", "Fondos de inversión", "Renta fija", "Renta variable", "Depósito / efectivo"]
MODALIDADES_GARANTIA = ["% de cartera", "Individual"]
HAIRCUT_DEFECTO = {
    "Cartera de valores": 25.0,
    "Fondos de inversión": 20.0,
    "Renta fija": 10.0,
    "Renta variable": 35.0,
    "Depósito / efectivo": 0.0,
}
LTV_MAXIMO_POLITICA = 70.0

PRODUCTOS = ["Préstamo pignoraticio", "Póliza de crédito pignorada", "Línea Lombard"]
FINALIDADES = [
    "Inversión financiera", "Adquisición inmobiliaria", "Necesidades de liquidez",
    "Refinanciación", "Operación empresarial", "Otras",
]
SEGMENTOS = ["Banca privada", "Banca personal", "Family office", "Empresas", "Institucional"]
TIPOS_OPERACION = ["Nueva operación", "Renovación", "Ampliación de límite", "Novación"]

CHECKLIST_LEGAL = [
    ("kyc", "Identificación y KYC del cliente verificados"),
    ("pbc", "Prevención de blanqueo (PBC/FT) sin alertas"),
    ("poderes", "Capacidad y poderes de los firmantes"),
    ("titularidad", "Titularidad de los activos acreditada"),
    ("cargas", "Activos libres de cargas y embargos"),
    ("prenda", "Contrato de prenda revisado"),
    ("depositario", "Notificación al depositario preparada"),
    ("conyuge", "Consentimiento del cónyuge (si aplica)"),
]

VALIDACIONES_COMITE = [
    ("dict_riesgos", "Dictamen favorable de Riesgos"),
    ("dict_legal", "Dictamen favorable de Legal"),
    ("ltv_politica", "LTV dentro de la política de pignoración"),
    ("concentracion", "Concentración de la garantía aceptable"),
    ("rentabilidad", "Rentabilidad ajustada al riesgo"),
]


# --------------------------------------------------------------------------
# Persistencia
# --------------------------------------------------------------------------

_DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "admisiones.json"
_thread_lock = threading.RLock()


def _data_path() -> Path:
    return Path(os.getenv("ADMISIONES_DATA_PATH", str(_DEFAULT_PATH)))


@contextmanager
def _locked():
    path = _data_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _thread_lock:
        if fcntl is None:
            yield
            return
        with open(str(path) + ".lock", "w") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file, fcntl.LOCK_UN)


def _read_unlocked() -> dict:
    path = _data_path()
    if not path.exists():
        data = {"seq": 0, "solicitudes": []}
        _seed(data)
        _write_unlocked(data)
        return data
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_unlocked(data: dict) -> None:
    path = _data_path()
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def listar() -> list:
    with _locked():
        return _read_unlocked()["solicitudes"]


def obtener(sol_id: str):
    for sol in listar():
        if sol["id"] == sol_id:
            return sol
    return None


@contextmanager
def editar(sol_id: str):
    """Abre una solicitud para modificarla; se guarda al salir del bloque sin error."""
    with _locked():
        data = _read_unlocked()
        sol = next((s for s in data["solicitudes"] if s["id"] == sol_id), None)
        if sol is None:
            raise KeyError(sol_id)
        yield sol
        sol["actualizada"] = _now()
        _write_unlocked(data)


def crear(usuario: str) -> str:
    with _locked():
        data = _read_unlocked()
        sol = _nueva(data, usuario)
        data["solicitudes"].insert(0, sol)
        _write_unlocked(data)
        return sol["id"]


# --------------------------------------------------------------------------
# Reglas
# --------------------------------------------------------------------------

def _now() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def registrar(sol: dict, usuario: str, fase: str, accion: str, detalle: str = "") -> None:
    sol.setdefault("historial", []).append(
        {"fecha": _now(), "usuario": usuario, "fase": fase, "accion": accion, "detalle": detalle}
    )


def cambiar_estado(sol: dict, nuevo: str, usuario: str, fase: str, detalle: str = "") -> None:
    anterior = sol.get("estado")
    sol["estado"] = nuevo
    sol["estado_desde"] = _now()
    registrar(sol, usuario, fase, f"Cambio de estado: {anterior} → {nuevo}", detalle)


def fase_actual(sol: dict):
    return FASE_DE_ESTADO.get(sol.get("estado"))


def to_float(value, default=0.0) -> float:
    """Convierte números de formulario, admitiendo formato español (1.234,5)."""
    if value in (None, ""):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("€", "").replace("%", "").replace(" ", "").strip()
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return default


def normalizar_garantia(row: dict) -> dict:
    """Completa una fila de garantía con su valor pignorado y su valor ajustado por haircut.

    - "% de cartera": se pignora un porcentaje del valor de mercado de la cartera/cuenta.
    - "Individual": se pignora un instrumento concreto (títulos x precio), al 100 %.
    """
    tipo = row.get("tipo") or TIPOS_GARANTIA[0]
    modalidad = row.get("modalidad") or MODALIDADES_GARANTIA[0]
    valor = to_float(row.get("valor_mercado"))
    titulos = precio = None
    if modalidad == "Individual":
        titulos = to_float(row.get("titulos"))
        precio = to_float(row.get("precio"))
        if titulos and precio:
            valor = titulos * precio
        porcentaje = 100.0
    else:
        porcentaje = max(0.0, min(100.0, to_float(row.get("porcentaje"), 100.0)))
    haircut = row.get("haircut")
    haircut = HAIRCUT_DEFECTO.get(tipo, 20.0) if haircut in (None, "") else max(0.0, min(100.0, to_float(haircut)))
    pignorado = valor * porcentaje / 100
    return {
        "tipo": tipo,
        "modalidad": modalidad,
        "identificador": row.get("identificador") or "",
        "descripcion": row.get("descripcion") or "",
        "titulos": titulos,
        "precio": precio,
        "valor_mercado": round(valor, 2),
        "porcentaje": round(porcentaje, 2),
        "haircut": round(haircut, 2),
        "valor_pignorado": round(pignorado, 2),
        "valor_ajustado": round(pignorado * (1 - haircut / 100), 2),
    }


def metricas(sol: dict) -> dict:
    importe = to_float(sol.get("solicitud", {}).get("operacion", {}).get("importe"))
    garantias = [normalizar_garantia(g) for g in sol.get("solicitud", {}).get("garantias", [])]
    pignorado = sum(g["valor_pignorado"] for g in garantias)
    ajustado = sum(g["valor_ajustado"] for g in garantias)
    return {
        "importe": importe,
        "valor_pignorado": pignorado,
        "valor_ajustado": ajustado,
        "ltv": (importe / pignorado * 100) if pignorado else None,
        "ltv_ajustado": (importe / ajustado * 100) if ajustado else None,
        "cobertura": (ajustado / importe * 100) if importe else None,
        "n_garantias": len(garantias),
    }


def sumar_meses(fecha: dt.date, meses: int) -> dt.date:
    mes = fecha.month - 1 + meses
    year, month = fecha.year + mes // 12, mes % 12 + 1
    bisiesto = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    dias = [31, 29 if bisiesto else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return dt.date(year, month, min(fecha.day, dias))


def condiciones_garantia(sol: dict) -> dict:
    """LTV máximo aprobado y umbrales de reposición (margin call) y ejecución (stop-out)."""
    ltv_max = to_float(sol.get("riesgos", {}).get("ltv_propuesto"), LTV_MAXIMO_POLITICA) or LTV_MAXIMO_POLITICA
    return {
        "ltv_maximo": ltv_max,
        "ltv_reposicion": min(ltv_max + 5, 95.0),
        "ltv_ejecucion": min(ltv_max + 10, 98.0),
        "dias_reposicion": 3,
    }


def localidad_oficina(sol: dict) -> str:
    """Ciudad de la oficina ("0031 · Madrid Castellana" -> "Madrid")."""
    oficina = sol.get("solicitud", {}).get("oficina") or ""
    resto = oficina.split("·", 1)[-1].strip()
    return resto.split(" ")[0] if resto else ""


def dias_en_estado(sol: dict) -> int:
    try:
        desde = dt.datetime.fromisoformat(sol.get("estado_desde") or sol.get("creada"))
        return max(0, (dt.datetime.now() - desde).days)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------
# Datos iniciales
# --------------------------------------------------------------------------

def _nueva(data: dict, usuario: str, creada: str = None) -> dict:
    data["seq"] = data.get("seq", 0) + 1
    year = dt.date.today().year
    creada = creada or _now()
    sol = {
        "id": f"SOL-{year}-{data['seq']:04d}",
        "creada": creada,
        "actualizada": creada,
        "estado": ESTADO_BORRADOR,
        "estado_desde": creada,
        "creada_por": usuario,
        "solicitud": {
            "banquero": usuario,
            "oficina": "",
            "cliente": {"nombre": "", "documento": "", "tipo_persona": "Física", "residencia": "España", "cliente_desde": ""},
            "economicos": {"ingresos_anuales": None, "patrimonio_financiero": None, "endeudamiento": None, "rating": ""},
            "operacion": {"producto": PRODUCTOS[0], "importe": None, "divisa": "EUR", "plazo_meses": 12,
                          "finalidad": FINALIDADES[0], "detalle_finalidad": "", "tipo_interes": None},
            "garantias": [],
        },
        "riesgos": {},
        "legal": {},
        "comite": {},
        "formalizacion": {},
        "historial": [],
    }
    registrar(sol, usuario, "solicitud", "Solicitud creada", "Borrador iniciado por el banquero")
    sol["historial"][-1]["fecha"] = creada
    return sol


# --------------------------------------------------------------------------
# Carteras de ejemplo: 12 garantías por solicitud
# --------------------------------------------------------------------------

# Cuentas que se pignoran en modalidad "% de cartera": clave -> (tipo, prefijo de cuenta)
_CUENTAS = {
    "cv": ("Cartera de valores", "CV"),
    "cf": ("Fondos de inversión", "CF"),
    "rf": ("Renta fija", "CR"),
    "dp": ("Depósito / efectivo", "DP"),
    "cc": ("Depósito / efectivo", "CC"),
}

# Instrumentos que se pignoran en modalidad "Individual": clave -> (tipo, ISIN, descripción, precio en €)
# Datos de demostración: precios aproximados y emisiones de renta fija ilustrativas.
_INSTRUMENTOS = {
    "santander": ("Renta variable", "ES0113900J37", "Banco Santander", 6.20),
    "bbva": ("Renta variable", "ES0113211835", "BBVA", 11.40),
    "iberdrola": ("Renta variable", "ES0144580Y14", "Iberdrola", 13.60),
    "inditex": ("Renta variable", "ES0148396007", "Inditex", 48.50),
    "telefonica": ("Renta variable", "ES0178430E18", "Telefónica", 4.10),
    "amadeus": ("Renta variable", "ES0109067019", "Amadeus IT Group", 66.00),
    "sap": ("Renta variable", "DE0007164600", "SAP SE", 232.00),
    "asml": ("Renta variable", "NL0010273215", "ASML Holding", 655.00),
    "lvmh": ("Renta variable", "FR0000121014", "LVMH Moët Hennessy", 612.00),
    "apple": ("Renta variable", "US0378331005", "Apple Inc.", 195.00),
    "microsoft": ("Renta variable", "US5949181045", "Microsoft Corp.", 390.00),
    "amazon": ("Renta variable", "US0231351067", "Amazon.com Inc.", 175.00),
    "bono_es34": ("Renta fija", "ES0000012K20", "Bono del Estado 3,45 % 2034", 1012.50),
    "bono_es33": ("Renta fija", "ES0000012L52", "Obligación del Estado 3,15 % 2033", 998.00),
    "bund33": ("Renta fija", "DE0001102614", "Bund alemán 2,30 % 2033", 985.00),
    "oat32": ("Renta fija", "FR0014007L00", "OAT Francia 2,00 % 2032", 962.00),
    "corp_iber": ("Renta fija", "XS2244941063", "Iberdrola Finanzas 1,25 % 2030", 941.00),
    "corp_tef": ("Renta fija", "XS1550951211", "Telefónica Emisiones 1,93 % 2029", 968.00),
    "etf_world": ("Fondos de inversión", "IE00B4L5Y983", "iShares Core MSCI World UCITS ETF", 98.00),
    "etf_sp500": ("Fondos de inversión", "IE00B5BMR087", "iShares Core S&P 500 UCITS ETF", 560.00),
    "etf_em": ("Fondos de inversión", "IE00BKM4GZ66", "iShares Core MSCI EM IMI UCITS ETF", 33.00),
    "etf_corp": ("Fondos de inversión", "IE00B3F81R35", "iShares Core € Corp Bond UCITS ETF", 120.00),
    "etf_monetario": ("Fondos de inversión", "LU0290358497", "Xtrackers II EUR Overnight Rate Swap", 145.00),
}

# Perfiles de 12 posiciones. Cuenta: (clave, peso, % pignorado, descripción). Instrumento: (clave, peso).
_PERFILES = {
    "patrimonial": [
        ("cv", 20, 70, "Cartera discrecional perfil moderado"), ("cf", 10, 80, "Cartera de fondos de autor"),
        ("dp", 4, 100, "Depósito a plazo 12M"), ("bono_es34", 10), ("bund33", 7), ("oat32", 6),
        ("etf_world", 8), ("microsoft", 7), ("asml", 6), ("lvmh", 6), ("inditex", 5), ("iberdrola", 5),
    ],
    "tesoreria_empresa": [
        ("cf", 25, 100, "Fondos monetarios y RF corto plazo"), ("cv", 12, 60, "Cartera de tesorería"),
        ("dp", 6, 100, "Depósito a plazo 3M"), ("etf_monetario", 8), ("etf_corp", 6), ("bono_es33", 6),
        ("santander", 8), ("bbva", 7), ("iberdrola", 6), ("telefonica", 5), ("amadeus", 6), ("inditex", 5),
    ],
    "moderado": [
        ("cv", 22, 70, "Cartera asesorada global"), ("cf", 12, 80, "Cartera de fondos mixtos"),
        ("dp", 5, 100, "Depósito a plazo 12M"), ("bono_es34", 10), ("bono_es33", 7), ("bund33", 6),
        ("etf_world", 9), ("etf_sp500", 7), ("etf_corp", 6), ("iberdrola", 6), ("inditex", 5), ("sap", 5),
    ],
    "conservador": [
        ("rf", 25, 90, "Cartera RF investment grade"), ("cf", 10, 100, "Fondos monetarios"),
        ("dp", 8, 100, "Depósito a plazo 6M"), ("cc", 4, 100, "Cuenta de efectivo"),
        ("bono_es34", 10), ("bono_es33", 9), ("bund33", 8), ("oat32", 7), ("corp_iber", 6), ("corp_tef", 5),
        ("etf_corp", 5), ("etf_monetario", 3),
    ],
    "dinamico": [
        ("dp", 8, 100, "Depósito a plazo 12M"), ("cc", 3, 100, "Cuenta de efectivo"),
        ("cf", 6, 70, "Fondos de renta variable global"), ("apple", 14), ("microsoft", 12), ("amazon", 9),
        ("asml", 8), ("lvmh", 6), ("etf_sp500", 10), ("etf_world", 8), ("etf_em", 5), ("sap", 5),
    ],
    "concentrado": [
        ("cv", 14, 100, "Participaciones cotizadas del grupo"), ("santander", 30), ("bbva", 8),
        ("iberdrola", 6), ("inditex", 5), ("telefonica", 5), ("amadeus", 4),
        ("cf", 4, 100, "Fondos de renta variable España"), ("etf_sp500", 4), ("etf_em", 4),
        ("dp", 3, 100, "Depósito a plazo 3M"), ("cc", 2, 100, "Cuenta de efectivo"),
    ],
    "inicial": [
        ("cf", 20, 60, "Fondos mixtos"), ("cc", 3, 100, "Cuenta de efectivo"), ("dp", 5, 100, "Depósito a plazo 6M"),
        ("etf_world", 10), ("etf_sp500", 8), ("etf_em", 4), ("etf_corp", 6), ("bono_es33", 6),
        ("iberdrola", 5), ("santander", 4), ("inditex", 4), ("telefonica", 3),
    ],
}


def _cartera(perfil: str, total_pignorado: float, oficina: str, semilla: int) -> list:
    """Construye las garantías de un perfil repartiendo `total_pignorado` según los pesos.

    Es determinista: la misma llamada produce siempre las mismas cuentas, títulos e importes.
    """
    posiciones = _PERFILES[perfil]
    suma_pesos = sum(p[1] for p in posiciones)
    garantias = []
    for n, posicion in enumerate(posiciones, start=1):
        objetivo = total_pignorado * posicion[1] / suma_pesos
        if posicion[0] in _CUENTAS:
            clave, _, porcentaje, descripcion = posicion
            tipo, prefijo = _CUENTAS[clave]
            garantias.append({
                "tipo": tipo, "modalidad": "% de cartera",
                "identificador": f"{prefijo}-{oficina}-{(semilla * 7919 + n * 104729) % 900000 + 100000}",
                "descripcion": descripcion,
                "valor_mercado": round(objetivo / (porcentaje / 100), -3),
                "porcentaje": porcentaje,
            })
        else:
            tipo, isin, descripcion, precio = _INSTRUMENTOS[posicion[0]]
            garantias.append({
                "tipo": tipo, "modalidad": "Individual", "identificador": isin, "descripcion": descripcion,
                "titulos": max(1, round(objetivo / precio)), "precio": precio,
            })
    return [normalizar_garantia(g) for g in garantias]


def _seed(data: dict) -> None:
    """Solicitudes de ejemplo repartidas por todas las fases del workflow, con 12 garantías cada una."""
    hoy = dt.datetime.now().replace(microsecond=0)

    # "cartera": (perfil, valor pignorado total). El total fija el LTV de cada historia.
    ejemplos = [
        {
            "cliente": ("Lucía Fernández Ortega", "12345678Z", "Física"), "banquero": "Marta Ruiz", "oficina": "0031 · Madrid Castellana",
            "economicos": (420000, 6800000, 350000, "A"),
            "op": ("Línea Lombard", 1500000, 36, "Inversión financiera", "Diversificación en mercados privados", 3.25),
            "cartera": ("patrimonial", 2680000),
            "hasta": "formalizada", "dias": 21,
        },
        {
            "cliente": ("Inversiones Tramontana SL", "B87654321", "Jurídica"), "banquero": "Javier Soler", "oficina": "0102 · Barcelona Diagonal",
            "economicos": (2100000, 14500000, 1200000, "BBB+"),
            "op": ("Póliza de crédito pignorada", 4000000, 24, "Operación empresarial", "Financiación puente para adquisición", 3.6),
            "cartera": ("tesoreria_empresa", 6550000),
            "hasta": "formalizacion", "dias": 12,
        },
        {
            "cliente": ("Carlos Martín Vidal", "50123456K", "Física"), "banquero": "Marta Ruiz", "oficina": "0031 · Madrid Castellana",
            "economicos": (310000, 2900000, 80000, "A-"),
            "op": ("Préstamo pignoraticio", 800000, 60, "Adquisición inmobiliaria", "Compra de segunda residencia", 3.4),
            "cartera": ("moderado", 1510000),
            "hasta": "comite", "dias": 6,
        },
        {
            "cliente": ("Familia Aranguren FO", "B11223344", "Jurídica"), "banquero": "Elena Pardo", "oficina": "0210 · Bilbao Gran Vía",
            "economicos": (950000, 22000000, 0, "AA-"),
            "op": ("Línea Lombard", 5000000, 12, "Necesidades de liquidez", "Liquidez táctica para capital calls", 3.1),
            "cartera": ("conservador", 8060000),
            "hasta": "legal", "dias": 4,
        },
        {
            "cliente": ("Andrea Gómez Lis", "71234567H", "Física"), "banquero": "Javier Soler", "oficina": "0102 · Barcelona Diagonal",
            "economicos": (180000, 1100000, 60000, "BBB"),
            "op": ("Préstamo pignoraticio", 450000, 48, "Refinanciación", "Cancelación de deuda en otra entidad", 3.8),
            "cartera": ("dinamico", 652000),
            "hasta": "riesgos", "dias": 2,
        },
        {
            "cliente": ("Grupo Navalón Holding SA", "A55667788", "Jurídica"), "banquero": "Elena Pardo", "oficina": "0210 · Bilbao Gran Vía",
            "economicos": (5200000, 30000000, 9000000, "BBB-"),
            "op": ("Póliza de crédito pignorada", 7500000, 36, "Operación empresarial", "Circulante del grupo", 4.1),
            "cartera": ("concentrado", 9500000),
            "hasta": "denegada", "dias": 15,
        },
        {
            "cliente": ("Pablo Iglesias Roca", "33445566P", "Física"), "banquero": "Marta Ruiz", "oficina": "0031 · Madrid Castellana",
            "economicos": (150000, 700000, None, ""),
            "op": ("Préstamo pignoraticio", 250000, 24, "Inversión financiera", "", None),
            "cartera": ("inicial", 312000),
            "hasta": "borrador", "dias": 1,
        },
    ]

    for ej in reversed(ejemplos):
        creada_dt = hoy - dt.timedelta(days=ej["dias"], hours=3)
        sol = _nueva(data, ej["banquero"], creada=creada_dt.isoformat())
        s = sol["solicitud"]
        s["banquero"], s["oficina"] = ej["banquero"], ej["oficina"]
        nombre, doc, tipo = ej["cliente"]
        s["cliente"].update({"nombre": nombre, "documento": doc, "tipo_persona": tipo, "cliente_desde": "2015-03-01"})
        ing, pat, deu, rat = ej["economicos"]
        s["economicos"].update({"ingresos_anuales": ing, "patrimonio_financiero": pat, "endeudamiento": deu, "rating": rat})
        prod, imp, plazo, fin, det, tipo_int = ej["op"]
        s["operacion"].update({"producto": prod, "importe": imp, "plazo_meses": plazo, "finalidad": fin,
                               "detalle_finalidad": det, "tipo_interes": tipo_int})
        s["garantias"] = _cartera(*ej["cartera"], oficina=ej["oficina"][:4], semilla=int(doc[1:8]) if doc[1:8].isdigit() else len(nombre))
        m = metricas(sol)
        hasta = ej["hasta"]
        paso = dt.timedelta(days=max(1, ej["dias"] // 5))
        reloj = {"t": creada_dt}

        def avanzar(nuevo, usuario, fase, detalle=""):
            reloj["t"] += paso
            cambiar_estado(sol, nuevo, usuario, fase, detalle)
            sol["estado_desde"] = sol["historial"][-1]["fecha"] = reloj["t"].isoformat()

        def fecha_paso():
            return (reloj["t"] + paso).isoformat()

        data["solicitudes"].insert(0, sol)
        if hasta == "borrador":
            continue

        registrar(sol, ej["banquero"], "solicitud", "Datos de la solicitud guardados", "Cliente, operación y garantías")
        sol["historial"][-1]["fecha"] = creada_dt.isoformat()
        avanzar(ESTADO_RIESGOS, ej["banquero"], "solicitud", "Solicitud enviada a Riesgos")
        if hasta == "riesgos":
            continue

        ko = hasta == "denegada"
        sol["riesgos"] = {
            "analisis_cliente": "Endeudamiento elevado del grupo y dependencia de un único activo cotizado." if ko
            else "Cliente con patrimonio financiero relevante y capacidad de pago acreditada.",
            "segmento": "Empresas" if tipo == "Jurídica" else "Banca privada",
            "tipo_operacion": "Nueva operación",
            "ltv_propuesto": 50.0 if ko else round(min(LTV_MAXIMO_POLITICA, (m["ltv"] or 0) + 5), 1),
            "analisis_garantia": "Garantía concentrada en renta variable española: un único emisor supera el 30 % "
                                 "del valor pignorado, con alta volatilidad." if ko
            else "Garantía diversificada en 12 posiciones líquidas, con valoración diaria.",
            "conclusiones": "No se cumple la política de concentración ni el LTV máximo para renta variable." if ko
            else "Operación alineada con la política de préstamos pignorados.",
            "dictamen": "KO" if ko else "OK",
            "usuario": "Equipo de Riesgos",
            "fecha": fecha_paso(),
        }
        if ko:
            avanzar(ESTADO_DENEGADA, "Equipo de Riesgos", "riesgos", "Dictamen de Riesgos: KO")
            continue
        avanzar(ESTADO_LEGAL, "Equipo de Riesgos", "riesgos", "Dictamen de Riesgos: OK")
        if hasta == "legal":
            continue

        sol["legal"] = {
            "checklist": [k for k, _ in CHECKLIST_LEGAL if k != "conyuge"],
            "observaciones": "Documentación completa. Prenda sobre valores conforme al modelo estándar.",
            "dictamen": "OK", "usuario": "Asesoría Jurídica", "fecha": fecha_paso(),
        }
        avanzar(ESTADO_COMITE, "Asesoría Jurídica", "legal", "Dictamen de Legal: OK")
        if hasta == "comite":
            continue

        sol["comite"] = {
            "resumen_ejecutivo": f"Se propone aprobar {prod.lower()} por el importe solicitado, "
                                 "con garantía pignorada y LTV dentro de política.",
            "validaciones": [k for k, _ in VALIDACIONES_COMITE],
            "responsable": "Comité de Riesgos de Crédito",
            "fecha_comite": (reloj["t"] + paso).date().isoformat(),
            "dictamen": "OK", "usuario": "Secretaría del Comité", "fecha": fecha_paso(),
        }
        avanzar(ESTADO_FORMALIZACION, "Secretaría del Comité", "comite", "Comité: operación aprobada")
        if hasta == "formalizacion":
            continue

        sol["formalizacion"] = {
            "numero_contrato": f"ADM-{sol['id'][-4:]}",
            "fecha_firma": (reloj["t"] + paso).date().isoformat(),
            "localidad": "Madrid",
            "notario": "D.ª Elena Prieto Carrasco",
            "apoderado_banco": "D. Andrés Molina Vega",
            "representante": "", "cargo_representante": "",
            "resultado_alta": "Datos de demostración: alta simulada en Contratos",
            "contrato_id": None,
            "usuario": "Middle Office", "fecha": fecha_paso(),
        }
        avanzar(ESTADO_FORMALIZADA, "Middle Office", "formalizacion", "Operación formalizada y enviada a Contratos")
