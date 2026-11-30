"""Motor del optimizador de elegibilidad.

Elegibilidad recortada de una cartera
    E = Σ (valor garantíaᵢ · elegibilidad_hcᵢ) / Σ valor garantíaᵢ
donde elegibilidad_hc = elegibilidad − haircut por volatilidad − haircut por divisa (universo de activos).

Sustitución: se vende la posición de origen y se compra el mismo importe del activo destino, de modo
que el valor de la garantía no cambia y solo varía su elegibilidad recortada.

Un activo es candidato a sustituir a otro si:
  1. es de la misma familia de instrumento (renta variable, renta fija o fondos),
  2. su elegibilidad recortada supera a la del origen en al menos MEJORA_MINIMA,
  3. su similitud con el origen alcanza UMBRAL_SIMILITUD (0-100, suma ponderada de CRITERIOS),
  4. no está ya en la cartera.
Para cada posición se proponen hasta MAX_ALTERNATIVAS candidatos ordenados por
puntuación = mejora (pp) × similitud², que prima la similitud para no alterar el perfil de riesgo.
En cada cartera se aplican como máximo MAX_SUSTITUCIONES, las de mayor aumento de valor recortado.

El motor es determinista; los textos "del optimizador" se redactan a partir de esos mismos cálculos,
de modo que pueden sustituirse por la respuesta de un modelo de lenguaje sin cambiar la interfaz.
"""
from __future__ import annotations

import datetime as dt
import math
import unicodedata

import numpy as np
import pandas as pd

MAX_SUSTITUCIONES = 3
MAX_ALTERNATIVAS = 4
UMBRAL_SIMILITUD = 60.0
MEJORA_MINIMA = 0.01      # 1 punto porcentual de elegibilidad recortada
UMBRAL_BAJA = 0.50        # elegibilidad recortada a partir de la cual una posición se considera "baja"

FAMILIA_DE_TIPO = {
    "renta variable": "RV", "renta variable - otro": "RV",
    "renta fija": "RF", "renta fija - otro": "RF", "titulizacion": "RF",
    "fondo": "FONDO",
    "cash - otro": "CASH",
}
FAMILIA_LABEL = {"RV": "Renta variable", "RF": "Renta fija", "FONDO": "Fondos", "CASH": "Efectivo", "OTRO": "Otros"}

# (clave, etiqueta, peso, tipo de comparación)
CRITERIOS = {
    "RV": [
        ("segmento", "Sector", 30, "cat"),
        ("geo", "País / región", 20, "geo"),
        ("moneda", "Divisa", 15, "cat"),
        ("vol", "Volatilidad", 15, "vol"),
        ("indice", "Índice de referencia", 10, "cat"),
        ("clase", "Clase de activo", 10, "cat"),
    ],
    "RF": [
        ("segmento", "Tipo de emisor", 25, "cat"),
        ("rating", "Rating", 20, "rating"),
        ("plazo", "Plazo a vencimiento", 20, "plazo"),
        ("moneda", "Divisa", 15, "cat"),
        ("prioridad", "Prelación de pago", 10, "cat"),
        ("geo", "País / región", 10, "geo"),
    ],
    "FONDO": [
        ("segmento", "Categoría", 35, "cat"),
        ("vol", "Volatilidad", 20, "vol"),
        ("indice", "Índice de referencia", 15, "cat"),
        ("moneda", "Divisa", 15, "cat"),
        ("clase", "Vehículo", 15, "cat"),
    ],
}

# Requisitos excluyentes: similitud mínima del criterio (0-1) para que un activo sea candidato.
# Renta variable: mismo sector. Renta fija: mismo tipo de emisor (soberano, corporativo, financiero,
# titulización; sénior y subordinado cuentan como el mismo). Fondos: misma categoría.
REQUISITOS = {"RV": {"segmento": 1.0}, "RF": {"segmento": 0.5}, "FONDO": {"segmento": 1.0}}
REQUISITOS_TEXTO = {"RV": "mismo sector", "RF": "mismo tipo de emisor", "FONDO": "misma categoría"}

# Columnas del universo de las que sale cada criterio (para mostrar el valor)
_COLUMNA_CRITERIO = {"segmento": "segmento", "moneda": "desc_moneda", "indice": "indice_principal",
                     "clase": "desc_clase_activo", "prioridad": "prioridad_pagos"}

# --------------------------------------------------------------------------
# Normalización
# --------------------------------------------------------------------------

def _norm(valor) -> str:
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return ""
    texto = unicodedata.normalize("NFD", str(valor).strip().lower())
    return " ".join("".join(c for c in texto if unicodedata.category(c) != "Mn").split())


def _float(valor):
    try:
        valor = float(valor)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(valor) else valor


_EUROZONA = {"espana", "spain", "alemania", "germany", "francia", "france", "italia", "italy", "paises bajos",
             "holanda", "netherlands", "belgica", "belgium", "portugal", "irlanda", "ireland", "austria",
             "finlandia", "finland", "luxemburgo", "luxembourg", "grecia", "greece", "eslovenia", "eslovaquia",
             "estonia", "letonia", "lituania", "croacia", "chipre", "malta", "zona euro", "eurozona"}
