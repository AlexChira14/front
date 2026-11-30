"""Carteras subidas en CSV al optimizador de elegibilidad.

Formato (cabeceras flexibles, sin importar mayúsculas ni tildes; separador ; , o tabulador):
    ISIN ; Nombre de la garantía ; Valor garantía ; elegibilidad_hc ; Títulos pignorados [; Cartera]
- elegibilidad_hc admite fracción (0,6950) o porcentaje (69,5 %). Si falta, se toma del universo.
- Valor garantía: si falta, títulos pignorados × precio del universo.
- La columna opcional «Cartera» permite subir varias carteras en un mismo fichero.

Las carteras se guardan en data/optimizador/carteras_csv.json (escritura atómica y con cerrojo),
para poder consultarlas después y llevarlas con el resto de datos. Solo se escribe al subir o eliminar
una cartera: si la carpeta no admite escritura, el resto del módulo funciona igual.
"""
from __future__ import annotations

import base64
import csv
import datetime as dt
import functools
import io
import json
import os
import re
import threading
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from src.services.optimizador import datos, motor, semilla

try:  # Linux (Docker)
    import fcntl
except ImportError:  # Windows en local
    fcntl = None

FICHERO = "carteras_csv.json"
CABECERA_PLANTILLA = ["ISIN", "Nombre de la garantía", "Valor garantía", "elegibilidad_hc", "Títulos pignorados"]
MAX_FILAS = 5000
_lock = threading.RLock()

# campo -> sinónimos de cabecera (normalizados), por prioridad
_SINONIMOS = {
    "isin": ["isin", "codigo isin", "cod isin"],
    "elegibilidad_hc": ["elegibilidad hc", "elegibilidad recortada", "eleg hc", "elegibilidad"],
    "titulos_pignorados": ["titulos pignorados", "n titulos pignorados", "no titulos pignorados", "num titulos pignorados",
                           "numero titulos pignorados", "numero de titulos pignorados", "titulos"],
    "valor_garantia": ["valor garantia", "valor de la garantia", "valor de garantia", "valor garantia eur",
                       "valor pignorado", "valor", "importe", "valoracion"],
    "nombre": ["nombre de la garantia", "nombre garantia", "nombre de garantia", "nombre activo", "nombre",
               "descripcion", "garantia", "activo"],
    "cartera": ["cartera", "id cartera", "codigo cartera", "nombre cartera", "colateral", "codigo colateral"],
}
_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
_MILES = re.compile(r"^-?[1-9]\d{0,2}(\.\d{3})+$")


def _norm(texto) -> str:
    texto = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto.replace("º", "o").replace("ª", "a")).split())


def numero(valor):
    """Número en formato español o anglosajón: 1.234,56 · 1,234.56 · 1234.56 · 69,5 %."""
    if valor is None:
        return None
    texto = str(valor).strip().replace("€", "").replace("%", "").replace(" ", "").replace(" ", "")
    if not texto:
        return None
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".") if texto.count(",") == 1 else texto.replace(",", "")
    elif _MILES.match(texto):
        texto = texto.replace(".", "")
    try:
        return float(texto)
    except ValueError:
        return None


def isin_valido(isin: str) -> bool:
    return bool(_ISIN.match(isin)) and semilla.digito_control_isin(isin[:11]) == isin[11]


# --------------------------------------------------------------------------
# Lectura del CSV
# --------------------------------------------------------------------------

def _texto(contenido: bytes) -> str:
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    return contenido.decode("utf-8", errors="replace")


def _separador(texto: str) -> str:
    primera = next((linea for linea in texto.splitlines() if linea.strip()), "")
    return max([";", ",", "\t", "|"], key=primera.count)


def _mapear_cabeceras(cabeceras) -> dict:
    normalizadas = [_norm(c) for c in cabeceras]
    usadas, mapa = set(), {}
    for campo, sinonimos in _SINONIMOS.items():
        for sinonimo in sinonimos:
            idx = next((i for i, c in enumerate(normalizadas) if c == sinonimo and i not in usadas), None)
            if idx is not None:
                mapa[campo] = idx
                usadas.add(idx)
                break
    return mapa


