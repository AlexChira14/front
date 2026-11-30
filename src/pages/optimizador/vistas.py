"""Piezas de presentación del Optimizador de elegibilidad (sin callbacks ni acceso a datos).

Colores (assets/views/optimizador.css): la tinta representa la elegibilidad actual, el naranja de
marca la mejora que propone el optimizador y el verde solo el estado «mejora».
"""
import datetime as dt

from dash import html

from src.components.ui import empty_state
from src.services.optimizador import motor
from src.services.optimizador.motor import FAMILIA_LABEL, eur, eur_compacto, num, pct, pp

ICONO_IA = "fas fa-wand-magic-sparkles"
ESTADO_ICONO = {"igual": "fas fa-circle-check", "parecido": "fas fa-circle-half-stroke", "distinto": "fas fa-circle-xmark"}
ESTADO_TEXTO = {"igual": "Coincide", "parecido": "Parecido", "distinto": "Distinto"}

ORDENES = [
    {"label": "Mayor mejora de elegibilidad", "value": "mejora"},
    {"label": "Mayor valor recortado adicional", "value": "mejora_eur"},
    {"label": "Menor elegibilidad actual", "value": "elegibilidad"},
    {"label": "Mayor valor en garantía", "value": "valor"},
    {"label": "Identificador", "value": "codigo"},
]


def ordenar(analisis, orden="mejora"):
    claves = {
        "mejora": lambda a: -(a["metricas"]["mejora"] or 0),
        "mejora_eur": lambda a: -(a["metricas"]["mejora_eur"] or 0),
        "elegibilidad": lambda a: a["metricas"]["elegibilidad"] if a["metricas"]["elegibilidad"] is not None else 9,
        "valor": lambda a: -(a["metricas"]["valor"] or 0),
        "codigo": lambda a: str(a.get("codigo") or ""),
    }
    return sorted(analisis, key=claves.get(orden, claves["mejora"]))


def _fecha_hora(iso):
    try:
        return dt.datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return iso or ""


# --------------------------------------------------------------------------
# Barras
# --------------------------------------------------------------------------

def barra_mejora(actual, optimizada=None, tamano="md"):
    """Barra de elegibilidad: tramo actual (tinta) + mejora propuesta (marca)."""
    a = max(0.0, min(1.0, actual or 0.0))
    o = a if optimizada is None else max(a, min(1.0, optimizada))
    tramos = [html.Span(className="opt-gain__base", style={"width": f"{a * 100:.2f}%"})]
    if o - a > 0.0005:
        tramos.append(html.Span(className="opt-gain__plus", style={"left": f"{a * 100:.2f}%",
                                                                   "width": f"{(o - a) * 100:.2f}%"}))
    texto = f"Actual {pct(a)}" + (f" · optimizada {pct(o)}" if optimizada is not None else "")
    return html.Span(tramos, className=f"opt-gain opt-gain--{tamano}", title=texto, role="img",
                     **{"aria-label": texto})


def leyenda():
    return html.Span([
        html.Span([html.Span(className="opt-key opt-key--base"), "Elegibilidad actual"], className="opt-legend__item"),
        html.Span([html.Span(className="opt-key opt-key--plus"), "Mejora propuesta"], className="opt-legend__item"),
    ], className="opt-legend")


def anillo(similitud):
    return html.Span(html.Span(f"{num(similitud, 0)} %", className="opt-ring__txt"), className="opt-ring",
                     style={"--p": f"{similitud:.0f}"}, title=f"Similitud {num(similitud, 1)} %")


# --------------------------------------------------------------------------
# Resumen de carteras
# --------------------------------------------------------------------------

def _stat(label, value, hint=None, extra=None):
    return html.Div([html.Span(label, className="stat__label"), html.Span(value, className="stat__value"),
                     html.Span(hint, className="stat__hint") if hint else None, extra], className="stat")