_EUROPA = {"reino unido", "united kingdom", "uk", "suiza", "switzerland", "suecia", "sweden", "noruega", "norway",
           "dinamarca", "denmark", "polonia", "poland", "europa", "europe"}
_NORTEAMERICA = {"estados unidos", "eeuu", "ee. uu.", "usa", "united states", "canada"}


def region(pais_n: str) -> str:
    if not pais_n:
        return ""
    if pais_n in _EUROZONA:
        return "Eurozona"
    if pais_n in _EUROPA:
        return "Europa"
    if pais_n in _NORTEAMERICA:
        return "Norteamérica"
    if pais_n in ("global", "mundial", "world"):
        return "Global"
    return "Otros"


def familia(tipo) -> str:
    t = _norm(tipo)
    if t in FAMILIA_DE_TIPO:
        return FAMILIA_DE_TIPO[t]
    if "variable" in t or "accion" in t:
        return "RV"
    if "fija" in t or "bono" in t or "titul" in t or "deuda" in t:
        return "RF"
    if "fondo" in t or "etf" in t or "sicav" in t:
        return "FONDO"
    if "cash" in t or "efectivo" in t or "liquidez" in t:
        return "CASH"
    return "OTRO"


_ESCALA = {r: i + 1 for i, r in enumerate(
    ["aaa", "aa+", "aa", "aa-", "a+", "a", "a-", "bbb+", "bbb", "bbb-", "bb+", "bb", "bb-", "b+", "b", "b-",
     "ccc+", "ccc", "ccc-", "cc", "c", "d"])}
_ESCALA.update({r: i + 1 for i, r in enumerate(
    ["aaa", "aa1", "aa2", "aa3", "a1", "a2", "a3", "baa1", "baa2", "baa3", "ba1", "ba2", "ba3", "b1", "b2", "b3",
     "caa1", "caa2", "caa3", "ca"]) if r not in _ESCALA})


def escalon_rating(*ratings):
    """Escalón 1 (AAA) ... 22 (D) del primer rating reconocible (S&P, Moody's o Fitch)."""
    for r in ratings:
        r = _norm(r).replace(" ", "").replace("(p)", "")
        if r in _ESCALA:
            return float(_ESCALA[r])
    return float("nan")


def _grupo(clave, fam, valor_n) -> str:
    """Grupo de valores "parecidos" (similitud 0,5 en lugar de 0) en renta fija."""
    if not valor_n or fam != "RF":
        return ""
    if clave == "segmento":
        return valor_n.split(" ")[0]          # "financiero senior" ~ "financiero subordinado"
    if clave == "prioridad":
        if "subordin" in valor_n or "mezzanine" in valor_n:
            return "subordinada"
        if "senior" in valor_n:
            return "senior"
    return ""


# --------------------------------------------------------------------------
# Universo
# --------------------------------------------------------------------------
# Rendimiento: el universo real puede tener cientos de miles de ISIN y Colaterales miles de carteras.
# - Los textos se normalizan una vez por valor distinto y se codifican como enteros (_cod), de modo
#   que comparar un activo con miles de candidatos es una comparación de arrays de enteros.
# - Cada familia guarda sus columnas como arrays numpy (bloques) en el mismo orden que el universo.
# - Los candidatos de cada requisito excluyente (mismo sector / tipo de emisor / categoría) se indexan.
# - El ranking de alternativas de cada ISIN se calcula una vez y se reutiliza en todas las carteras.

_NUMERICAS = ("e_hc", "precio_f", "vol", "notch", "anios")
_CATEGORICAS = tuple(f"{c}_n" for c in _COLUMNA_CRITERIO) + ("segmento_g", "prioridad_g", "pais_n", "region")
_RESERVA_RANKING = 20     # candidatos de reserva por ISIN, para descartar los que ya están en la cartera


def _mapa(serie, funcion) -> np.ndarray:
    """funcion(valor) de cada elemento, calculada una sola vez por valor distinto."""
    codigos, unicos = pd.factorize(pd.Series(serie, dtype=object).reset_index(drop=True))
    tabla = np.array([funcion(u) for u in unicos] + [funcion(None)], dtype=object)
    return tabla[codigos]      # el código -1 (nulo) apunta al último elemento: funcion(None)


def _mapa_tuplas(funcion, *columnas) -> list:
    cache, resultado = {}, []
    for t in zip(*columnas):
        t = tuple(None if isinstance(v, float) and v != v else v for v in t)
        r = cache.get(t, cache)
        if r is cache:
            r = cache[t] = funcion(*t)
        resultado.append(r)
    return resultado


def _escalar(valor):
    return valor.item() if isinstance(valor, np.generic) else valor


# Columnas del universo que usa el optimizador (el resto de la tabla no se lee de la base de datos)
COLUMNAS_UNIVERSO = ("isin", "nombre_activo", "desc_tipo_instrumento", "desc_pais", "precio", "volatilidad",
                     "desc_moneda", "desc_clase_activo", "segmento", "indice_principal", "prioridad_pagos", "rating",
                     "sp_rating", "moodys_rating", "fitchs_rating", "vencimiento", "elegibilidad", "haircut_vol",
                     "haircut_div", "elegibilidad_hc", "lookthrough", "elegible_por")


