"""Datos de demostración del optimizador de elegibilidad.

Genera, de forma determinista, un fichero JSON por tabla de PostgreSQL con exactamente las
columnas de los modelos SQLAlchemy (src/models), para poder cargarlos después en la base de
datos con `python -m src.services.optimizador.cargar_bbdd`:

    yyyymmdd_universo_isin_enriquecido.json   universo de activos (modelo Invariante)
    collateral_type.json / collateral.json    carteras en garantía (módulo de Colaterales)
    account_detail.json                       posiciones de cada cartera (ISIN y títulos)
    guarantee.json / pledged_assets.json      pignoración por % de cuenta o ISIN a ISIN
    client.json / client_collateral.json      titulares de las carteras

Los ISIN de renta variable y de los ETF son reales; precios, volatilidades, ratings,
elegibilidades y haircuts son ilustrativos. Los bonos y los fondos FI son emisiones ficticias
con ISIN sintético (dígito de control válido).

Uso: python -m src.services.optimizador.semilla [--forzar]
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import sys
from pathlib import Path

FECHA_DATOS = dt.date(2026, 11, 27)
_SEMILLA = 20261127

TABLA_UNIVERSO = "yyyymmdd_universo_isin_enriquecido"
TABLAS = [TABLA_UNIVERSO, "collateral_type", "client", "collateral", "client_collateral",
          "account_detail", "guarantee", "pledged_assets"]

COLUMNAS_UNIVERSO = [
    "isin", "nombre_activo", "desc_tipo_instrumento", "desc_pais", "precio", "volatilidad", "desc_moneda",
    "desc_clase_activo", "segmento", "desc_mercado", "mic_mercado", "indice_principal", "ric_indice_princ",
    "elegible_por", "desc_bono", "sp_rating", "sp_rating_cp", "moodys_rating", "fitchs_rating", "issuer_rating",
    "prioridad_pagos", "vencimiento", "rating", "nivel", "ecai", "fecha_posicion_fondo", "lookthrough",
    "elegibilidad", "haircut_vol", "haircut_div", "elegibilidad_hc",
]

# ==========================================================================
# Utilidades
# ==========================================================================

def digito_control_isin(base: str) -> str:
    """Dígito de control ISIN (Luhn sobre la conversión letra -> número)."""
    cifras = "".join(str(int(c, 36)) for c in base.upper())
    total = 0
    for i, c in enumerate(reversed(cifras)):
        n = int(c)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return str((10 - total % 10) % 10)


class _GeneradorIsin:
    _ALFABETO = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"

    def __init__(self, rng: random.Random, reservados):
        self.rng = rng
        self.usados = set(reservados)

    def nuevo(self, prefijo: str) -> str:
        while True:
            cuerpo = prefijo + "0" + "".join(self.rng.choice(self._ALFABETO) for _ in range(8))
            isin = cuerpo + digito_control_isin(cuerpo)
            if isin not in self.usados:
                self.usados.add(isin)
                return isin


def _r(x, n=4):
    return None if x is None else round(float(x), n)


HAIRCUT_DIVISA = {"EUR": 0.0, "USD": 0.10, "GBP": 0.10, "CHF": 0.08}

ESCALA_SP = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-",
             "CCC+", "CCC", "CCC-", "CC", "C", "D"]
ESCALA_MOODYS = ["Aaa", "Aa1", "Aa2", "Aa3", "A1", "A2", "A3", "Baa1", "Baa2", "Baa3", "Ba1", "Ba2", "Ba3", "B1", "B2",
                 "B3", "Caa1", "Caa2", "Caa3", "Ca", "C", "C"]


def _ecai(notch: int) -> str:
    """Nivel de calidad crediticia (CQS) a partir del escalón de rating (1 = AAA)."""
    for limite, cqs in ((4, "1"), (7, "2"), (10, "3"), (13, "4"), (16, "5")):
        if notch <= limite:
            return cqs
    return "6"


def _elegibilidad_hc(elegibilidad, hc_vol, hc_div):
    return _r(max(0.0, elegibilidad - hc_vol - hc_div))


# ==========================================================================
# Renta variable (ISIN reales; datos de mercado ilustrativos, precios en EUR)
# ==========================================================================

# clave -> (país, índice, RIC del índice, mercado, MIC, divisa)
_PLAZAS = {
    "ES": ("España", "IBEX 35", ".IBEX", "Bolsa de Madrid", "XMAD", "EUR"),
    "DE": ("Alemania", "DAX", ".GDAXI", "Xetra", "XETR", "EUR"),
    "FR": ("Francia", "CAC 40", ".FCHI", "Euronext París", "XPAR", "EUR"),
    "NL": ("Países Bajos", "AEX", ".AEX", "Euronext Ámsterdam", "XAMS", "EUR"),
    "IT": ("Italia", "FTSE MIB", ".FTMIB", "Borsa Italiana", "XMIL", "EUR"),
    "BE": ("Bélgica", "BEL 20", ".BFX", "Euronext Bruselas", "XBRU", "EUR"),
    "FI": ("Finlandia", "OMX Helsinki 25", ".OMXH25", "Nasdaq Helsinki", "XHEL", "EUR"),
    "US": ("Estados Unidos", "S&P 500", ".SPX", "NYSE", "XNYS", "USD"),
    "UQ": ("Estados Unidos", "NASDAQ 100", ".NDX", "NASDAQ", "XNAS", "USD"),
    "CH": ("Suiza", "SMI", ".SSMI", "SIX Swiss Exchange", "XSWX", "CHF"),
    "GB": ("Reino Unido", "FTSE 100", ".FTSE", "London Stock Exchange", "XLON", "GBP"),
}

# Nivel de liquidez -> (elegibilidad base, nivel)
_TIER_RV = {"A": (0.75, "Nivel 1"), "B": (0.65, "Nivel 1"), "C": (0.50, "Nivel 2"), "D": (0.35, "Nivel 3"),
            "E": (0.0, "Sin nivel")}

# (ISIN, nombre, plaza, sector, nivel de liquidez, precio €, volatilidad anual, país si difiere de la plaza)
_ACCIONES = [
    ("ES0113900J37", "Banco Santander", "ES", "Bancos", "A", 6.40, 0.28),
    ("ES0113211835", "BBVA", "ES", "Bancos", "A", 12.10, 0.27),
    ("ES0140609019", "CaixaBank", "ES", "Bancos", "B", 6.90, 0.26),
    ("ES0113860A34", "Banco Sabadell", "ES", "Bancos", "B", 2.90, 0.34),
    ("ES0113679I37", "Bankinter", "ES", "Bancos", "B", 9.60, 0.27),
    ("ES0180907000", "Unicaja Banco", "ES", "Bancos", "C", 1.90, 0.33),
    ("ES0144580Y14", "Iberdrola", "ES", "Utilities", "A", 14.20, 0.18),
    ("ES0130670112", "Endesa", "ES", "Utilities", "B", 24.50, 0.21),
    ("ES0116870314", "Naturgy", "ES", "Utilities", "B", 25.80, 0.20),
    ("ES0173093024", "Redeia", "ES", "Utilities", "B", 17.30, 0.17),
    ("ES0130960018", "Enagás", "ES", "Utilities", "C", 13.90, 0.22),
    ("ES0125220311", "Acciona", "ES", "Utilities", "C", 118.00, 0.33),
    ("ES0165386014", "Solaria Energía y Medio Ambiente", "ES", "Utilities", "D", 9.50, 0.48),
    ("ES0173516115", "Repsol", "ES", "Energía", "B", 13.20, 0.27),
    ("ES0178430E18", "Telefónica", "ES", "Telecomunicaciones", "B", 4.20, 0.22),
    ("ES0105066007", "Cellnex Telecom", "ES", "Telecomunicaciones", "B", 33.00, 0.29),
    ("ES0148396007", "Inditex", "ES", "Consumo", "A", 48.90, 0.24),
    ("ES0109067019", "Amadeus IT Group", "ES", "Tecnología", "B", 67.00, 0.25),
    ("ES0118594417", "Indra Sistemas", "ES", "Tecnología", "C", 24.00, 0.36),
    ("ES0167050915", "ACS", "ES", "Industria", "B", 50.00, 0.24),
    ("ES0182870214", "Sacyr", "ES", "Industria", "C", 3.30, 0.30),
    ("ES0132945017", "Tubacex", "ES", "Industria", "E", 3.40, 0.40),
    ("ES0124244E34", "Mapfre", "ES", "Seguros", "B", 3.00, 0.22),
    ("ES0171996087", "Grifols", "ES", "Salud", "C", 9.80, 0.45),
    ("ES0157097017", "Almirall", "ES", "Salud", "D", 9.10, 0.33),
    ("ES0169501022", "Pharma Mar", "ES", "Salud", "D", 78.00, 0.45),
    ("ES0177542018", "International Airlines Group", "ES", "Transporte", "C", 4.00, 0.38),
    ("ES0105025003", "Merlin Properties", "ES", "Inmobiliario", "C", 10.60, 0.27),
    ("ES0139140174", "Inmobiliaria Colonial", "ES", "Inmobiliario", "C", 5.80, 0.29),
    ("ES0132105018", "Acerinox", "ES", "Materiales", "C", 9.90, 0.30),
    ("ES0130625512", "Ence Energía y Celulosa", "ES", "Materiales", "D", 3.00, 0.35),
    ("ES0105630315", "CIE Automotive", "ES", "Automóvil", "D", 25.00, 0.28),
    ("DE0007164600", "SAP", "DE", "Tecnología", "A", 235.00, 0.24),
    ("DE0006231004", "Infineon Technologies", "DE", "Tecnología", "A", 34.00, 0.38),
    ("DE0007236101", "Siemens", "DE", "Industria", "A", 190.00, 0.25),
    ("DE0008404005", "Allianz", "DE", "Seguros", "A", 330.00, 0.19),
    ("DE0008430026", "Munich Re", "DE", "Seguros", "A", 480.00, 0.20),
    ("DE0005557508", "Deutsche Telekom", "DE", "Telecomunicaciones", "A", 31.00, 0.17),
    ("DE0007100000", "Mercedes-Benz Group", "DE", "Automóvil", "A", 58.00, 0.27),
    ("DE0005190003", "BMW", "DE", "Automóvil", "A", 80.00, 0.27),
    ("DE0007664039", "Volkswagen (pref.)", "DE", "Automóvil", "A", 95.00, 0.31),
    ("DE000BASF111", "BASF", "DE", "Materiales", "A", 44.00, 0.25),
    ("DE000BAY0017", "Bayer", "DE", "Salud", "A", 25.00, 0.38),
    ("DE0005140008", "Deutsche Bank", "DE", "Bancos", "B", 20.00, 0.36),
    ("DE000ENAG999", "E.ON", "DE", "Utilities", "B", 13.50, 0.19),
    ("DE0007037129", "RWE", "DE", "Utilities", "B", 31.00, 0.26),
    ("DE0005552004", "DHL Group", "DE", "Transporte", "A", 38.00, 0.24),
    ("DE000A1EWWW0", "Adidas", "DE", "Consumo", "A", 210.00, 0.30),
    ("FR0000121014", "LVMH", "FR", "Consumo", "A", 610.00, 0.27),
    ("FR0000052292", "Hermès International", "FR", "Consumo", "A", 2300.00, 0.26),
    ("FR0000120321", "L'Oréal", "FR", "Consumo", "A", 360.00, 0.21),
    ("FR0000120644", "Danone", "FR", "Consumo", "A", 70.00, 0.17),
    ("FR0000120271", "TotalEnergies", "FR", "Energía", "A", 57.00, 0.22),
    ("FR0000120578", "Sanofi", "FR", "Salud", "A", 92.00, 0.19),
    ("FR0000121667", "EssilorLuxottica", "FR", "Salud", "A", 260.00, 0.20),
    ("FR0000131104", "BNP Paribas", "FR", "Bancos", "A", 68.00, 0.28),
    ("FR0000045072", "Crédit Agricole", "FR", "Bancos", "B", 15.00, 0.25),
    ("FR0000130809", "Société Générale", "FR", "Bancos", "B", 35.00, 0.38),
    ("FR0000120628", "AXA", "FR", "Seguros", "A", 36.00, 0.22),
    ("FR0000120073", "Air Liquide", "FR", "Materiales", "A", 170.00, 0.17),
    ("FR0000121972", "Schneider Electric", "FR", "Industria", "A", 230.00, 0.26),
    ("FR0000125486", "Vinci", "FR", "Industria", "A", 112.00, 0.20),
    ("FR0000073272", "Safran", "FR", "Industria", "A", 240.00, 0.24),
    ("FR0010208488", "Engie", "FR", "Utilities", "B", 17.00, 0.20),
    ("FR0000133308", "Orange", "FR", "Telecomunicaciones", "B", 10.50, 0.18),
    ("FR0000125338", "Capgemini", "FR", "Tecnología", "B", 150.00, 0.30),
    ("FR0014003TT8", "Dassault Systèmes", "FR", "Tecnología", "B", 30.00, 0.30),
    ("NL0010273215", "ASML Holding", "NL", "Tecnología", "A", 680.00, 0.35),
    ("NL0013654783", "Prosus", "NL", "Tecnología", "A", 45.00, 0.33),
    ("NL0011821202", "ING Groep", "NL", "Bancos", "A", 19.00, 0.27),
    ("NL0000009165", "Heineken", "NL", "Consumo", "B", 78.00, 0.20),
    ("NL0011794037", "Ahold Delhaize", "NL", "Consumo", "A", 34.00, 0.17),
    ("NL0000235190", "Airbus", "FR", "Industria", "A", 190.00, 0.27, "Países Bajos"),
    ("NL0011585146", "Ferrari", "IT", "Automóvil", "A", 400.00, 0.24, "Países Bajos"),
    ("NL00150001Q9", "Stellantis", "IT", "Automóvil", "B", 9.50, 0.36, "Países Bajos"),
    ("IT0003128367", "Enel", "IT", "Utilities", "A", 7.40, 0.19),
    ("IT0000072618", "Intesa Sanpaolo", "IT", "Bancos", "A", 4.60, 0.27),
    ("IT0005239360", "UniCredit", "IT", "Bancos", "A", 58.00, 0.33),
    ("IT0003132476", "Eni", "IT", "Energía", "A", 13.50, 0.22),
    ("IT0000062072", "Assicurazioni Generali", "IT", "Seguros", "B", 32.00, 0.19),
    ("BE0974293251", "Anheuser-Busch InBev", "BE", "Consumo", "A", 55.00, 0.22),
    ("FI0009000681", "Nokia", "FI", "Tecnología", "B", 4.50, 0.30),
    ("US0378331005", "Apple", "UQ", "Tecnología", "A", 205.00, 0.27),
    ("US5949181045", "Microsoft", "UQ", "Tecnología", "A", 420.00, 0.24),
    ("US67066G1040", "NVIDIA", "UQ", "Tecnología", "A", 160.00, 0.50),
    ("US02079K3059", "Alphabet (clase A)", "UQ", "Tecnología", "A", 230.00, 0.30),
    ("US30303M1027", "Meta Platforms", "UQ", "Tecnología", "A", 620.00, 0.38),
    ("US17275R1023", "Cisco Systems", "UQ", "Tecnología", "B", 60.00, 0.22),
    ("US4592001014", "IBM", "US", "Tecnología", "B", 240.00, 0.24),
    ("US68389X1050", "Oracle", "US", "Tecnología", "B", 220.00, 0.40),
    ("US0231351067", "Amazon.com", "UQ", "Consumo", "A", 200.00, 0.32),
    ("US88160R1014", "Tesla", "UQ", "Automóvil", "B", 380.00, 0.60),
    ("US46625H1005", "JPMorgan Chase", "US", "Bancos", "A", 260.00, 0.24),
    ("US0605051046", "Bank of America", "US", "Bancos", "A", 42.00, 0.27),
    ("US9497461015", "Wells Fargo", "US", "Bancos", "B", 70.00, 0.29),
    ("US1729674242", "Citigroup", "US", "Bancos", "B", 80.00, 0.32),
    ("US38141G1040", "Goldman Sachs", "US", "Bancos", "B", 600.00, 0.29),
    ("US92826C8394", "Visa", "US", "Servicios financieros", "A", 320.00, 0.20),
    ("US57636Q1040", "Mastercard", "US", "Servicios financieros", "A", 520.00, 0.21),
    ("US4781601046", "Johnson & Johnson", "US", "Salud", "A", 150.00, 0.16),
    ("US7170811035", "Pfizer", "US", "Salud", "B", 23.00, 0.24),
    ("US58933Y1055", "Merck & Co.", "US", "Salud", "B", 80.00, 0.24),
    ("US0028241000", "Abbott Laboratories", "US", "Salud", "B", 120.00, 0.20),
    ("US91324P1021", "UnitedHealth Group", "US", "Salud", "A", 280.00, 0.38),
    ("US7427181091", "Procter & Gamble", "US", "Consumo", "A", 150.00, 0.16),
    ("US1912161007", "Coca-Cola", "US", "Consumo", "A", 64.00, 0.15),
    ("US9311421039", "Walmart", "US", "Consumo", "A", 90.00, 0.20),
    ("US30231G1022", "Exxon Mobil", "US", "Energía", "A", 105.00, 0.24),
    ("US1667641005", "Chevron", "US", "Energía", "A", 140.00, 0.24),
    ("US65339F1012", "NextEra Energy", "US", "Utilities", "B", 65.00, 0.26),
    ("US8425871071", "Southern Company", "US", "Utilities", "B", 82.00, 0.18),
    ("US26441C2044", "Duke Energy", "US", "Utilities", "B", 105.00, 0.17),
    ("CH0038863350", "Nestlé", "CH", "Consumo", "A", 85.00, 0.16),
    ("CH0012032048", "Roche Holding", "CH", "Salud", "A", 270.00, 0.20),
    ("CH0012005267", "Novartis", "CH", "Salud", "A", 95.00, 0.18),
    ("CH0244767585", "UBS Group", "CH", "Bancos", "B", 30.00, 0.30),
    ("CH0011075394", "Zurich Insurance Group", "CH", "Seguros", "A", 590.00, 0.17),
    ("GB0005405286", "HSBC Holdings", "GB", "Bancos", "A", 10.50, 0.24),
    ("GB0008706128", "Lloyds Banking Group", "GB", "Bancos", "B", 0.75, 0.28),
    ("GB0031348658", "Barclays", "GB", "Bancos", "B", 3.30, 0.33),
    ("GB00BP6MXD84", "Shell", "GB", "Energía", "A", 31.00, 0.22),
    ("GB0007980591", "BP", "GB", "Energía", "B", 4.60, 0.27),
    ("GB0009895292", "AstraZeneca", "GB", "Salud", "A", 140.00, 0.21),
    ("GB00B10RZP78", "Unilever", "GB", "Consumo", "A", 55.00, 0.16),
    ("GB0002875804", "British American Tobacco", "GB", "Consumo", "B", 38.00, 0.22),
    ("GB00BDR05C01", "National Grid", "GB", "Utilities", "A", 12.00, 0.17),
]


def _acciones():
    filas = []
    for spec in _ACCIONES:
        isin, nombre, plaza, sector, tier, precio, vol = spec[:7]
        pais_plaza, indice, ric, mercado, mic, divisa = _PLAZAS[plaza]
        pais = spec[7] if len(spec) > 7 else pais_plaza
        base, nivel = _TIER_RV[tier]
        hc_vol = _r(max(0.0, vol - 0.18) * 0.6)
        hc_div = HAIRCUT_DIVISA[divisa]
        if tier in ("A", "B"):
            elegible_por = f"Pertenencia a índice ({indice})"
        elif tier == "E":
            elegible_por = "No elegible: liquidez insuficiente"
        else:
            elegible_por = "Liquidez y capitalización"
        filas.append({
            "isin": isin, "nombre_activo": nombre, "desc_tipo_instrumento": "Renta Variable", "desc_pais": pais,
            "precio": precio, "volatilidad": vol, "desc_moneda": divisa, "desc_clase_activo": "Acción ordinaria",
            "segmento": sector, "desc_mercado": mercado, "mic_mercado": mic,
            "indice_principal": indice if tier in ("A", "B", "C") else None,
            "ric_indice_princ": ric if tier in ("A", "B", "C") else None,
            "elegible_por": elegible_por, "nivel": nivel,
            "elegibilidad": base, "haircut_vol": hc_vol, "haircut_div": hc_div,
            "elegibilidad_hc": _elegibilidad_hc(base, hc_vol, hc_div) if base else 0.0,
        })
    return filas


# ==========================================================================
# Renta fija (emisiones ficticias, ISIN sintéticos)
# ==========================================================================

# Prefijo ISIN, país, emisor, segmento, clase, prioridad, rating S&P, divisa, [(clave, cupón, año), ...]
_BONOS = [
    ("ES", "España", "Bono del Estado", "Soberano", "Bono gubernamental", "Sénior", "A", "EUR",
     [("ES29", 2.70, 2029), ("ES31", 3.10, 2031), ("ES34", 3.45, 2034), ("ES39", 3.90, 2039)]),
    ("DE", "Alemania", "Bund", "Soberano", "Bono gubernamental", "Sénior", "AAA", "EUR",
     [("DE29", 2.10, 2029), ("DE33", 2.60, 2033), ("DE44", 2.50, 2044)]),
    ("FR", "Francia", "OAT", "Soberano", "Bono gubernamental", "Sénior", "AA-", "EUR",
     [("FR30", 2.75, 2030), ("FR34", 3.00, 2034), ("FR45", 3.25, 2045)]),
    ("IT", "Italia", "BTP", "Soberano", "Bono gubernamental", "Sénior", "BBB", "EUR",
     [("IT29", 3.35, 2029), ("IT33", 3.85, 2033), ("IT43", 4.45, 2043)]),
    ("PT", "Portugal", "OT Portugal", "Soberano", "Bono gubernamental", "Sénior", "A", "EUR",
     [("PT30", 2.875, 2030), ("PT35", 3.00, 2035)]),
    ("NL", "Países Bajos", "DSL Países Bajos", "Soberano", "Bono gubernamental", "Sénior", "AAA", "EUR",
     [("NL33", 2.50, 2033)]),
    ("BE", "Bélgica", "OLO Bélgica", "Soberano", "Bono gubernamental", "Sénior", "A+", "EUR", [("BE34", 3.00, 2034)]),
    ("AT", "Austria", "RAGB Austria", "Soberano", "Bono gubernamental", "Sénior", "AA+", "EUR", [("AT33", 2.90, 2033)]),
    ("US", "Estados Unidos", "US Treasury", "Soberano", "Bono gubernamental", "Sénior", "AA+", "USD",
     [("UST30", 4.00, 2030), ("UST34", 4.25, 2034), ("UST54", 4.625, 2054)]),
    ("XS", "España", "Iberdrola Finanzas", "Corporativo", "Bono corporativo", "Sénior", "BBB+", "EUR",
     [("IBE28", 3.125, 2028), ("IBE32", 3.375, 2032), ("IBE35", 3.625, 2035)]),
    ("XS", "España", "Telefónica Emisiones", "Corporativo", "Bono corporativo", "Sénior", "BBB-", "EUR",
     [("TEF31", 2.592, 2031), ("TEF33", 4.183, 2033)]),
    ("XS", "España", "Repsol Europe Finance", "Corporativo", "Bono corporativo", "Sénior", "BBB+", "EUR",
     [("REP34", 3.625, 2034)]),
    ("XS", "España", "Naturgy Finance", "Corporativo", "Bono corporativo", "Sénior", "BBB", "EUR", [("NTGY30", 3.25, 2030)]),
    ("XS", "España", "Ferrovial", "Corporativo", "Bono corporativo", "Sénior", "BBB", "EUR", [("FER30", 4.375, 2030)]),
    ("XS", "Francia", "TotalEnergies Capital", "Corporativo", "Bono corporativo", "Sénior", "A+", "EUR",
     [("TTE33", 3.16, 2033)]),
    ("XS", "Francia", "LVMH", "Corporativo", "Bono corporativo", "Sénior", "AA-", "EUR", [("MC29", 3.25, 2029)]),
    ("XS", "Alemania", "Siemens Financieringsmaatschappij", "Corporativo", "Bono corporativo", "Sénior", "A+", "EUR",
     [("SIE31", 3.00, 2031), ("SIE37", 3.375, 2037)]),
    ("XS", "Alemania", "Volkswagen International Finance", "Corporativo", "Bono corporativo", "Sénior", "BBB+", "EUR",
     [("VW30", 3.75, 2030)]),
    ("XS", "Italia", "Enel Finance International", "Corporativo", "Bono corporativo", "Sénior", "BBB", "EUR",
     [("ENEL32", 3.50, 2032)]),
    ("XS", "España", "Cellnex Finance", "Corporativo High Yield", "Bono corporativo", "Sénior", "BB+", "EUR",
     [("CLNX31", 3.875, 2031), ("CLNX33", 2.00, 2033)]),
    ("XS", "España", "Grifols", "Corporativo High Yield", "Bono corporativo", "Sénior", "B", "EUR",
     [("GRF30", 7.50, 2030)]),
    ("XS", "España", "Lorca Telecom Bondco", "Corporativo High Yield", "Bono corporativo", "Sénior", "B+", "EUR",
     [("LORCA27", 4.00, 2027)]),
    ("XS", "Francia", "Air France-KLM", "Corporativo High Yield", "Bono corporativo", "Sénior", "BB+", "EUR",
     [("AF29", 4.625, 2029)]),
    ("XS", "Francia", "Renault", "Corporativo High Yield", "Bono corporativo", "Sénior", "BB+", "EUR",
     [("RNO28", 2.50, 2028), ("RNO31", 4.75, 2031)]),
    ("XS", "España", "Banco Santander", "Financiero sénior", "Bono financiero", "Sénior preferente", "A", "EUR",
     [("SAN29", 3.25, 2029), ("SAN34", 3.75, 2034)]),
    ("XS", "España", "Banco Santander", "Financiero sénior", "Bono financiero", "Sénior no preferente", "BBB+", "EUR",
     [("SANSNP32", 3.50, 2032)]),
    ("XS", "España", "Banco Santander", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BBB-", "EUR",
     [("SANT2", 5.00, 2034)]),
    ("XS", "España", "BBVA", "Financiero sénior", "Bono financiero", "Sénior preferente", "A", "EUR",
     [("BBVA29", 3.375, 2029), ("BBVA33", 3.625, 2033)]),
    ("XS", "España", "BBVA", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BBB-", "EUR",
     [("BBVAT2", 4.375, 2034)]),
    ("XS", "España", "CaixaBank", "Financiero sénior", "Bono financiero", "Sénior preferente", "A-", "EUR",
     [("CABK30", 3.75, 2030)]),
    ("XS", "España", "CaixaBank", "Financiero sénior", "Bono financiero", "Sénior no preferente", "BBB+", "EUR",
     [("CABKSNP32", 4.125, 2032)]),
    ("XS", "España", "CaixaBank", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BB+", "EUR",
     [("CABKT2", 5.25, 2035)]),
    ("XS", "España", "Banco Sabadell", "Financiero sénior", "Bono financiero", "Sénior preferente", "BBB+", "EUR",
     [("SAB30", 4.00, 2030)]),
    ("XS", "España", "Banco Sabadell", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BB", "EUR",
     [("SABT2", 5.125, 2034)]),
    ("XS", "España", "Unicaja Banco", "Financiero sénior", "Bono financiero", "Sénior preferente", "BBB-", "EUR",
     [("UNI29", 4.50, 2029)]),
    ("XS", "España", "Unicaja Banco", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BB-", "EUR",
     [("UNIT2", 6.50, 2033)]),
    ("XS", "Francia", "BNP Paribas", "Financiero sénior", "Bono financiero", "Sénior preferente", "A+", "EUR",
     [("BNP31", 3.25, 2031)]),
    ("XS", "Francia", "BNP Paribas", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BBB+", "EUR",
     [("BNPT2", 4.75, 2034)]),
    ("XS", "Alemania", "Deutsche Bank", "Financiero sénior", "Bono financiero", "Sénior no preferente", "BBB", "EUR",
     [("DBK31", 4.00, 2031)]),
    ("XS", "Alemania", "Deutsche Bank", "Financiero subordinado", "Bono financiero", "Subordinada (Tier 2)", "BB+", "EUR",
     [("DBKT2", 5.625, 2033)]),
    ("XS", "Países Bajos", "ING Groep", "Financiero sénior", "Bono financiero", "Sénior no preferente", "A-", "EUR",
     [("ING32", 3.50, 2032)]),
    ("XS", "Italia", "Intesa Sanpaolo", "Financiero sénior", "Bono financiero", "Sénior preferente", "BBB+", "EUR",
     [("ISP30", 3.625, 2030)]),
    ("ES", "España", "TDA Hipotecario 2026-1", "Titulización", "Titulización", "Tramo A (sénior)", "AA", "EUR",
     [("TDA58", 3.10, 2058)]),
    ("ES", "España", "FT Consumo Préstamos 2025", "Titulización", "Titulización", "Tramo B (mezzanine)", "A-", "EUR",
     [("FTC35", 3.80, 2035)]),
    ("ES", "España", "FT Pyme Financiación 2024", "Titulización", "Titulización", "Tramo C (subordinado)", "BBB", "EUR",
     [("FTP36", 4.60, 2036)]),
]

_RENDIMIENTO_RATING = [(3, 2.45), (7, 2.95), (10, 3.45), (13, 4.80), (16, 6.40), (99, 9.0)]


def _elegibilidad_rf(notch, prioridad, segmento):
    for limite, valor in ((3, 0.95), (7, 0.90), (10, 0.80), (13, 0.55), (16, 0.30)):
        if notch <= limite:
            base = valor
            break
    else:
        base = 0.0
    ajuste = {"Sénior no preferente": 0.03, "Subordinada (Tier 2)": 0.10, "Subordinada (AT1)": 0.25,
              "Tramo B (mezzanine)": 0.10, "Tramo C (subordinado)": 0.20}.get(prioridad, 0.0)
    if segmento == "Titulización":
        ajuste += 0.10
    return round(max(0.0, base - ajuste), 4)


def _bonos(gen: _GeneradorIsin):
    filas, claves = [], {}
    for prefijo, pais, emisor, segmento, clase, prioridad, rating, divisa, emisiones in _BONOS:
        notch = ESCALA_SP.index(rating) + 1
        for clave, cupon, anio in emisiones:
            isin = gen.nuevo(prefijo)
            claves[clave] = isin
            vencimiento = dt.date(anio, 3 + (int(cupon * 100) % 9), 15 + (anio % 13))
            anios = (vencimiento - FECHA_DATOS).days / 365.25
            rendimiento = next(y for lim, y in _RENDIMIENTO_RATING if notch <= lim) + 0.02 * min(anios, 20)
            if divisa == "USD":
                rendimiento += 1.3
            precio = 1000 * (1 + (cupon - rendimiento) / 100 * min(anios, 12) * 0.9)
            vol = 0.012 + 0.0042 * min(anios, 25) + (0.03 if notch > 10 else 0) + (0.015 if "Subordinada" in prioridad else 0)
            hc_vol = _r(min(0.08, 0.004 * anios))
            hc_div = HAIRCUT_DIVISA[divisa]
            eleg = _elegibilidad_rf(notch, prioridad, segmento)
            nombre_emisor = "Obligaciones del Estado" if emisor == "Bono del Estado" and anios > 10 else emisor
            cupon_txt = f"{cupon:.3f}".rstrip("0").rstrip(".").replace(".", ",")
            filas.append({
                "isin": isin,
                "nombre_activo": f"{nombre_emisor} {cupon_txt} % {anio}",
                "desc_tipo_instrumento": "Titulización" if segmento == "Titulización" else "Renta Fija",
                "desc_pais": pais, "precio": round(precio, 2), "volatilidad": round(vol, 4), "desc_moneda": divisa,
                "desc_clase_activo": clase, "segmento": segmento,
                "desc_mercado": "AIAF Mercado de Renta Fija" if prefijo == "ES" else "Mercado OTC",
                "mic_mercado": "XDRF" if prefijo == "ES" else "XOFF",
                "elegible_por": "Rating ECAI",
                "desc_bono": "Bono flotante" if segmento == "Titulización" and prioridad.startswith("Tramo A") else "Bono a tipo fijo",
                "sp_rating": rating, "sp_rating_cp": "A-1" if notch <= 6 else ("A-2" if notch <= 9 else "B"),
                "moodys_rating": ESCALA_MOODYS[notch - 1],
                "fitchs_rating": ESCALA_SP[min(len(ESCALA_SP) - 1, notch - 1 + (1 if anio % 2 else 0))],
                "issuer_rating": rating, "prioridad_pagos": prioridad, "vencimiento": vencimiento.isoformat(),
                "rating": rating, "nivel": "Nivel 1" if notch <= 4 else ("Nivel 2" if notch <= 10 else "Nivel 3"),
                "ecai": _ecai(notch),
                "elegibilidad": eleg, "haircut_vol": hc_vol, "haircut_div": hc_div,
                "elegibilidad_hc": _elegibilidad_hc(eleg, hc_vol, hc_div) if eleg else 0.0,
            })
    return filas, claves


# ==========================================================================
# Fondos: ETF reales y fondos FI ficticios
# ==========================================================================

_CATEGORIAS_FONDO = {
    # categoría -> (elegibilidad base con lookthrough, volatilidad típica)
    "Monetario EUR": (0.95, 0.005), "RF Euro Gobierno": (0.90, 0.060), "RF Euro Corporativa": (0.85, 0.050),
    "RF Global Agregada": (0.85, 0.045), "RF High Yield": (0.60, 0.070), "RF Emergente": (0.55, 0.085),
    "Mixto Moderado": (0.75, 0.070), "Mixto Agresivo": (0.70, 0.110), "RV Global": (0.75, 0.145),
    "RV Europa": (0.75, 0.150), "RV EEUU": (0.75, 0.160), "RV España": (0.70, 0.180), "RV Emergente": (0.60, 0.180),
    "RV Tecnología": (0.60, 0.230), "Retorno Absoluto": (0.50, 0.050),
}

# (ISIN o clave, nombre, categoría, índice de referencia, vehículo, domicilio, divisa, lookthrough, precio, ajuste de vol.)
_FONDOS = [
    ("IE00B4L5Y983", "iShares Core MSCI World UCITS ETF (Acc)", "RV Global", "MSCI World", "ETF", "Irlanda", "EUR", True, 108.0, 0.0),
    ("IE00BK5BQT80", "Vanguard FTSE All-World UCITS ETF (Acc)", "RV Global", "FTSE All-World", "ETF", "Irlanda", "EUR", True, 138.0, -0.005),
    ("IE00BJ0KDQ92", "Xtrackers MSCI World UCITS ETF 1C", "RV Global", "MSCI World", "ETF", "Irlanda", "EUR", True, 118.0, 0.0),
    ("IE00B5BMR087", "iShares Core S&P 500 UCITS ETF (Acc)", "RV EEUU", "S&P 500", "ETF", "Irlanda", "EUR", True, 590.0, 0.0),
    ("IE00BFMXXD54", "Vanguard S&P 500 UCITS ETF (Acc)", "RV EEUU", "S&P 500", "ETF", "Irlanda", "EUR", True, 112.0, 0.0),
    ("IE00B53SZB19", "iShares NASDAQ 100 UCITS ETF (Acc)", "RV Tecnología", "NASDAQ 100", "ETF", "Irlanda", "EUR", True, 1150.0, 0.01),
    ("IE00B3WJKG14", "iShares S&P 500 Information Technology Sector UCITS ETF", "RV Tecnología", "S&P 500 Information Technology", "ETF", "Irlanda", "EUR", True, 33.0, 0.02),
    ("IE00B4K48X80", "iShares Core MSCI Europe UCITS ETF (Acc)", "RV Europa", "MSCI Europe", "ETF", "Irlanda", "EUR", True, 88.0, 0.0),
    ("LU0908500753", "Amundi Core Stoxx Europe 600 UCITS ETF", "RV Europa", "Stoxx Europe 600", "ETF", "Luxemburgo", "EUR", True, 260.0, 0.0),
    ("IE00B945VV12", "Vanguard FTSE Developed Europe UCITS ETF", "RV Europa", "FTSE Developed Europe", "ETF", "Irlanda", "EUR", True, 42.0, 0.0),
    ("IE00BKM4GZ66", "iShares Core MSCI EM IMI UCITS ETF (Acc)", "RV Emergente", "MSCI Emerging Markets IMI", "ETF", "Irlanda", "EUR", True, 36.0, -0.01),
    ("IE00B3VVMM84", "Vanguard FTSE Emerging Markets UCITS ETF", "RV Emergente", "FTSE Emerging", "ETF", "Irlanda", "EUR", True, 62.0, -0.005),
    ("IE00B3F81R35", "iShares Core € Corp Bond UCITS ETF", "RF Euro Corporativa", "Bloomberg Euro Aggregate Corporate", "ETF", "Irlanda", "EUR", True, 122.0, 0.0),
    ("IE00B4WXJJ64", "iShares Core € Govt Bond UCITS ETF", "RF Euro Gobierno", "Bloomberg Euro Treasury", "ETF", "Irlanda", "EUR", True, 115.0, 0.0),
    ("IE00BZ163G84", "Vanguard EUR Eurozone Government Bond UCITS ETF", "RF Euro Gobierno", "Bloomberg Euro Treasury", "ETF", "Irlanda", "EUR", True, 23.0, 0.0),
    ("IE00BDBRDM35", "iShares Core Global Aggregate Bond UCITS ETF EUR Hedged (Acc)", "RF Global Agregada", "Bloomberg Global Aggregate", "ETF", "Irlanda", "EUR", True, 5.2, 0.0),
    ("LU0290358497", "Xtrackers II EUR Overnight Rate Swap UCITS ETF 1C", "Monetario EUR", "€STR", "ETF", "Luxemburgo", "EUR", True, 147.0, 0.0),
    ("IE00BCRY6557", "iShares € Ultrashort Bond UCITS ETF", "Monetario EUR", "Markit iBoxx EUR Liquid Investment Grade Ultrashort", "ETF", "Irlanda", "EUR", True, 101.0, 0.002),
    ("IE00B66F4759", "iShares € High Yield Corp Bond UCITS ETF", "RF High Yield", "Markit iBoxx Euro Liquid High Yield", "ETF", "Irlanda", "EUR", True, 96.0, 0.0),
    ("IE00B2NPKV68", "iShares J.P. Morgan $ EM Bond UCITS ETF", "RF Emergente", "J.P. Morgan EMBI Global Core", "ETF", "Irlanda", "USD", True, 84.0, 0.0),
    # Fondos de inversión ficticios (ISIN sintético)
    ("F_MON1", "Ahorro Monetario FI", "Monetario EUR", "€STR", "Fondo de inversión", "España", "EUR", True, 12.4, 0.0),
    ("F_MON2", "Tesorería Plus FI", "Monetario EUR", "€STR", "Fondo de inversión", "España", "EUR", False, 105.3, 0.003),
    ("F_GOB1", "Horizonte Deuda Pública FI", "RF Euro Gobierno", "Bloomberg Euro Treasury", "Fondo de inversión", "España", "EUR", False, 9.8, 0.0),
    ("F_COR1", "Crédito Europeo FI", "RF Euro Corporativa", "Bloomberg Euro Aggregate Corporate", "Fondo de inversión", "España", "EUR", False, 14.1, 0.005),
    ("F_COR2", "Renta Fija Flexible FI", "RF Euro Corporativa", "Bloomberg Euro Aggregate", "Fondo de inversión", "España", "EUR", False, 11.6, 0.01),
    ("F_AGG1", "Renta Fija Global Cubierta FI", "RF Global Agregada", "Bloomberg Global Aggregate", "Fondo de inversión", "Luxemburgo", "EUR", True, 102.5, 0.0),
    ("F_HY1", "High Yield Europeo FI", "RF High Yield", "ICE BofA Euro High Yield", "Fondo de inversión", "España", "EUR", False, 13.2, 0.01),
    ("F_HY2", "High Yield Corto Plazo Índice FI", "RF High Yield", "ICE BofA Euro High Yield", "Fondo de inversión", "Luxemburgo", "EUR", True, 98.7, -0.01),
    ("F_EMD1", "Deuda Emergente FI (clase USD)", "RF Emergente", "J.P. Morgan EMBI Global", "Fondo de inversión", "Luxemburgo", "USD", False, 88.0, 0.01),
    ("F_EMD2", "Deuda Emergente Índice FI (cubierta EUR)", "RF Emergente", "J.P. Morgan EMBI Global", "Fondo de inversión", "Luxemburgo", "EUR", True, 94.0, 0.0),
    ("F_MOD1", "Estrategia Moderada FI", "Mixto Moderado", "50 % MSCI World / 50 % Bloomberg Euro Aggregate", "Fondo de inversión", "España", "EUR", True, 15.6, 0.0),
    ("F_MOD2", "Patrimonio Equilibrado FI", "Mixto Moderado", "50 % MSCI World / 50 % Bloomberg Euro Aggregate", "Fondo de inversión", "España", "EUR", False, 21.3, 0.005),
    ("F_MOD3", "Cartera Mixta Índice 40/60 FI", "Mixto Moderado", "40 % MSCI World / 60 % Bloomberg Euro Aggregate", "Fondo de inversión", "Luxemburgo", "EUR", True, 108.0, -0.005),
    ("F_AGR1", "Estrategia Dinámica FI", "Mixto Agresivo", "75 % MSCI World / 25 % Bloomberg Euro Aggregate", "Fondo de inversión", "España", "EUR", False, 18.9, 0.0),
    ("F_AGR2", "Cartera Mixta Índice 75/25 FI", "Mixto Agresivo", "75 % MSCI World / 25 % Bloomberg Euro Aggregate", "Fondo de inversión", "Luxemburgo", "EUR", True, 121.0, 0.0),
    ("F_RVG1", "Patrimonio Global Bolsa FI", "RV Global", "MSCI World", "Fondo de inversión", "España", "EUR", False, 24.7, 0.01),
    ("F_RVG2", "Selección Global Calidad FI", "RV Global", "MSCI World", "Fondo de inversión", "Luxemburgo", "EUR", False, 187.0, 0.015),
    ("F_RVE1", "Dividendo Europa FI", "RV Europa", "MSCI Europe High Dividend Yield", "Fondo de inversión", "España", "EUR", False, 16.2, 0.005),
    ("F_RVE2", "Bolsa Europea Valor FI", "RV Europa", "MSCI Europe Value", "Fondo de inversión", "España", "EUR", True, 13.8, 0.01),
    ("F_USA1", "Bolsa USA Selección FI (clase USD)", "RV EEUU", "S&P 500", "Fondo de inversión", "Luxemburgo", "USD", False, 312.0, 0.01),
    ("F_ESP1", "Bolsa España Valor FI", "RV España", "IBEX 35", "Fondo de inversión", "España", "EUR", False, 19.4, 0.01),
    ("F_ESP2", "Índice IBEX 35 FI", "RV España", "IBEX 35", "Fondo de inversión", "España", "EUR", True, 11.2, 0.0),
    ("F_ESP3", "Iberia Small Caps FI", "RV España", "IBEX Small Cap", "Fondo de inversión", "España", "EUR", False, 27.5, 0.04),
    ("F_EME1", "Emergentes Dinámico FI", "RV Emergente", "MSCI Emerging Markets", "Fondo de inversión", "Luxemburgo", "EUR", False, 142.0, 0.02),
    ("F_TEC1", "Tecnología Global FI", "RV Tecnología", "MSCI World Information Technology", "Fondo de inversión", "Luxemburgo", "EUR", False, 231.0, 0.02),
    ("F_RAB1", "Retorno Absoluto Conservador FI", "Retorno Absoluto", "€STR + 2 %", "Fondo de inversión", "España", "EUR", False, 10.9, 0.0),
    ("LU0478205379", "Xtrackers II EUR Corporate Bond UCITS ETF 1C", "RF Euro Corporativa", "Markit iBoxx EUR Liquid Corporates", "ETF", "Luxemburgo", "EUR", True, 150.0, 0.0),
    ("LU0490618542", "Xtrackers S&P 500 Swap UCITS ETF 1C", "RV EEUU", "S&P 500", "ETF", "Luxemburgo", "EUR", True, 108.0, 0.0),
    ("IE00BM67HT60", "Xtrackers MSCI World Information Technology UCITS ETF 1C", "RV Tecnología", "MSCI World Information Technology", "ETF", "Irlanda", "EUR", True, 88.0, 0.015),
    ("F_MON3", "Liquidez Euro Índice FI", "Monetario EUR", "€STR", "Fondo de inversión", "España", "EUR", True, 101.8, 0.0),
    ("F_GOB2", "Deuda Pública Euro Índice FI", "RF Euro Gobierno", "Bloomberg Euro Treasury", "Fondo de inversión", "Luxemburgo", "EUR", True, 96.4, 0.0),
    ("F_COR3", "Crédito Euro Índice FI", "RF Euro Corporativa", "Bloomberg Euro Aggregate Corporate", "Fondo de inversión", "Luxemburgo", "EUR", True, 104.2, 0.0),
    ("F_AGG2", "Renta Fija Global Índice FI (cubierta EUR)", "RF Global Agregada", "Bloomberg Global Aggregate", "Fondo de inversión", "Luxemburgo", "EUR", True, 99.1, 0.0),
    ("F_MOD4", "Perfil Moderado Índice FI", "Mixto Moderado", "50 % MSCI World / 50 % Bloomberg Euro Aggregate", "Fondo de inversión", "España", "EUR", True, 12.7, 0.0),
    ("F_AGR3", "Perfil Dinámico Índice FI", "Mixto Agresivo", "75 % MSCI World / 25 % Bloomberg Euro Aggregate", "Fondo de inversión", "España", "EUR", True, 14.9, 0.0),
    ("F_RVE3", "Bolsa Europa Índice FI", "RV Europa", "MSCI Europe", "Fondo de inversión", "Luxemburgo", "EUR", True, 132.0, 0.0),
    ("F_USA2", "Bolsa USA Índice FI", "RV EEUU", "S&P 500", "Fondo de inversión", "Luxemburgo", "EUR", True, 176.0, 0.0),
    ("F_ESP4", "Bolsa Española Selección FI", "RV España", "IBEX 35", "Fondo de inversión", "España", "EUR", True, 16.8, 0.005),
    ("F_EME2", "Emergentes Índice FI", "RV Emergente", "MSCI Emerging Markets", "Fondo de inversión", "Luxemburgo", "EUR", True, 118.0, 0.0),
    ("F_HY3", "High Yield Global Cubierto FI", "RF High Yield", "ICE BofA Global High Yield (cubierto EUR)", "Fondo de inversión", "Luxemburgo", "EUR", True, 92.5, 0.0),
    ("F_EMD3", "Bonos Emergentes Cubiertos FI", "RF Emergente", "J.P. Morgan EMBI Global Diversified (cubierto EUR)", "Fondo de inversión", "Luxemburgo", "EUR", True, 89.6, 0.0),
    ("F_RAB2", "Retorno Absoluto Multiestrategia FI", "Retorno Absoluto", "€STR + 3 %", "Fondo de inversión", "Luxemburgo", "EUR", True, 107.3, 0.01),
]


def _fondos(gen: _GeneradorIsin):
    filas, claves = [], {}
    for clave, nombre, categoria, indice, vehiculo, domicilio, divisa, lookthrough, precio, ajuste_vol in _FONDOS:
        if clave.startswith("F_"):
            isin = gen.nuevo("ES" if domicilio == "España" else "LU")
            claves[clave] = isin
        else:
            isin = clave
        base, vol = _CATEGORIAS_FONDO[categoria]
        vol = round(vol + ajuste_vol, 4)
        eleg = round(base - (0.0 if lookthrough else 0.15), 4)
        hc_vol = _r(max(0.0, vol - 0.10) * 0.5)
        hc_div = HAIRCUT_DIVISA[divisa]
        filas.append({
            "isin": isin, "nombre_activo": nombre, "desc_tipo_instrumento": "Fondo", "desc_pais": domicilio,
            "precio": precio, "volatilidad": vol, "desc_moneda": divisa, "desc_clase_activo": vehiculo,
            "segmento": categoria,
            "desc_mercado": "Xetra" if vehiculo == "ETF" else "Valor liquidativo diario",
            "mic_mercado": "XETR" if vehiculo == "ETF" else None,
            "indice_principal": indice,
            "elegible_por": "Lookthrough" if lookthrough else "Política de inversión (folleto)",
            "nivel": "Nivel 1" if lookthrough else "Nivel 2",
            "fecha_posicion_fondo": (FECHA_DATOS - dt.timedelta(days=27)).isoformat() if lookthrough else None,
            "lookthrough": "Sí" if lookthrough else "No",
            "elegibilidad": eleg, "haircut_vol": hc_vol, "haircut_div": hc_div,
            "elegibilidad_hc": _elegibilidad_hc(eleg, hc_vol, hc_div),
        })
    return filas, claves


# ==========================================================================
# Carteras en garantía (módulo de Colaterales)
# ==========================================================================

# Titulares: (nombre, primer apellido, segundo apellido)
_TITULARES = {
    "lfo": ("Lucía", "Fernández", "Ortega"),
    "tramontana": ("Inversiones Tramontana SL", None, None),
    "aranguren": ("Familia Aranguren FO", None, None),
    "cmv": ("Carlos", "Martín", "Vidal"),
    "agl": ("Andrea", "Gómez", "Lis"),
    "navalon": ("Grupo Navalón Holding SA", None, None),
    "mcp": ("Marina", "Castell", "Puig"),
    "jfv": ("Jordi", "Ferrer", "Vallès"),
    "isu": ("Irene", "Santamaría", "Ugarte"),
    "tmg": ("Tomás", "Medina", "Garrido"),
    "bls": ("Beatriz", "Llorente", "Soto"),
    "obr": ("Óscar", "Beltrán", "Ruiz"),
}

# Pignoración: ("pct", fracción de la cuenta) o ("isin", fracción pignorada de cada posición)
_CARTERAS = [
    ("CV-0031-482915", "lfo", "Cartera patrimonial España", ("pct", 1.0), [
        ("ES0113860A34", 180_000), ("ES0180907000", 120_000), ("ES0165386014", 90_000), ("ES0171996087", 110_000),
        ("ES0177542018", 80_000), ("ES0182870214", 70_000), ("ES0144580Y14", 200_000), ("ES0148396007", 150_000),
        ("ES34", 250_000), ("CLNX31", 120_000), ("F_ESP1", 140_000), ("ES0105025003", 60_000)]),
    ("CV-0102-731406", "tramontana", "Tesorería de empresa", ("pct", 0.8), [
        ("F_MON2", 600_000), ("F_MON1", 300_000), ("F_GOB1", 400_000), ("F_COR1", 350_000), ("IT29", 250_000),
        ("ES29", 300_000), ("SAN29", 200_000), ("UNI29", 150_000), ("TEF31", 150_000), ("ES0130670112", 100_000)]),
    ("CV-0210-559320", "aranguren", "Renta fija patrimonial", ("isin", 0.75), [
        ("DE33", 400_000), ("FR34", 350_000), ("IT33", 300_000), ("SANT2", 250_000), ("SABT2", 200_000),
        ("UNIT2", 150_000), ("DBKT2", 200_000), ("CABKT2", 150_000), ("GRF30", 120_000), ("LORCA27", 100_000),
        ("FTP36", 150_000), ("IBE32", 250_000)]),
    ("CV-0031-640277", "cmv", "Fondos de autor", ("pct", 1.0), [
        ("F_RVG1", 300_000), ("F_RVG2", 250_000), ("F_RVE1", 220_000), ("F_USA1", 200_000), ("F_EME1", 150_000),
        ("F_TEC1", 180_000), ("F_AGR1", 200_000), ("F_MOD2", 250_000), ("F_HY1", 150_000), ("F_EMD1", 120_000),
        ("F_RAB1", 100_000), ("PRIVADO", 180_000)]),
    ("CV-0102-218843", "agl", "Tecnología global", ("pct", 0.7), [
        ("US67066G1040", 220_000), ("US88160R1014", 150_000), ("US30303M1027", 160_000), ("US68389X1050", 120_000),
        ("US0378331005", 200_000), ("US5949181045", 180_000), ("DE0006231004", 100_000), ("NL0010273215", 160_000),
        ("NL0013654783", 90_000), ("FR0000125338", 80_000), ("FI0009000681", 60_000), ("F_TEC1", 100_000)]),
    ("CV-0210-904512", "navalon", "Banca europea", ("pct", 1.0), [
        ("DE0005140008", 300_000), ("FR0000130809", 250_000), ("CH0244767585", 200_000), ("GB0008706128", 150_000),
        ("GB0031348658", 180_000), ("ES0113860A34", 200_000), ("ES0180907000", 120_000), ("FR0000045072", 150_000),
        ("US9497461015", 120_000), ("US1729674242", 120_000)]),
    ("CV-0031-377059", "mcp", "Grandes valores europeos", ("pct", 1.0), [
        ("DE0007164600", 220_000), ("FR0000121014", 200_000), ("FR0000120271", 180_000), ("DE0008404005", 180_000),
        ("DE0007236101", 160_000), ("FR0000120578", 150_000), ("NL0010273215", 150_000), ("ES0144580Y14", 160_000),
        ("ES0148396007", 140_000), ("FR0000131104", 140_000), ("FR0000120073", 120_000), ("FR0000121972", 120_000)]),
    ("CV-0102-662190", "jfv", "Dividendo global", ("pct", 0.9), [
        ("US7170811035", 150_000), ("US58933Y1055", 120_000), ("GB0002875804", 150_000), ("GB0007980591", 140_000),
        ("US65339F1012", 120_000), ("US8425871071", 100_000), ("US1912161007", 130_000), ("US7427181091", 120_000),
        ("CH0038863350", 150_000), ("CH0012032048", 120_000), ("GB00BDR05C01", 100_000), ("US30231G1022", 120_000)]),
    ("CV-0210-128874", "isu", "Utilities e infraestructuras", ("pct", 1.0), [
        ("ES0165386014", 120_000), ("ES0125220311", 150_000), ("ES0130960018", 120_000), ("DE0007037129", 140_000),
        ("DE000ENAG999", 120_000), ("FR0010208488", 100_000), ("ES0173093024", 140_000), ("ES0116870314", 130_000),
        ("US65339F1012", 110_000), ("FER30", 150_000), ("ES0105066007", 120_000), ("IBE35", 150_000)]),
    ("CV-0031-845521", "tmg", "Salud y consumo", ("pct", 0.75), [
        ("ES0171996087", 160_000), ("ES0157097017", 120_000), ("ES0169501022", 90_000), ("DE000BAY0017", 140_000),
        ("US7170811035", 100_000), ("US91324P1021", 120_000), ("NL0000009165", 110_000), ("DE000A1EWWW0", 100_000),
        ("FR0000120644", 120_000), ("FR0000120321", 130_000), ("GB00B10RZP78", 110_000)]),
    ("CV-0102-390067", "bls", "Mixta moderada", ("pct", 1.0), [
        ("F_MOD1", 300_000), ("F_MOD2", 250_000), ("IE00B4L5Y983", 200_000), ("IE00B3F81R35", 200_000),
        ("F_COR2", 180_000), ("ES31", 200_000), ("FR30", 150_000), ("TEF33", 120_000), ("ES0113900J37", 150_000),
        ("ES0173516115", 100_000), ("ES0178430E18", 100_000), ("CLNX33", 100_000)]),
    ("CV-0210-773418", "obr", "Renta fija high yield y emergente", ("isin", 0.6), [
        ("GRF30", 200_000), ("LORCA27", 150_000), ("CLNX31", 200_000), ("AF29", 150_000), ("RNO31", 150_000),
        ("UNIT2", 180_000), ("F_EMD1", 150_000), ("IE00B2NPKV68", 120_000), ("UST54", 200_000), ("FTC35", 150_000)]),
]

# Posición sin cruce con el universo (fondo de capital privado no cotizado): se valora fuera del universo.
_PRIVADO = ("Fondo Capital Privado Infraestructuras III, FCR", 1000.0)


def _carteras(isin_de, precio_de, gen: _GeneradorIsin):
    rng = random.Random(_SEMILLA + 1)
    tablas = {k: [] for k in ("collateral_type", "client", "collateral", "client_collateral", "account_detail",
                              "guarantee", "pledged_assets")}
    tablas["collateral_type"].append({"id": 2, "name": "Cartera de valores"})
    ids = {"client": 900000, "collateral": 900000, "account_detail": 900000, "guarantee": 900000, "pledged_assets": 900000}

    def nuevo_id(tabla):
        ids[tabla] += 1
        return ids[tabla]

    clientes = {}
    for clave, (nombre, ape1, ape2) in _TITULARES.items():
        cid = nuevo_id("client")
        clientes[clave] = cid
        tablas["client"].append({
            "id": cid, "code": f"CLI-DEMO-{cid - 900000:03d}", "source_system": "DEMO_OPTIMIZADOR",
            "document_number": f"DEMO{cid - 900000:05d}", "client_name": nombre, "first_surname": ape1,
            "second_surname": ape2, "country_of_residence": "ES",
        })

    isin_privado = gen.nuevo("ES")
    for code, titular, comentario, (modo, fraccion), posiciones in _CARTERAS:
        col_id = nuevo_id("collateral")
        valor_total = 0.0
        filas_ad = []
        for clave, objetivo in posiciones:
            if clave == "PRIVADO":
                isin, descripcion, precio = isin_privado, _PRIVADO[0], _PRIVADO[1]
            else:
                isin = isin_de.get(clave, clave)
                descripcion, precio = precio_de[isin]
            # Ligera dispersión para que los importes no sean redondos. `objetivo` es el valor pignorado.
            objetivo = objetivo * (1 + rng.uniform(-0.04, 0.04))
            pignorados = max(1, round(objetivo / precio))
            titulos = max(pignorados, round(pignorados / fraccion))
            ad_id = nuevo_id("account_detail")
            filas_ad.append((ad_id, isin, titulos, pignorados, descripcion))
            valor_total += titulos * precio
            tablas["account_detail"].append({"id": ad_id, "collateral_id": col_id, "isin": isin,
                                             "number_of_titles": float(titulos), "description": descripcion})
        tablas["collateral"].append({
            "id": col_id, "code": code, "type_id": 2, "current_account": f"0182-{code[3:7]}-01-{col_id:010d}",
            "country": "ES", "is_external": False, "pledge_flag": True, "comment": comentario,
            "appraisal_value": round(valor_total, 2), "appraisal_date": FECHA_DATOS.isoformat(),
        })
        tablas["client_collateral"].append({"collateral_id": col_id, "client_id": clientes[titular],
                                            "intervention_type_id": None})
        g_id = nuevo_id("guarantee")
        tablas["guarantee"].append({
            "id": g_id, "contract_id": None, "collateral_id": col_id,
            "percentage_applied": fraccion if modo == "pct" else None, "amount_applied": None,
            "is_pledge_whole_account": modo == "pct" and fraccion >= 1.0,
        })
        if modo == "isin":
            for ad_id, _isin, _titulos, pignorados, _desc in filas_ad:
                tablas["pledged_assets"].append({"id": nuevo_id("pledged_assets"), "guarantee_id": g_id,
                                                 "account_detail_id": ad_id, "quantity": float(pignorados)})
    return tablas, isin_privado


# ==========================================================================
# Ejemplo de cartera subida en CSV
# ==========================================================================

def cartera_csv_ejemplo(isin_de, universo_por_isin) -> list:
    """Posiciones de la cartera CSV de ejemplo (mismo formato que la plantilla).

    Incluye un pagaré no cotizado que no cruza con el universo, para ilustrar el aviso.
    """
    filas = [("ES0113860A34", 50_000), ("ES0171996087", 10_000), ("US67066G1040", 1_100), ("US88160R1014", 300),
             ("F_RVG1", 8_500), ("IT33", 180), ("ES0144580Y14", 10_000), ("F_HY1", 9_000)]
    posiciones = []
    for clave, titulos in filas:
        activo = universo_por_isin[isin_de.get(clave, clave)]
        posiciones.append({
            "isin": activo["isin"], "nombre": activo["nombre_activo"],
            "valor_garantia": round(titulos * activo["precio"], 2), "elegibilidad_hc": activo["elegibilidad_hc"],
            "titulos_pignorados": float(titulos),
        })
    base = "XS299999999"
    posiciones.append({"isin": base + digito_control_isin(base), "nombre": "Pagaré Promociones Costa Norte 2027",
                       "valor_garantia": 60_000.0, "elegibilidad_hc": 0.0, "titulos_pignorados": 60.0})
    return posiciones


# ==========================================================================
# Generación
# ==========================================================================

def construir():
    """Devuelve {tabla: filas} y el ejemplo de CSV. No escribe en disco."""
    rng = random.Random(_SEMILLA)
    acciones = _acciones()
    fondos_reales = [f[0] for f in _FONDOS if not f[0].startswith("F_")]
    gen = _GeneradorIsin(rng, [a["isin"] for a in acciones] + fondos_reales)
    bonos, claves_bonos = _bonos(gen)
    fondos, claves_fondos = _fondos(gen)
    universo = acciones + bonos + fondos
    for fila in universo:
        for col in COLUMNAS_UNIVERSO:
            fila.setdefault(col, None)
    universo = [{col: fila[col] for col in COLUMNAS_UNIVERSO} for fila in universo]

    isin_de = {**claves_bonos, **claves_fondos}
    precio_de = {f["isin"]: (f["nombre_activo"], f["precio"]) for f in universo}
    tablas, _isin_privado = _carteras(isin_de, precio_de, gen)
    tablas[TABLA_UNIVERSO] = universo
    ejemplo = cartera_csv_ejemplo(isin_de, {f["isin"]: f for f in universo})
    return tablas, ejemplo


def escribir(directorio: Path, forzar: bool = False) -> dict:
    """Escribe un JSON por tabla en `directorio`. Sin `forzar` no sobrescribe ficheros existentes."""
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    tablas, ejemplo = construir()
    escritos = {}
    for tabla in TABLAS:
        ruta = directorio / f"{tabla}.json"
        if ruta.exists() and not forzar:
            continue
        tmp = ruta.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(tablas[tabla], fh, ensure_ascii=False, indent=1)
        os.replace(tmp, ruta)
        escritos[tabla] = len(tablas[tabla])
    manifiesto = {
        "descripcion": "Datos de demostración del Optimizador de elegibilidad. Un fichero por tabla de PostgreSQL, "
                       "con las mismas columnas que los modelos de src/models. ISIN de renta variable y ETF reales; "
                       "precios, volatilidades, ratings, elegibilidades y haircuts ilustrativos. Bonos y fondos FI ficticios.",
        "fecha_datos": FECHA_DATOS.isoformat(),
        "tablas": {t: len(tablas[t]) for t in TABLAS},
        "carga_en_bbdd": "python -m src.services.optimizador.cargar_bbdd  (añadir --ejecutar para escribir)",
        "carteras_csv": "carteras_csv.json guarda las carteras subidas desde el módulo (no es una tabla de la BBDD).",
    }
    with open(directorio / "_manifiesto.json", "w", encoding="utf-8") as fh:
        json.dump(manifiesto, fh, ensure_ascii=False, indent=1)
    return escritos


if __name__ == "__main__":
    from src.services.optimizador.datos import directorio_datos  # noqa: E402

    resultado = escribir(directorio_datos(), forzar="--forzar" in sys.argv)
    print("Tablas escritas:", resultado or "ninguna (ya existían; usa --forzar para regenerarlas)")