def kpis(analisis):
    validas = [a for a in analisis if a["metricas"]["valor"]]
    valor = sum(a["metricas"]["valor"] for a in validas)
    recortado = sum(a["metricas"]["recortado"] for a in validas)
    recortado_opt = sum(a["metricas"]["recortado_opt"] for a in validas)
    e_act = recortado / valor if valor else None
    e_opt = recortado_opt / valor if valor else None
    con_mejora = sum(1 for a in validas if a["metricas"]["n_sustituciones"])
    # Solo métricas: con Colaterales llegan resúmenes (sin el detalle de las sustituciones)
    n_sus = sum(a["metricas"]["n_sustituciones"] for a in validas)
    sim = (sum(a["metricas"]["similitud_media"] * a["metricas"]["n_sustituciones"] for a in validas
               if a["metricas"]["n_sustituciones"]) / n_sus) if n_sus else None
    n = len(analisis)
    return html.Div([
        _stat("Carteras analizadas", num(n), f"{num(con_mejora)} con margen de mejora"),
        _stat("Valor en garantía", eur_compacto(valor),
              f"{num(sum(a['metricas']['n_posiciones'] for a in analisis))} posiciones"),
        _stat("Elegibilidad recortada media", pct(e_opt) if n_sus else pct(e_act),
              f"Actual {pct(e_act)} · {pp((e_opt or 0) - (e_act or 0))} tras optimizar" if n_sus
              else "Ponderada por el valor de la garantía",
              html.Span(barra_mejora(e_act, e_opt), className="opt-stat__bar")),
        _stat("Valor recortado adicional", f"+{eur_compacto(recortado_opt - recortado)}",
              f"{num(n_sus)} sustituciones · similitud media {num(sim, 0)} %" if n_sus
              else "Sin sustituciones propuestas"),
    ], className="grid grid--stats opt-kpis")


def fila_cartera(a, seleccion=None):
    m = a["metricas"]
    if a["origen"] == "csv":
        detalle = [a.get("fichero") or "CSV", f"subida {_fecha_hora(a.get('subida'))}"]
    else:
        detalle = [a.get("titular") or a.get("tipo"), a.get("descripcion")]
    detalle.append(f"{m['n_posiciones']} posiciones")
    seleccionada = bool(seleccion and seleccion.get("origen") == a["origen"] and seleccion.get("id") == a["id"])
    if m["n_sustituciones"]:
        delta = html.Span(pp(m["mejora"]), className="pill pill--success")
    elif m["valor"]:
        delta = html.Span([html.I(className="fas fa-check"), "Optimizada"], className="pill")
    else:
        delta = html.Span("Sin valor", className="pill pill--warning")
    return html.Button(
        [
            html.Span([html.Strong(a.get("codigo") or a["id"]), html.Span(" · ".join(d for d in detalle if d))],
                      className="opt-row__id"),
            html.Span(eur_compacto(m["valor"]), className="opt-row__num"),
            html.Span([
                barra_mejora(m["elegibilidad"], m["elegibilidad_opt"]),
                html.Span([html.Span(pct(m["elegibilidad"])), html.I(className="fas fa-arrow-right"),
                           html.Strong(pct(m["elegibilidad_opt"]))], className="opt-row__vals"),
            ], className="opt-row__bar"),
            html.Span(delta, className="opt-row__delta"),
            html.Span([html.Strong(m["n_sustituciones"]), f" / {motor.MAX_SUSTITUCIONES}"], className="opt-row__subs"),
            html.I(className="fas fa-chevron-right opt-row__go", **{"aria-hidden": "true"}),
        ],
        id={"type": "opt-cartera", "origen": a["origen"], "id": a["id"]},
        n_clicks=0,
        className="opt-row is-selected" if seleccionada else "opt-row",
        title=f"Analizar {a.get('codigo') or a['id']}",
    )


def lista_carteras(analisis, seleccion=None, vacio="No hay carteras que mostrar.", limite=None):
    """Filas del resumen. Con `limite` solo se pintan las primeras (con miles de colaterales la página
    sería muy pesada); el buscador permite llegar a cualquier otra."""
    if not analisis:
        return empty_state(vacio, icon="fas fa-folder-open")
    cabecera = html.Div([
        html.Span("Cartera"), html.Span("Valor garantía", className="is-num"),
        html.Span(["Elegibilidad recortada ", leyenda()]), html.Span("Mejora"), html.Span("Sustituciones"), html.Span(),
    ], className="opt-list__head")
    visibles = analisis[:limite] if limite else analisis
    pie = None
    if len(visibles) < len(analisis):
        pie = html.P([html.I(className="fas fa-circle-info"),
                      f"Se muestran las {num(len(visibles))} primeras de {num(len(analisis))} carteras según el orden "
                      "elegido. Usa el buscador para localizar cualquier otra."], className="opt-list__more")
    return html.Div([cabecera, *[fila_cartera(a, seleccion) for a in visibles], pie], className="opt-list")