class Universo:
    """Universo de activos (tabla yyyymmdd_universo_isin_enriquecido) preparado para comparar."""

    def __init__(self, df: pd.DataFrame, hoy: dt.date | None = None):
        hoy = hoy or dt.date.today()
        df = df.copy()
        for col in COLUMNAS_UNIVERSO:
            if col not in df.columns:
                df[col] = None
        df = df[df["isin"].notna()].copy()
        df["isin"] = df["isin"].astype(str).str.strip().str.upper()
        df = df.drop_duplicates("isin", keep="last").reset_index(drop=True)
        df["fam"] = _mapa(df["desc_tipo_instrumento"], familia)
        df["precio_f"] = pd.to_numeric(df["precio"], errors="coerce")
        df["vol"] = pd.to_numeric(df["volatilidad"], errors="coerce")
        df["e_hc"] = pd.to_numeric(df["elegibilidad_hc"], errors="coerce").fillna(0.0).clip(lower=0.0)
        df.loc[df["e_hc"] > 1.5, "e_hc"] = df.loc[df["e_hc"] > 1.5, "e_hc"] / 100   # por si viene en %
        for clave, col in _COLUMNA_CRITERIO.items():
            df[f"{clave}_n"] = _mapa(df[col], _norm)
        df["pais_n"] = _mapa(df["desc_pais"], _norm)
        df["region"] = _mapa(df["pais_n"], region)
        df["segmento_g"] = _mapa_tuplas(lambda f, s: _grupo("segmento", f, s), df["fam"], df["segmento_n"])
        df["prioridad_g"] = _mapa_tuplas(lambda f, s: _grupo("prioridad", f, s), df["fam"], df["prioridad_n"])
        df["notch"] = np.asarray(_mapa_tuplas(escalon_rating, df["rating"], df["sp_rating"], df["moodys_rating"],
                                              df["fitchs_rating"]), dtype=float)
        venc = pd.to_datetime(df["vencimiento"], errors="coerce")
        df["anios"] = (venc - pd.Timestamp(hoy)).dt.days / 365.25
        for col in _CATEGORICAS:
            df[f"{col}_cod"] = pd.factorize(df[col])[0].astype(np.int32)
        self.df = df

        self._arrays = {c: df[c].to_numpy() for c in df.columns}
        self._posicion = dict(zip(self._arrays["isin"], range(len(df))))
        self._filas, self._publicos, self._indices, self._rankings = {}, {}, {}, {}
        self.bloques, self._ubicacion = {}, {}
        for fam, idx in df.groupby("fam", sort=False).indices.items():
            idx = np.sort(idx)
            bloque = {"isin": self._arrays["isin"][idx]}
            for col in _NUMERICAS:
                bloque[col] = df[col].to_numpy(dtype=float)[idx]
            for col in _CATEGORICAS:
                bloque[f"{col}_cod"] = self._arrays[f"{col}_cod"][idx]
            self.bloques[fam] = bloque
            self._ubicacion.update((isin, (fam, j)) for j, isin in enumerate(bloque["isin"]))

    def __len__(self):
        return len(self.df)

    def compactar(self):
        """Libera las cachés del análisis masivo (rankings y filas); se rehacen si hacen falta."""
        self._rankings, self._filas = {}, {}

    def get(self, isin):
        """Fila del universo como diccionario (o None si el ISIN no cruza)."""
        isin = str(isin or "").strip().upper()
        fila = self._filas.get(isin)
        if fila is None:
            i = self._posicion.get(isin)
            if i is None:
                return None
            fila = self._filas[isin] = {c: _escalar(a[i]) for c, a in self._arrays.items()}
        return fila

    def publico(self, activo: dict) -> dict:
        p = self._publicos.get(activo["isin"])
        if p is None:
            p = self._publicos[activo["isin"]] = _activo_publico(activo)
        return p

    def preseleccion(self, o: dict) -> np.ndarray:
        """Índices del bloque de la familia que pueden cumplir los requisitos excluyentes de `o`."""
        fam = o["fam"]
        bloque = self.bloques[fam]
        tipos = {c: t for c, _e, _p, t in CRITERIOS.get(fam, [])}
        idx = None
        for clave, minimo in REQUISITOS.get(fam, {}).items():
            if tipos.get(clave) != "cat" or minimo <= 0 or not o.get(f"{clave}_n"):
                continue
            # similitud >= 0,5 admite el mismo grupo; por encima de 0,5 exige el mismo valor
            col = f"{clave}_g" if minimo <= 0.5 and o.get(f"{clave}_g") else f"{clave}_n"
            clave_indice = (fam, col, o[f"{col}_cod"])
            sel = self._indices.get(clave_indice)
            if sel is None:
                sel = self._indices[clave_indice] = np.flatnonzero(bloque[f"{col}_cod"] == o[f"{col}_cod"])
            idx = sel if idx is None else np.intersect1d(idx, sel)
        return np.arange(len(bloque["isin"])) if idx is None else idx