def leer_csv(contents: str, nombre_fichero: str) -> dict:
    """Interpreta el `contents` de dcc.Upload.

    Devuelve {"carteras": [{"nombre", "posiciones": [...]}, ...], "errores": [...], "avisos": [...]}.
    """
    errores, avisos = [], []
    try:
        _tipo, datos_b64 = contents.split(",", 1)
        texto = _texto(base64.b64decode(datos_b64))
    except (ValueError, AttributeError):
        return {"carteras": [], "errores": ["No se ha podido leer el fichero."], "avisos": []}

    filas = list(csv.reader(io.StringIO(texto), delimiter=_separador(texto)))
    filas = [f for f in filas if any(c.strip() for c in f)]
    if len(filas) < 2:
        return {"carteras": [], "errores": ["El fichero no tiene filas de datos."], "avisos": []}
    if len(filas) > MAX_FILAS + 1:
        return {"carteras": [], "errores": [f"El fichero supera el máximo de {MAX_FILAS} filas."], "avisos": []}

    mapa = _mapear_cabeceras(filas[0])
    if "isin" not in mapa:
        return {"carteras": [], "errores": ["Falta la columna ISIN. Descarga la plantilla para ver el formato."],
                "avisos": []}
    if "valor_garantia" not in mapa and "titulos_pignorados" not in mapa:
        return {"carteras": [], "errores": ["Falta la columna «Valor garantía» (o «Títulos pignorados»)."],
                "avisos": []}
    for campo, etiqueta in (("nombre", "Nombre de la garantía"), ("elegibilidad_hc", "elegibilidad_hc"),
                            ("titulos_pignorados", "Títulos pignorados")):
        if campo not in mapa:
            avisos.append(f"No hay columna «{etiqueta}»: se completa con el universo de activos cuando es posible.")

    base = Path(nombre_fichero or "cartera.csv").stem.replace("_", " ").strip() or "Cartera CSV"
    grupos: dict = {}
    for n, fila in enumerate(filas[1:], start=2):
        def celda(campo):
            idx = mapa.get(campo)
            return fila[idx].strip() if idx is not None and idx < len(fila) else ""

        isin = celda("isin").upper().replace(" ", "")
        if not isin:
            continue
        if not _ISIN.match(isin):
            errores.append(f"Fila {n}: «{isin}» no es un ISIN válido.")
            continue
        if not isin_valido(isin):
            avisos.append(f"Fila {n}: el dígito de control del ISIN {isin} no es correcto.")
        valor = numero(celda("valor_garantia"))
        titulos = numero(celda("titulos_pignorados"))
        if valor is None and titulos is None:
            errores.append(f"Fila {n} ({isin}): sin valor de garantía ni títulos pignorados.")
            continue
        if (valor is not None and valor < 0) or (titulos is not None and titulos < 0):
            errores.append(f"Fila {n} ({isin}): importes negativos.")
            continue
        eleg = numero(celda("elegibilidad_hc"))
        if eleg is not None:
            eleg = eleg / 100 if eleg > 1.5 else eleg
            if not 0 <= eleg <= 1:
                errores.append(f"Fila {n} ({isin}): elegibilidad_hc fuera de rango.")
                continue
        cartera = celda("cartera") or base
        posiciones = grupos.setdefault(cartera, {})
        if isin in posiciones:
            previa = posiciones[isin]
            avisos.append(f"Fila {n}: {isin} repetido en «{cartera}»; se suman sus importes.")
            previa["valor_garantia"] = (previa["valor_garantia"] or 0) + (valor or 0) if valor is not None else previa["valor_garantia"]
            previa["titulos_pignorados"] = ((previa["titulos_pignorados"] or 0) + (titulos or 0)
                                            if titulos is not None else previa["titulos_pignorados"])
            continue
        posiciones[isin] = {"isin": isin, "nombre": celda("nombre") or None, "valor_garantia": valor,
                            "elegibilidad_hc": eleg, "titulos_pignorados": titulos}

    carteras = [{"nombre": nombre, "posiciones": list(pos.values())} for nombre, pos in grupos.items() if pos]
    if not carteras and not errores:
        errores.append("No se ha encontrado ninguna posición válida.")
    return {"carteras": carteras, "errores": errores, "avisos": avisos}


# --------------------------------------------------------------------------
# Persistencia
# --------------------------------------------------------------------------

class SinPermisoEscritura(Exception):
    """La carpeta de datos no admite escritura para el usuario de la aplicación."""


def _ruta() -> Path:
    return datos.directorio_datos() / FICHERO


def _sin_permiso(exc: OSError) -> SinPermisoEscritura:
    carpeta = _ruta().parent
    datos.log.error("Optimizador: no se puede escribir en %s (%s)", carpeta, exc)
    return SinPermisoEscritura(
        f"No se puede guardar en {carpeta}: el usuario de la aplicación no tiene permiso de escritura en esa "
        "carpeta. Si en Docker montas un volumen en /app/data, debe pertenecer al usuario del contenedor.")


@contextmanager
def _bloqueado():
    """Cerrojo para escribir (entre hilos y, en Linux, entre procesos)."""
    ruta = _ruta()
    with _lock:
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            cerrojo = open(str(ruta) + ".lock", "w") if fcntl is not None else None
        except OSError as exc:
            raise _sin_permiso(exc) from exc
        if cerrojo is None:
            yield
            return
        with cerrojo:
            fcntl.flock(cerrojo, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(cerrojo, fcntl.LOCK_UN)


def _inicial() -> dict:
    """Contenido mientras no se ha guardado nada. Con datos locales incluye una cartera de ejemplo;
    con la base de datos empieza vacío."""
    if datos.fuente()["tipo"] == "bbdd":
        return {"seq": 0, "carteras": []}
    return {"seq": 1, "carteras": [{
        "id": "CSV-0001", "nombre": "Prospecto cliente Lombard", "fichero": "prospecto_cliente_lombard.csv",
        "subida": dt.datetime(2026, 11, 27, 9, 30).isoformat(), "usuario": "Ejemplo", "posiciones": _ejemplo(),
    }]}


@functools.lru_cache(maxsize=1)
def _ejemplo() -> list:
    return semilla.construir()[1]


def _leer() -> dict:
    """Lee sin escribir nada: si el fichero no existe todavía, devuelve el contenido inicial."""
    ruta = _ruta()
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return _inicial()
    except OSError as exc:   # sin permiso de lectura, ruta inválida...
        datos.log.error("Optimizador: no se puede leer %s (%s)", ruta, exc)
        return _inicial()


def _escribir(data: dict) -> None:
    ruta = _ruta()
    tmp = ruta.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, ruta)
    except OSError as exc:
        raise _sin_permiso(exc) from exc