def progreso(estado):
    """Aviso mientras se calcula el primer análisis de las carteras de Colaterales."""
    total, hechas = estado["total"], estado["hechas"]
    fraccion = min(1.0, hechas / total) if total else 0.0
    detalle = f"{num(hechas)} de {num(total)} carteras analizadas" if total else "Preparando los datos"
    return html.Div([
        html.Div([
            html.I(className=f"{ICONO_IA} opt-wait__icon"),
            html.Div([
                html.H2("Analizando las carteras de Colaterales", className="opt-wait__title"),
                html.P(estado["fase"] or "Leyendo el universo de activos y los colaterales", className="opt-wait__phase"),
            ]),
        ], className="opt-wait__head"),
        html.Div(html.Div(className="opt-wait__fill", style={"width": f"{fraccion * 100:.1f}%"}),
                 className="opt-wait__track", role="progressbar",
                 **{"aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": round(fraccion * 100),
                    "aria-label": "Progreso del análisis"}),
        html.P(f"{detalle}. Solo la primera carga tras arrancar la aplicación tarda: después el análisis se guarda "
               "en memoria y se actualiza en segundo plano.", className="opt-note"),
    ], className="panel opt-wait")


def panel_csv(analisis, seleccion=None):
    if not analisis:
        return empty_state("Todavía no se ha subido ninguna cartera. Usa «Subir cartera CSV» con el formato de la "
                           "plantilla.", icon="fas fa-file-csv")
    return html.Div([kpis(analisis), lista_carteras(analisis, seleccion)])


def formato_csv():
    columnas = [
        ("ISIN", "Obligatoria. Se cruza con el universo de activos para recuperar sus características."),
        ("Nombre de la garantía", "Opcional. Si falta, se usa el nombre del universo."),
        ("Valor garantía", "Valor pignorado en euros. Si falta, títulos pignorados × precio del universo."),
        ("elegibilidad_hc", "Elegibilidad recortada: 0,6950 o 69,5 %. Si falta, la del universo."),
        ("Títulos pignorados", "Número de títulos en garantía."),
        ("Cartera", "Opcional. Permite subir varias carteras en un mismo fichero."),
    ]
    return html.Div([
        html.Div([
            html.H3("Formato del fichero", className="panel__title"),
            html.P("CSV separado por «;» o «,», con cabecera. Decimales con coma o punto.", className="panel__hint"),
        ]),
        html.Dl([html.Div([html.Dt(c), html.Dd(t)], className="opt-format__row") for c, t in columnas],
                className="opt-format"),
    ], className="opt-format__wrap")


# --------------------------------------------------------------------------
# Detalle de una cartera
# --------------------------------------------------------------------------

def titulo_detalle(a):
    if a is None:
        return html.Div([html.P("Análisis de cartera", className="page-header__eyebrow"),
                         html.H2("Selecciona una cartera", className="opt-det__title")])
    origen = "Cartera subida en CSV" if a["origen"] == "csv" else "Cartera del módulo de Colaterales"
    partes = [a.get("titular"), a.get("tipo") if a["origen"] != "csv" else a.get("fichero"), a.get("pignoracion")]
    return html.Div([
        html.P(["Análisis de cartera · ", origen], className="page-header__eyebrow"),
        html.H2(a.get("codigo") or a["id"], className="opt-det__title"),
        html.P(" · ".join(p for p in partes if p), className="opt-det__sub"),
    ])