class _Vista:
    """Columnas de un subconjunto de activos, accesibles por nombre como en un DataFrame."""
    __slots__ = ("_n", "_columnas", "_leer", "_cache")

    def __init__(self, n, columnas, leer):
        self._n, self._columnas, self._leer, self._cache = n, columnas, leer, {}

    @classmethod
    def de_bloque(cls, bloque: dict, idx: np.ndarray):
        return cls(len(idx), bloque, lambda col: bloque[col][idx])

    @classmethod
    def de_filas(cls, filas: list):
        return cls(len(filas), filas[0] if filas else {},
                   lambda col: np.array([f.get(col) for f in filas], dtype=object))

    def __len__(self):
        return self._n

    def __contains__(self, col):
        return col in self._columnas

    def __getitem__(self, col):
        if col not in self._cache:
            self._cache[col] = self._leer(col)
        return self._cache[col]


# --------------------------------------------------------------------------
# Similitud
# --------------------------------------------------------------------------

def _componente(o: dict, C, clave: str, tipo: str):
    """Similitud de cada candidato con el origen en un criterio (0-1), o None si el origen no tiene el dato.

    `C` es una _Vista (o un DataFrame) con las columnas del universo, incluidos los códigos *_cod."""
    n = len(C)
    if tipo == "cat":
        ov = o.get(f"{clave}_n")
        if not ov:
            return None
        s = (np.asarray(C[f"{clave}_n_cod"]) == o[f"{clave}_n_cod"]).astype(float)
        og = o.get(f"{clave}_g")
        if og and f"{clave}_g_cod" in C:
            s = np.where((s == 0) & (np.asarray(C[f"{clave}_g_cod"]) == o[f"{clave}_g_cod"]), 0.5, s)
        return s
    if tipo == "geo":
        if not o.get("pais_n") and not o.get("region"):
            return None
        s = np.zeros(n)
        if o.get("region") and o["region"] != "Otros":
            s = np.where(np.asarray(C["region_cod"]) == o["region_cod"], 0.6, s)
        if o.get("pais_n"):
            s = np.where(np.asarray(C["pais_n_cod"]) == o["pais_n_cod"], 1.0, s)
        return s
    if tipo in ("vol", "rating", "plazo"):
        col = {"vol": "vol", "rating": "notch", "plazo": "anios"}[tipo]
        ov = _float(o.get(col))
        if ov is None:
            return None
        cv = np.asarray(C[col], dtype=float)
        if tipo == "vol":
            escala = max(ov, 0.05)
        elif tipo == "rating":
            escala = 6.0
        else:
            escala = max(3.0, 0.5 * ov)
        s = 1 - np.minimum(1.0, np.abs(cv - ov) / escala)
        return np.nan_to_num(s, nan=0.0)
    return None


def similitud_vector(o: dict, C) -> np.ndarray:
    criterios = CRITERIOS.get(o["fam"])
    if not criterios or len(C) == 0:
        return np.zeros(len(C))
    total, pesos = np.zeros(len(C)), 0.0
    for clave, _etiqueta, peso, tipo in criterios:
        s = _componente(o, C, clave, tipo)
        if s is None:
            continue
        total += peso * s
        pesos += peso
    return total / pesos * 100 if pesos else np.zeros(len(C))


def _valor_criterio(a: dict, clave: str) -> str:
    if clave in _COLUMNA_CRITERIO:
        v = a.get(_COLUMNA_CRITERIO[clave])
        return "—" if v in (None, "") or v != v else str(v)
    if clave == "geo":
        pais = a.get("desc_pais")
        return "—" if not pais or pais != pais else str(pais)
    if clave == "vol":
        v = _float(a.get("vol"))
        return "—" if v is None else pct(v, 0)
    if clave == "rating":
        r = next((a.get(c) for c in ("rating", "sp_rating", "moodys_rating", "fitchs_rating")
                  if a.get(c) and a.get(c) == a.get(c)), None)
        return r or "—"
    if clave == "plazo":
        anios = _float(a.get("anios"))
        if anios is None:
            return "—"
        return f"{num(anios, 1)} años"
    return "—"


def desgloses(o: dict, candidatos: list) -> list:
    """Detalle criterio a criterio de la similitud entre el origen y cada candidato (filas del universo)."""
    C = _Vista.de_filas(candidatos)
    componentes = []
    for clave, etiqueta, peso, tipo in CRITERIOS.get(o["fam"], []):
        s = _componente(o, C, clave, tipo)
        if s is not None:
            componentes.append((clave, etiqueta, peso, s))
    total = sum(peso for _c, _e, peso, _s in componentes) or 1
    resultado = []
    for i, c in enumerate(candidatos):
        filas = []
        for clave, etiqueta, peso, s in componentes:
            s = float(s[i])
            estado = "igual" if s >= 0.9 else ("parecido" if s >= 0.4 else "distinto")
            filas.append({"clave": clave, "etiqueta": etiqueta, "peso": peso, "score": s, "estado": estado,
                          "origen": _valor_criterio(o, clave), "destino": _valor_criterio(c, clave),
                          "peso_rel": peso / total})
        resultado.append(filas)
    return resultado


def desglose(o: dict, c: dict) -> list:
    """Detalle criterio a criterio de la similitud entre origen y candidato."""
    return desgloses(o, [c])[0]