def listar() -> list:
    with _lock:   # la escritura es atómica (os.replace): leer no necesita el cerrojo de fichero
        return _leer()["carteras"]


def obtener(cartera_id: str):
    return next((c for c in listar() if c["id"] == cartera_id), None)


def guardar(carteras: list, fichero: str, usuario: str) -> list:
    """Guarda las carteras leídas de un CSV y devuelve sus identificadores.
    Lanza SinPermisoEscritura si la carpeta de datos no admite escritura."""
    ahora = dt.datetime.now().replace(microsecond=0).isoformat()
    ids = []
    with _bloqueado():
        data = _leer()
        for cartera in carteras:
            data["seq"] = data.get("seq", 0) + 1
            cid = f"CSV-{data['seq']:04d}"
            data["carteras"].insert(0, {"id": cid, "nombre": cartera["nombre"], "fichero": fichero, "subida": ahora,
                                        "usuario": usuario, "posiciones": cartera["posiciones"]})
            ids.append(cid)
        _escribir(data)
    return ids


def eliminar(cartera_id: str) -> bool:
    """Lanza SinPermisoEscritura si la carpeta de datos no admite escritura."""
    with _bloqueado():
        data = _leer()
        antes = len(data["carteras"])
        data["carteras"] = [c for c in data["carteras"] if c["id"] != cartera_id]
        if len(data["carteras"]) == antes:
            return False
        _escribir(data)
        return True


def como_cartera(registro: dict) -> dict:
    """Registro guardado -> entrada de motor.analizar_cartera."""
    return {"origen": "csv", "id": registro["id"], "codigo": registro["nombre"], "nombre": registro["nombre"],
            "titular": None, "tipo": "Cartera subida en CSV", "fichero": registro.get("fichero"),
            "subida": registro.get("subida"), "usuario": registro.get("usuario"),
            "pignoracion": "Valor de garantía informado en el fichero", "posiciones": registro["posiciones"]}


# --------------------------------------------------------------------------
# Plantilla y exportación
# --------------------------------------------------------------------------

def _csv(filas) -> str:
    salida = io.StringIO()
    writer = csv.writer(salida, delimiter=";", lineterminator="\n")
    writer.writerows(filas)
    return salida.getvalue()


def _dec(valor, decimales) -> str:
    return "" if valor is None else f"{valor:.{decimales}f}".replace(".", ",")


def plantilla() -> str:
    """Plantilla CSV (separador «;», decimales con coma) con un ejemplo de varias posiciones."""
    filas = [CABECERA_PLANTILLA]
    for isin, nombre, valor, eleg, titulos in [
        ("ES0113860A34", "Banco Sabadell", 145000, 0.5540, 50000),
        ("ES0171996087", "Grifols", 98000, 0.3380, 10000),
        ("US67066G1040", "NVIDIA", 176000, 0.4580, 1100),
        ("ES0144580Y14", "Iberdrola", 142000, 0.7500, 10000),
    ]:
        filas.append([isin, nombre, _dec(valor, 2), _dec(eleg, 4), _dec(titulos, 0)])
    return _csv(filas)


def exportar(analisis: dict) -> str:
    """Cartera optimizada en el formato de la plantilla (se puede volver a subir)."""
    sustituciones = {s["origen"]["isin"]: s for s in analisis["sustituciones"]}
    filas = [CABECERA_PLANTILLA + ["Propuesta", "ISIN sustituido", "Similitud (%)"]]
    for p in analisis["posiciones"]:
        s = sustituciones.get(p["isin"])
        if s:
            d = s["destino"]
            filas.append([d["isin"], d["nombre"], _dec(p["valor"], 2), _dec(d["e_hc"], 4), _dec(d["titulos"], 0),
                          "Sustituir", p["isin"], _dec(d["similitud"], 0)])
        else:
            filas.append([p["isin"], p["nombre"], _dec(p["valor"], 2), _dec(p["e_hc"], 4), _dec(p["titulos"], 0),
                          "Mantener", "", ""])
    return _csv(filas)


def analizar(registro: dict, universo: motor.Universo) -> dict:
    return motor.analizar_cartera(como_cartera(registro), universo)