def comparativa(m):
    sin_cambios = not m["n_sustituciones"]
    return html.Div([
        html.Div([
            html.Span("Elegibilidad recortada actual", className="opt-cmp__label"),
            html.Span(pct(m["elegibilidad"]), className="opt-cmp__value"),
            barra_mejora(m["elegibilidad"], tamano="lg"),
            html.Span(f"{eur(m['recortado'])} de valor recortado sobre {eur(m['valor'])}", className="opt-cmp__hint"),
        ], className="opt-cmp__side"),
        html.Div([
            html.Span(pp(m["mejora"]), className="opt-cmp__delta"),
            html.Span("de elegibilidad recortada" if not sin_cambios else "sin cambios", className="opt-cmp__hint"),
            html.Span(f"+{eur(m['mejora_eur'])}", className="opt-cmp__eur"),
            html.Span(f"{m['n_sustituciones']} de {motor.MAX_SUSTITUCIONES} sustituciones", className="opt-cmp__hint"),
            html.I(className="fas fa-arrow-right-long opt-cmp__arrow", **{"aria-hidden": "true"}),
        ], className="opt-cmp__mid"),
        html.Div([
            html.Span("Tras la optimización", className="opt-cmp__label"),
            html.Span(pct(m["elegibilidad_opt"]), className="opt-cmp__value"),
            barra_mejora(m["elegibilidad"], m["elegibilidad_opt"], tamano="lg"),
            html.Span(f"{eur(m['recortado_opt'])} de valor recortado sobre {eur(m['valor'])}", className="opt-cmp__hint"),
        ], className="opt-cmp__side is-opt"),
    ], className="opt-cmp")


def nota_ia(parrafos, avisos=None, titulo="Lectura del optimizador"):
    return html.Section([
        html.Div([
            html.Span(html.I(className=ICONO_IA), className="opt-ai__icon", **{"aria-hidden": "true"}),
            html.Div([html.H3(titulo, className="opt-ai__title"),
                      html.P("Redactado automáticamente a partir de los criterios de similitud y de elegibilidad "
                             "recortada.", className="opt-ai__hint")]),
        ], className="opt-ai__head"),
        *[html.P(p, className="opt-ai__p") for p in parrafos],
        html.Ul([html.Li([html.I(className="fas fa-triangle-exclamation"), a]) for a in avisos],
                className="opt-ai__warn") if avisos else None,
    ], className="opt-ai")


def _chips(a):
    if not a:
        return []
    fam = a.get("fam")
    chips = [FAMILIA_LABEL.get(fam), a.get("segmento"), a.get("desc_pais"), a.get("desc_moneda")]
    if fam == "RF":
        chips.append(f"Rating {a['rating']}" if a.get("rating") else None)
        chips.append(f"Vto. {a['vencimiento'][:4]}" if a.get("vencimiento") else None)
        chips.append(a.get("prioridad_pagos"))
    else:
        chips.append(f"Vol. {pct(a['vol'], 0)}" if a.get("vol") is not None else None)
    if fam == "FONDO":
        chips.append(a.get("desc_clase_activo"))
        chips.append("Con lookthrough" if motor._norm(a.get("lookthrough")) in ("si", "s") else "Sin lookthrough")
    elif fam == "RV" and a.get("indice_principal"):
        chips.append(a["indice_principal"])
    return [c for c in chips if c]


def _desglose_elegibilidad(a):
    if not a or a.get("elegibilidad") is None:
        return None
    partes = [f"Base {pct(a['elegibilidad'], 0)}"]
    if a.get("haircut_vol"):
        partes.append(f"− {num(a['haircut_vol'] * 100, 1)} pp vol.")
    if a.get("haircut_div"):
        partes.append(f"− {num(a['haircut_div'] * 100, 1)} pp divisa")
    return " ".join(partes)


def ficha_activo(info, rol, valor, titulos, destino=False):
    a = info.get("activo") or {}
    return html.Div([
        html.Span(rol, className="opt-asset__role"),
        html.Span(info["nombre"], className="opt-asset__name"),
        html.Code(info["isin"], className="opt-asset__isin"),
        html.Span([html.Span(c, className="opt-chip") for c in _chips(a)], className="opt-chips"),
        html.Dl([
            html.Div([html.Dt("Elegibilidad recortada"),
                      html.Dd([html.Strong(pct(info["e_hc"])),
                               html.Small(_desglose_elegibilidad(a)) if _desglose_elegibilidad(a) else None])]),
            html.Div([html.Dt("Valor garantía"), html.Dd(eur(valor))]),
            html.Div([html.Dt("Títulos" + (" (estimados)" if destino else "")),
                      html.Dd(("≈ " if destino else "") + num(titulos) if titulos is not None else "—")]),
        ], className="opt-asset__nums"),
    ], className="opt-asset is-target" if destino else "opt-asset")