# --------------------------------------------------------------------------
# Formato (español)
# --------------------------------------------------------------------------

def num(valor, decimales=0) -> str:
    if valor is None:
        return "—"
    texto = f"{float(valor):,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(fraccion, decimales=1) -> str:
    return "—" if fraccion is None else f"{num(fraccion * 100, decimales)} %"


def pp(fraccion, decimales=1) -> str:
    return "—" if fraccion is None else f"{'+' if fraccion >= 0 else '−'}{num(abs(fraccion) * 100, decimales)} pp"


def eur(valor, decimales=0) -> str:
    return "—" if valor is None else f"{num(valor, decimales)} €"


def eur_compacto(valor) -> str:
    if valor is None:
        return "—"
    if abs(valor) >= 1_000_000:
        return f"{num(valor / 1_000_000, 2)} M€"
    if abs(valor) >= 1_000:
        return f"{num(valor / 1_000, 1)} k€"
    return f"{num(valor)} €"


def _lista(items) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} y {items[-1]}"


# --------------------------------------------------------------------------
# Análisis de una cartera
# --------------------------------------------------------------------------

def _elegibilidad_entrada(valor):
    v = _float(valor)
    if v is None:
        return None
    if v > 1.5:          # viene en porcentaje
        v /= 100
    return max(0.0, min(1.0, v))


def _activo_publico(a: dict) -> dict:
    """Datos de un activo del universo que necesita la interfaz."""
    def limpio(v):
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return None
        if isinstance(v, (pd.Timestamp, dt.date)):
            return v.isoformat()[:10]
        return v

    campos = ("isin", "nombre_activo", "desc_tipo_instrumento", "desc_pais", "desc_moneda", "desc_clase_activo",
              "segmento", "indice_principal", "prioridad_pagos", "rating", "vencimiento", "lookthrough",
              "elegible_por", "fam", "vol", "anios", "elegibilidad", "haircut_vol", "haircut_div", "e_hc", "precio_f")
    return {k: limpio(a.get(k)) for k in campos}


def _candidatos(o: dict, e_hc: float, bloque: dict, idx: np.ndarray):
    """De entre los índices `idx` del bloque, los que pueden sustituir a `o` (posición con elegibilidad
    recortada `e_hc`) y su similitud: mejora mínima, precio, requisitos excluyentes y umbral de similitud."""
    idx = idx[(bloque["e_hc"][idx] >= e_hc + MEJORA_MINIMA - 1e-9) & (bloque["precio_f"][idx] > 0)]
    if not len(idx):
        return idx, np.zeros(0)
    tipos = {c: t for c, _e, _p, t in CRITERIOS[o["fam"]]}
    for clave, minimo in REQUISITOS.get(o["fam"], {}).items():
        s = _componente(o, _Vista.de_bloque(bloque, idx), clave, tipos[clave])
        if s is not None:
            idx = idx[s >= minimo]
    sim = similitud_vector(o, _Vista.de_bloque(bloque, idx))
    ok = sim >= UMBRAL_SIMILITUD
    return idx[ok], sim[ok]


def _ranking(o: dict, e_hc: float, universo: Universo, completo: bool = False) -> dict:
    """Candidatos para sustituir al activo `o`, ordenados por puntuación (y similitud en caso de empate).

    No depende de la cartera, así que se calcula una vez por ISIN y se guarda solo la cabeza del ranking;
    `completo=True` lo recalcula entero (cuando la cartera ya contiene casi todos los de la cabeza)."""
    clave = (o["isin"], round(float(e_hc), 9))
    r = None if completo else universo._rankings.get(clave)
    if r is None:
        bloque = universo.bloques[o["fam"]]
        idx, sim = _candidatos(o, e_hc, bloque, universo.preseleccion(o))
        mejora = bloque["e_hc"][idx] - e_hc
        puntuacion = mejora * 100 * (sim / 100) ** 2
        k = MAX_ALTERNATIVAS + _RESERVA_RANKING
        if not completo and len(idx) > k:
            # Solo hace falta la cabeza: se ordenan los que igualan o superan la k-ésima puntuación
            # (incluidos los empates), que dan exactamente los mismos k primeros que ordenar todo.
            corte = np.partition(puntuacion, len(puntuacion) - k)[len(puntuacion) - k]
            sel = np.flatnonzero(puntuacion >= corte)
            orden = sel[np.lexsort((-sim[sel], -puntuacion[sel]))][:k]
        else:
            orden = np.lexsort((-sim, -puntuacion))      # estable: empates en el orden del universo
            if not completo:
                orden = orden[:k]
        r = {"idx": idx[orden], "sim": sim[orden], "mejora": mejora[orden], "puntuacion": puntuacion[orden],
             "n": int(len(idx))}
        if not completo:
            universo._rankings[clave] = r
    return r