def lista_criterios(desglose):
    items = []
    for f in desglose:
        valores = f["destino"] if f["estado"] == "igual" else f"{f['origen']} → {f['destino']}"
        items.append(html.Li([
            html.I(className=ESTADO_ICONO[f["estado"]], title=ESTADO_TEXTO[f["estado"]], **{"aria-hidden": "true"}),
            html.Span([html.Span(f["etiqueta"], className="opt-crit__label"),
                       html.Span([html.Span(f"{ESTADO_TEXTO[f['estado']]}: ", className="visually-hidden"), valores],
                                 className="opt-crit__val")], className="opt-crit__txt"),
            html.Span(html.Span(className="opt-crit__fill", style={"width": f"{f['score'] * 100:.0f}%"}),
                      className="opt-crit__track",
                      title=f"Coincidencia {f['score'] * 100:.0f} % · peso {f['peso_rel'] * 100:.0f} %"),
            html.Span(f"{f['peso_rel'] * 100:.0f} %", className="opt-crit__w", title="Peso del criterio"),
        ], className=f"opt-crit__item is-{f['estado']}"))
    return html.Ul(items, className="opt-crit")


def tabla_alternativas(s):
    filas = []
    for i, a in enumerate(s["alternativas"], start=1):
        filas.append(html.Tr([
            html.Td(i, className="is-num opt-muted"),
            html.Td([html.Span(a["nombre"], className="opt-alt__name"),
                     html.Span(" Propuesta", className="pill pill--success opt-alt__tag") if a.get("recomendada") else None,
                     html.Code(a["isin"], className="opt-alt__isin")]),
            html.Td(html.Span([html.Span(html.Span(className="opt-sim__fill", style={"width": f"{a['similitud']:.0f}%"}),
                                         className="opt-sim"), f"{num(a['similitud'], 0)} %"], className="opt-sim__wrap")),
            html.Td(pct(a["e_hc"]), className="is-num"),
            html.Td(pp(a["mejora"]), className="is-num opt-up"),
            html.Td(f"+{eur(a['impacto'])}", className="is-num"),
        ], className="is-reco" if a.get("recomendada") else None))
    tabla = html.Table([
        html.Thead(html.Tr([html.Th("#", className="is-num"), html.Th("Activo"), html.Th("Similitud"),
                            html.Th("Elegib. recortada", className="is-num"), html.Th("Mejora", className="is-num"),
                            html.Th("Valor recortado", className="is-num")])),
        html.Tbody(filas),
    ], className="opt-table opt-table--alts")
    nota = None
    if len(s["alternativas"]) < 3:
        n = len(s["alternativas"])
        nota = html.P(f"Solo {n} activo{'s' if n != 1 else ''} del universo cumple{'n' if n != 1 else ''} todos los "
                      f"criterios (similitud ≥ {num(motor.UMBRAL_SIMILITUD, 0)} %, "
                      f"{motor.REQUISITOS_TEXTO.get((s['origen']['activo'] or {}).get('fam'), 'mismo tipo')} y más "
                      "elegibilidad recortada).", className="opt-note")
    return html.Div([html.Div(tabla, className="opt-table__scroll"), nota])


def tarjeta_sustitucion(s):
    o, d = s["origen"], s["destino"]
    fam = (o.get("activo") or {}).get("fam")
    return html.Article([
        html.Header([
            html.Span(s["n"], className="opt-sub__n"),
            html.Div([
                html.H4(["Sustituir ", html.Strong(o["nombre"]), " por ", html.Strong(d["nombre"])],
                        className="opt-sub__title"),
                html.P(f"{FAMILIA_LABEL.get(fam, 'Activo')} · {motor.REQUISITOS_TEXTO.get(fam, '')} · "
                       f"{s['n_similares']} candidato{'s' if s['n_similares'] != 1 else ''} con similitud ≥ "
                       f"{num(motor.UMBRAL_SIMILITUD, 0)} %", className="opt-sub__meta"),
            ], className="opt-sub__heading"),
            html.Div([html.Span(pp(d["mejora"]), className="pill pill--success"),
                      html.Span(f"+{eur(s['impacto'])} recortados", className="opt-sub__impact")],
                     className="opt-sub__kpis"),
        ], className="opt-sub__head"),
        html.Div([
            ficha_activo(o, "Activo actual", o["valor"], o["titulos"]),
            html.Div([anillo(d["similitud"]), html.Span("similitud", className="opt-swap__lbl"),
                      html.I(className="fas fa-arrow-right-long opt-swap__arrow", **{"aria-hidden": "true"})],
                     className="opt-swap__link"),
            ficha_activo(d, "Activo propuesto", o["valor"], d["titulos"], destino=True),
        ], className="opt-swap"),
        html.Div([
            html.Div([html.H5("Por qué son similares", className="opt-h5"), lista_criterios(d["desglose"])],
                     className="opt-sub__why"),
            html.Div([html.H5(f"Alternativas similares ({len(s['alternativas'])})", className="opt-h5"),
                      tabla_alternativas(s)], className="opt-sub__alts"),
        ], className="opt-sub__body"),
        html.P([html.I(className=ICONO_IA, **{"aria-hidden": "true"}), html.Span(s["comentario"])],
               className="opt-sub__ai"),
    ], className="opt-sub")


def tabla_posiciones(a):
    m = a["metricas"]
    filas = []
    for p in sorted(a["posiciones"], key=lambda p: -(p["valor"] or 0)):
        if not p["cruza"]:
            propuesta = html.Span([html.I(className="fas fa-triangle-exclamation"), "Sin cruce con el universo"],
                                  className="pill pill--warning")
        elif p.get("destino"):
            propuesta = html.Span([html.I(className="fas fa-arrow-right-arrow-left"),
                                   html.Span(p["destino"]["nombre"]), html.Strong(pct(p["e_hc_opt"]))],
                                  className="opt-pos__swap")
        else:
            propuesta = html.Span("Se mantiene", className="opt-muted")
        nota_universo = None
        if p.get("e_universo") is not None and p["e_hc"] is not None and abs(p["e_hc"] - p["e_universo"]) > 0.005:
            nota_universo = html.Small(f"Universo: {pct(p['e_universo'])}", className="opt-pos__diff",
                                       title="La elegibilidad del fichero difiere de la del universo de activos")
        filas.append(html.Tr([
            html.Td([html.Span(p["nombre"], className="opt-pos__name"), html.Code(p["isin"], className="opt-alt__isin")]),
            html.Td(FAMILIA_LABEL.get(p["fam"], "—") if p["cruza"] else "—", className="opt-nowrap"),
            html.Td(eur(p["valor"]), className="is-num"),
            html.Td(pct(p["peso"]) if p["valor"] else "—", className="is-num"),
            html.Td(html.Span([barra_mejora(p["e_hc"], p["e_hc_opt"], tamano="sm"),
                               html.Span(pct(p["e_hc"]), className="opt-pos__pct"), nota_universo],
                              className="opt-pos__eleg") if p["e_hc"] is not None else "—"),
            html.Td(eur(p["recortado"]), className="is-num"),
            html.Td(propuesta),
        ], className="is-swap" if p.get("destino") else None))
    pie = html.Tr([
        html.Td(html.Strong("Total cartera")), html.Td(),
        html.Td(html.Strong(eur(m["valor"])), className="is-num"), html.Td("100 %", className="is-num"),
        html.Td(html.Span([html.Strong(pct(m["elegibilidad"])), " → ", html.Strong(pct(m["elegibilidad_opt"]))])),
        html.Td(html.Strong(eur(m["recortado"])), className="is-num"),
        html.Td(f"+{eur(m['mejora_eur'])} tras optimizar" if m["n_sustituciones"] else ""),
    ], className="opt-table__total")
    tabla = html.Div(html.Table([
        html.Thead(html.Tr([html.Th("Activo"), html.Th("Tipo"), html.Th("Valor garantía", className="is-num"),
                            html.Th("Peso", className="is-num"), html.Th("Elegibilidad recortada"),
                            html.Th("Valor recortado", className="is-num"), html.Th("Propuesta")])),
        html.Tbody(filas),
        html.Tfoot(pie),
    ], className="opt-table opt-table--pos"), className="opt-table__scroll opt-card")
    return html.Div([html.Div(leyenda(), className="opt-table__legend"), tabla])