def _alternativas(pos: dict, o: dict, universo: Universo, excluir: set):
    """Hasta MAX_ALTERNATIVAS candidatos que no están en la cartera y una función que cuenta cuántos
    activos similares hay en total (solo se necesita para las sustituciones elegidas)."""
    if o["fam"] not in CRITERIOS or o["fam"] not in universo.bloques:
        return [], lambda: 0
    bloque = universo.bloques[o["fam"]]
    isins = bloque["isin"]

    def cabeza(r):
        return [k for k, j in enumerate(r["idx"]) if isins[j] not in excluir][:MAX_ALTERNATIVAS]

    r = _ranking(o, pos["e_hc"], universo)
    elegidos = cabeza(r)
    if len(elegidos) < MAX_ALTERNATIVAS and r["n"] > len(r["idx"]):
        r = _ranking(o, pos["e_hc"], universo, completo=True)
        elegidos = cabeza(r)

    def n_similares():
        en_cartera = np.array(sorted(j for f, j in (universo._ubicacion.get(i, (None, None)) for i in excluir)
                                     if f == o["fam"]), dtype=int)
        return r["n"] - len(_candidatos(o, pos["e_hc"], bloque, en_cartera)[0])

    alternativas = []
    for k in elegidos:
        fila = universo.get(isins[r["idx"][k]])
        precio = float(fila["precio_f"])
        mejora = float(r["mejora"][k])
        alternativas.append({
            "isin": fila["isin"], "nombre": fila["nombre_activo"] or fila["isin"],
            "similitud": round(float(r["sim"][k]), 1), "e_hc": float(fila["e_hc"]), "mejora": mejora,
            "puntuacion": round(float(r["puntuacion"][k]), 2), "impacto": pos["valor"] * mejora,
            "precio": precio, "titulos": pos["valor"] / precio if precio else None,
            "_fila": fila,
        })
    return alternativas, n_similares


def analizar_cartera(cartera: dict, universo: Universo) -> dict:
    """Métricas, sustituciones propuestas y comentarios de una cartera.

    `cartera`: {"origen", "id", "codigo", "titular", "posiciones": [{"isin", "nombre", "valor_garantia",
    "elegibilidad_hc", "titulos_pignorados", "precio"}...], ...}. Si una posición no trae elegibilidad_hc
    o valor, se toman del universo.
    """
    posiciones, avisos = [], []
    for p in cartera.get("posiciones", []):
        isin = str(p.get("isin") or "").strip().upper()
        activo = universo.get(isin)
        e_entrada = _elegibilidad_entrada(p.get("elegibilidad_hc"))
        titulos = _float(p.get("titulos_pignorados"))
        valor = _float(p.get("valor_garantia"))
        precio = _float(p.get("precio")) or (activo and _float(activo.get("precio_f")))
        if valor is None and titulos is not None and precio:
            valor = titulos * precio
        e_hc = e_entrada if e_entrada is not None else (float(activo["e_hc"]) if activo else None)
        posiciones.append({
            "isin": isin,
            "nombre": p.get("nombre") or (activo or {}).get("nombre_activo") or isin,
            "tipo": (activo or {}).get("desc_tipo_instrumento") or "Sin cruce",
            "fam": (activo or {}).get("fam") or "OTRO",
            "valor": valor, "e_hc": e_hc, "titulos": titulos,
            "cruza": activo is not None,
            "e_universo": float(activo["e_hc"]) if activo else None,
            "activo": universo.publico(activo) if activo else None,
            "_activo": activo,
        })

    sin_cruce = [p for p in posiciones if not p["cruza"]]
    sin_valor = [p for p in posiciones if p["valor"] is None]
    validas = [p for p in posiciones if p["valor"] is not None and p["valor"] > 0]
    for p in validas:
        if p["e_hc"] is None:
            p["e_hc"] = 0.0
    valor_total = sum(p["valor"] for p in validas)
    recortado = sum(p["valor"] * p["e_hc"] for p in validas)
    for p in posiciones:
        p["peso"] = p["valor"] / valor_total if valor_total and p["valor"] else 0.0
        p["recortado"] = p["valor"] * p["e_hc"] if p["valor"] and p["e_hc"] is not None else None

    if sin_cruce:
        avisos.append(f"{len(sin_cruce)} ISIN no cruza{'n' if len(sin_cruce) > 1 else ''} con el universo de activos "
                      f"({_lista([p['isin'] for p in sin_cruce[:4]])}{'…' if len(sin_cruce) > 4 else ''}): "
                      "no se conocen sus características y no se buscan sustitutos.")
    if sin_valor:
        avisos.append(f"{len(sin_valor)} {'posiciones' if len(sin_valor) > 1 else 'posición'} sin valor de garantía "
                      "(sin precio en el universo): no computa en la elegibilidad de la cartera.")

    # Alternativas por posición
    en_cartera = {p["isin"] for p in posiciones}
    opciones = []
    for p in validas:
        o = p["_activo"]
        if not o or p["e_hc"] >= 0.999:
            continue
        alternativas, n_similares = _alternativas(p, o, universo, en_cartera)
        if alternativas:
            opciones.append((p, alternativas, n_similares))
        elif o["fam"] in CRITERIOS and p["e_hc"] < UMBRAL_BAJA:
            p["sin_alternativa"] = True

    # Selección: mayor aumento de valor recortado, sin repetir destino
    opciones.sort(key=lambda x: x[1][0]["impacto"], reverse=True)
    sustituciones, usados = [], set()
    for p, alternativas, n_similares in opciones:
        if len(sustituciones) >= MAX_SUSTITUCIONES:
            break
        elegida = next((a for a in alternativas if a["isin"] not in usados), None)
        if elegida is None:
            continue
        usados.add(elegida["isin"])
        for a in alternativas:
            a["recomendada"] = a is elegida
        sustituciones.append(_sustitucion(len(sustituciones) + 1, p, elegida, alternativas, n_similares()))
        p["sustitucion"] = len(sustituciones)
    otras = max(0, len(opciones) - len(sustituciones))

    ganancia = sum(s["impacto"] for s in sustituciones)
    recortado_opt = recortado + ganancia
    e_act = recortado / valor_total if valor_total else None
    e_opt = recortado_opt / valor_total if valor_total else None
    for p in posiciones:
        s = next((s for s in sustituciones if s["n"] == p.get("sustitucion")), None)
        p["e_hc_opt"] = s["destino"]["e_hc"] if s else p["e_hc"]
        p["destino"] = {"isin": s["destino"]["isin"], "nombre": s["destino"]["nombre"]} if s else None

    metricas = {
        "valor": valor_total, "recortado": recortado, "elegibilidad": e_act,
        "recortado_opt": recortado_opt, "elegibilidad_opt": e_opt,
        "mejora": (e_opt - e_act) if valor_total else 0.0, "mejora_eur": ganancia,
        "n_posiciones": len(posiciones), "n_sin_cruce": len(sin_cruce),
        "n_sustituciones": len(sustituciones), "otras_oportunidades": otras,
        "similitud_media": (sum(s["destino"]["similitud"] for s in sustituciones) / len(sustituciones)
                            if sustituciones else None),
        "valor_bajo": sum(p["valor"] for p in validas if p["e_hc"] < UMBRAL_BAJA),
    }
    resultado = {k: v for k, v in cartera.items() if k != "posiciones"}
    resultado.update({
        "posiciones": [{k: v for k, v in p.items() if not k.startswith("_")} for p in posiciones],
        "sustituciones": sustituciones,
        "metricas": metricas,
        "avisos": avisos,
    })
    resultado["comentario"] = _comentario_cartera(resultado, validas)
    return resultado