def criterios(a):
    m = a["metricas"]
    c = motor.criterios_texto()
    pesos = html.Div([
        html.Div([
            html.H5(f["familia"], className="opt-h5"),
            html.P(f"Requisito: {f['requisito']}", className="opt-note"),
            html.Table(html.Tbody([html.Tr([html.Td(e), html.Td(f"{p} %", className="is-num")]) for e, p in f["pesos"]]),
                       className="opt-table opt-table--mini"),
        ], className="opt-weights__col")
        for f in c["familias"]
    ], className="opt-weights")
    return html.Details([
        html.Summary([html.I(className="fas fa-scale-balanced"), "Criterios del optimizador"]),
        html.Div([
            html.Div([
                html.H5("Elegibilidad recortada de la cartera", className="opt-h5"),
                html.P(["Media de la ", html.Code("elegibilidad_hc"), " de cada activo ponderada por el valor de la "
                        "garantía. La elegibilidad_hc del universo ya descuenta los haircuts: elegibilidad − haircut "
                        "por volatilidad − haircut por divisa."]),
                html.Div("E = Σ (valor garantíaᵢ × elegibilidad_hcᵢ) / Σ valor garantíaᵢ", className="opt-formula"),
                html.Ul([
                    html.Li(["Actual: ", html.Strong(f"{eur(m['recortado'])} / {eur(m['valor'])} = {pct(m['elegibilidad'], 2)}")]),
                    html.Li(["Optimizada: ", html.Strong(f"{eur(m['recortado_opt'])} / {eur(m['valor'])} = "
                                                         f"{pct(m['elegibilidad_opt'], 2)}")]),
                ], className="opt-formula__list"),
                html.P("Cada sustitución vende la posición de origen y compra el mismo importe del activo propuesto: el "
                       "valor de la garantía no cambia y solo varía su elegibilidad recortada.", className="opt-note"),
            ], className="opt-rules__col"),
            html.Div([
                html.H5("Reglas de sustitución", className="opt-h5"),
                html.Ul([
                    html.Li("Mismo tipo de instrumento (renta variable, renta fija o fondos) y el requisito de su familia."),
                    html.Li(f"Similitud mínima del {num(c['umbral'], 0)} % sobre las características del activo de origen."),
                    html.Li(f"Mejora mínima de {num(c['mejora_minima'] * 100, 0)} pp de elegibilidad recortada."),
                    html.Li("No se proponen activos que ya estén en la cartera ni el mismo destino dos veces."),
                    html.Li(f"Hasta {c['max_alternativas']} alternativas por posición, ordenadas por "
                            "mejora × similitud²: prima la similitud para no alterar el perfil de riesgo."),
                    html.Li(f"Como máximo {c['max_sustituciones']} sustituciones por cartera: las que más valor "
                            "recortado aportan."),
                ], className="opt-rules"),
            ], className="opt-rules__col"),
        ], className="opt-rules__grid"),
        html.H5("Pesos de la similitud por familia", className="opt-h5"),
        pesos,
    ], className="opt-criteria")


def detalle(a):
    if a is None:
        return empty_state("Selecciona una cartera en el resumen para ver su análisis.", icon="fas fa-hand-pointer")
    m = a["metricas"]
    bloques = [comparativa(m), nota_ia(a["comentario"], a["avisos"])]
    if a["sustituciones"]:
        bloques.append(html.H3(f"Sustituciones propuestas ({m['n_sustituciones']} de máx. {motor.MAX_SUSTITUCIONES})",
                               className="section-title"))
        bloques.extend(tarjeta_sustitucion(s) for s in a["sustituciones"])
    bloques.append(html.H3("Composición de la cartera", className="section-title"))
    bloques.append(tabla_posiciones(a))
    bloques.append(criterios(a))
    return bloques