def _sustitucion(n, p, elegida, alternativas, n_similares):
    o = p["_activo"]
    for a, d in zip(alternativas, desgloses(o, [a["_fila"] for a in alternativas])):
        a["desglose"] = d
        a["activo"] = _activo_publico(a.pop("_fila"))
    origen = {"isin": p["isin"], "nombre": p["nombre"], "valor": p["valor"], "e_hc": p["e_hc"], "peso": p["peso"],
              "titulos": p["titulos"], "activo": p["activo"]}
    destino = {k: v for k, v in elegida.items()}
    sus = {"n": n, "origen": origen, "destino": destino, "alternativas": alternativas,
           "n_similares": n_similares, "impacto": elegida["impacto"], "mejora": elegida["mejora"]}
    sus["comentario"] = _comentario_sustitucion(sus)
    return sus


# --------------------------------------------------------------------------
# Comentarios del optimizador
# --------------------------------------------------------------------------

def _motivo_elegibilidad(o: dict, d: dict) -> str:
    """Por qué el destino tiene más elegibilidad recortada: elegibilidad base y haircuts."""
    motivos = []
    eo, ed = _float(o.get("elegibilidad")), _float(d.get("elegibilidad"))
    vo, vd = _float(o.get("haircut_vol")) or 0.0, _float(d.get("haircut_vol")) or 0.0
    do_, dd = _float(o.get("haircut_div")) or 0.0, _float(d.get("haircut_div")) or 0.0
    if eo is not None and ed is not None and ed - eo >= 0.005:
        extra = ""
        if _norm(o.get("lookthrough")) == "no" and _norm(d.get("lookthrough")) in ("si", "s"):
            extra = ", al disponer de lookthrough"
        motivos.append(f"parte de una elegibilidad base mayor ({pct(ed, 0)} frente a {pct(eo, 0)}{extra})")
    if vo - vd >= 0.005:
        motivos.append(f"soporta un haircut por volatilidad menor ({num(vd * 100, 1)} pp frente a {num(vo * 100, 1)} pp)")
    if do_ - dd >= 0.005:
        motivos.append("no tiene haircut por divisa" if dd < 0.0005 else
                       f"su haircut por divisa es menor ({num(dd * 100, 1)} pp frente a {num(do_ * 100, 1)} pp)")
    if not motivos:
        return "su elegibilidad recortada en el universo de activos es superior"
    return _lista(motivos)


def _comentario_sustitucion(s: dict) -> str:
    o, d = s["origen"], s["destino"]
    iguales = [f"{f['etiqueta'].lower()} ({f['destino']})" for f in d["desglose"] if f["estado"] == "igual"]
    distintos = [f"{f['etiqueta'].lower()} ({f['destino']} frente a {f['origen']})"
                 for f in d["desglose"] if f["estado"] != "igual"]
    partes = [
        f"Se propone sustituir «{o['nombre']}» por «{d['nombre']}», la mejor opción entre "
        f"{s['n_similares']} activo{'s' if s['n_similares'] != 1 else ''} comparable{'s' if s['n_similares'] != 1 else ''} "
        f"con más elegibilidad (similitud del {num(d['similitud'], 0)} %)."
    ]
    if iguales:
        partes.append(f"Comparten {_lista(iguales)}.")
    if distintos:
        partes.append(f"Como diferencia, {_lista(distintos)}.")
    partes.append(
        f"La elegibilidad recortada pasa del {pct(o['e_hc'])} al {pct(d['e_hc'])} ({pp(d['mejora'])}) porque "
        f"{_motivo_elegibilidad(o['activo'] or {}, d['activo'])}. Al mantener los {eur(o['valor'])} de garantía, "
        f"la cartera gana {eur(s['impacto'])} de valor recortado."
    )
    return " ".join(partes)


def _comentario_cartera(r: dict, validas: list) -> list:
    m = r["metricas"]
    if not m["valor"]:
        return ["La cartera no tiene posiciones valorables: revise que los ISIN crucen con el universo de activos "
                "o que el fichero informe el valor de la garantía."]
    nombre = r.get("codigo") or r.get("nombre") or ""
    parrafos = [
        f"La cartera {nombre} suma {eur(m['valor'])} en garantía y su elegibilidad recortada es del {pct(m['elegibilidad'])}: "
        f"la media de la elegibilidad_hc de sus {len(validas)} posiciones ponderada por el valor de la garantía, "
        f"que deja un valor recortado de {eur(m['recortado'])}."
    ]
    # Qué recorta más la cartera
    con_datos = [p for p in validas if p.get("_activo")]
    if con_datos:
        v = sum(p["valor"] for p in con_datos)
        base = sum(p["valor"] * (1 - (_float(p["_activo"].get("elegibilidad")) or p["e_hc"])) for p in con_datos) / v
        hvol = sum(p["valor"] * (_float(p["_activo"].get("haircut_vol")) or 0) for p in con_datos) / v
        hdiv = sum(p["valor"] * (_float(p["_activo"].get("haircut_div")) or 0) for p in con_datos) / v
        causas = sorted([(base, "la elegibilidad base de los activos"), (hvol, "el haircut por volatilidad"),
                         (hdiv, "el haircut por divisa")], reverse=True)
        causas = [f"{t} ({num(x * 100, 1)} pp)" for x, t in causas if x >= 0.005]
        bajas = sorted([p for p in validas if p["e_hc"] < UMBRAL_BAJA], key=lambda p: -p["valor"])
        texto = ""
        if bajas:
            nombres = [p["nombre"] for p in bajas[:3]] + (["otros"] if len(bajas) > 3 else [])
            texto = (f"El {pct(m['valor_bajo'] / m['valor'], 0)} del valor está en activos con elegibilidad recortada "
                     f"inferior al {pct(UMBRAL_BAJA, 0)} ({_lista(nombres)}). ")
        if causas:
            texto += f"Lo que más recorta la garantía es {_lista(causas)}."
        if texto:
            parrafos.append(texto)

    if r["sustituciones"]:
        k = m["n_sustituciones"]
        texto = (f"Se propone{'n' if k > 1 else ''} {k} {'sustituciones' if k > 1 else 'sustitución'} por "
                 "activos equivalentes (mismo tipo de "
                 f"instrumento y similitud media del {num(m['similitud_media'], 0)} %) que elevan la elegibilidad "
                 f"recortada al {pct(m['elegibilidad_opt'])} ({pp(m['mejora'])}) y aportan {eur(m['mejora_eur'])} "
                 "de valor recortado, sin cambiar el valor de la garantía.")
        if m["otras_oportunidades"]:
            n = m["otras_oportunidades"]
            texto += (f" Otra{'s' if n > 1 else ''} {n} {'posiciones admiten' if n > 1 else 'posición admite'} "
                      f"mejora, pero se priorizan las de mayor impacto por el límite de {MAX_SUSTITUCIONES} "
                      "sustituciones por cartera.")
        parrafos.append(texto)
    else:
        bajas_sin = [p for p in validas if p.get("sin_alternativa")]
        if bajas_sin:
            parrafos.append(
                "No se proponen sustituciones: las posiciones con menor elegibilidad "
                f"({_lista([p['nombre'] for p in bajas_sin[:3]])}) no tienen alternativas con una similitud igual "
                f"o superior al {num(UMBRAL_SIMILITUD, 0)} % y más elegibilidad recortada.")
        else:
            parrafos.append("No se proponen sustituciones: la cartera ya está compuesta por los activos más elegibles "
                            "de su perfil y ningún cambio entre activos similares mejora su elegibilidad recortada.")
    return parrafos


def criterios_texto() -> dict:
    """Reglas del optimizador para mostrarlas en la interfaz."""
    return {
        "umbral": UMBRAL_SIMILITUD, "mejora_minima": MEJORA_MINIMA, "max_sustituciones": MAX_SUSTITUCIONES,
        "max_alternativas": MAX_ALTERNATIVAS,
        "familias": [
            {"familia": FAMILIA_LABEL[f], "requisito": REQUISITOS_TEXTO[f],
             "pesos": [(e, p) for _c, e, p, _t in crit]}
            for f, crit in CRITERIOS.items()
        ],
    }
