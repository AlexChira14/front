"""Asistente de la herramienta basado en reglas (expresiones regulares).

No llama a ningún modelo de lenguaje: cada intención es una regex sobre el texto
normalizado (minúsculas y sin tildes) y una función que construye la respuesta.
Algunas respuestas consultan el estado real de las solicitudes de admisión.

Respuesta: {"text": str (markdown sencillo), "links": [[etiqueta, href], ...]}
"""
import re
import unicodedata

from src.services.admisiones import formato as f
from src.services.admisiones import store

SUGERENCIAS = [
    "¿Qué pasos tiene la admisión?",
    "¿Cuántas solicitudes hay pendientes de riesgos?",
    "Resumen del pipeline",
    "¿Qué es el LTV?",
    "¿Cómo creo una nueva solicitud?",
]

_ESTADO_POR_PALABRA = [
    (r"riesgo", store.ESTADO_RIESGOS),
    (r"legal|juridic", store.ESTADO_LEGAL),
    (r"comite", store.ESTADO_COMITE),
    (r"formaliz|firma", store.ESTADO_FORMALIZACION),
    (r"borrador", store.ESTADO_BORRADOR),
]

_SECCIONES = [
    (r"contrato", "Contratos", "/gestion/contratos", "Consulta y edita contratos, intervinientes, garantías, avisos y documentos."),
    (r"cliente", "Clientes", "/gestion/clientes", "Ficha de clientes: identificación, datos económicos y contratos vinculados."),
    (r"colateral|cartera|valores", "Colaterales", "/gestion/colaterales", "Carteras y activos pignorables con su valoración."),
    (r"simula", "Simulador", "/simulador", "Simula carteras de garantías y su capacidad de financiación."),
    (r"informe|report|cuadro de mando|dashboard", "Informes", "/informes", "Cuadros de mando de riesgos, finanzas y alertas."),
]


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").strip()


def _resp(text, links=None):
    return {"text": text, "links": links or []}


def _link_sol(sol):
    return [sol["id"], f"/admisiones/solicitud?id={sol['id']}"]


def _linea_sol(sol):
    m = store.metricas(sol)
    return (f"- **{sol['id']}** · {sol['solicitud']['cliente'].get('nombre') or 'sin nombre'} · "
            f"{f.eur_compacto(m['importe'])} · {sol['estado']}")


# --------------------------------------------------------------------------
# Intenciones
# --------------------------------------------------------------------------

def _estado_solicitud(match, _texto):
    sol_id = match.group(0).upper()
    sol = store.obtener(sol_id)
    if not sol:
        return _resp(f"No encuentro la solicitud **{sol_id}**. Revisa el identificador en el inventario.",
                     [["Ver inventario", "/admisiones"]])
    m = store.metricas(sol)
    ultimo = sol["historial"][-1] if sol.get("historial") else {}
    return _resp(
        f"**{sol['id']}** · {sol['solicitud']['cliente'].get('nombre') or 'sin nombre'}\n\n"
        f"- Estado: **{sol['estado']}** desde hace {store.dias_en_estado(sol)} días\n"
        f"- Importe: {f.eur(m['importe'])} · LTV {f.pct(m['ltv'])}\n"
        f"- Último movimiento: {ultimo.get('accion', '—')} ({f.fecha_hora(ultimo.get('fecha'))}, {ultimo.get('usuario', '—')})",
        [_link_sol(sol)],
    )


def _pendientes(match, texto):
    for patron, estado in _ESTADO_POR_PALABRA:
        if re.search(patron, texto):
            grupo = [s for s in store.listar() if s["estado"] == estado]
            if not grupo:
                return _resp(f"No hay solicitudes en estado **{estado}**.")
            importe = sum(store.metricas(s)["importe"] for s in grupo)
            lineas = "\n".join(_linea_sol(s) for s in grupo[:5])
            return _resp(f"Hay **{len(grupo)}** solicitud(es) en **{estado}** por {f.eur_compacto(importe)}:\n\n{lineas}",
                         [_link_sol(s) for s in grupo[:3]] + [["Ver inventario", "/admisiones"]])
    return _resumen(match, texto)


def _resumen(_match, _texto):
    solicitudes = store.listar()
    lineas = []
    for estado in store.ESTADOS:
        grupo = [s for s in solicitudes if s["estado"] == estado]
        if grupo:
            importe = sum(store.metricas(s)["importe"] for s in grupo)
            lineas.append(f"- {estado}: **{len(grupo)}** ({f.eur_compacto(importe)})")
    return _resp("Situación actual de las solicitudes:\n\n" + "\n".join(lineas), [["Abrir inventario", "/admisiones"]])


def _buscar_cliente(match, _texto):
    nombre = match.group("nombre").strip(" ?¿.")
    if len(nombre) < 3:
        return None
    hallados = [s for s in store.listar() if nombre in normalizar(s["solicitud"]["cliente"].get("nombre"))]
    if not hallados:
        return None
    return _resp("Estas son las solicitudes que encuentro:\n\n" + "\n".join(_linea_sol(s) for s in hallados[:5]),
                 [_link_sol(s) for s in hallados[:3]])


def _denegadas(_m, _t):
    grupo = [s for s in store.listar() if s["estado"] == store.ESTADO_DENEGADA]
    if not grupo:
        return _resp("No hay solicitudes denegadas.")
    return _resp(f"Hay **{len(grupo)}** solicitud(es) denegada(s):\n\n" + "\n".join(_linea_sol(s) for s in grupo[:5]),
                 [_link_sol(s) for s in grupo[:3]])


def _formalizadas(_m, _t):
    grupo = [s for s in store.listar() if s["estado"] == store.ESTADO_FORMALIZADA]
    importe = sum(store.metricas(s)["importe"] for s in grupo)
    return _resp(f"Se han formalizado **{len(grupo)}** operaciones por {f.eur_compacto(importe)}. "
                 "Al formalizar, el contrato se da de alta en Gestión › Contratos y el cliente queda vinculado como titular.",
                 [["Ir a Contratos", "/gestion/contratos"]] + [_link_sol(s) for s in grupo[:2]])


def _secciones(match, texto):
    for patron, nombre, href, descripcion in _SECCIONES:
        if re.search(patron, texto):
            return _resp(f"**{nombre}**: {descripcion}", [[f"Ir a {nombre}", href]])
    return None


_FIJAS = {
    "saludo": "¡Hola! Soy el asistente de SGR. Puedo explicarte el workflow de admisión, consultar el estado "
              "de una solicitud (por ejemplo *SOL-2026-0003*) o llevarte a cualquier sección.",
    "gracias": "¡A ti! Si necesitas algo más, aquí estoy.",
    "adios": "¡Hasta luego!",
    "ayuda": "Puedo ayudarte con:\n\n- Estado de una solicitud: escribe su ID (*SOL-2026-0005*) o el nombre del cliente\n"
             "- Colas de trabajo: *¿cuántas hay pendientes de legal?*\n- Resumen del pipeline\n"
             "- Conceptos: LTV, haircut, pignoración, modalidades de garantía\n- Cómo crear una solicitud o descargar el dossier",
    "fases": "El workflow de admisión tiene cinco fases:\n\n1. **Solicitud**: el banquero informa cliente, datos económicos, "
             "finalidad y garantías.\n2. **Riesgos**: análisis del cliente y de la garantía, LTV propuesto, conclusiones y OK/KO.\n"
             "3. **Legal**: checklist legal, observaciones, OK/KO y dossier PDF para Comité.\n"
             "4. **Comité**: resumen ejecutivo, validaciones, responsable y decisión.\n"
             "5. **Formalización**: firma y alta automática en Contratos y Clientes.\n\nCada paso queda registrado en el historial.",
    "nueva": "Para crear una solicitud ve a **Solicitudes y admisiones** y pulsa *Nueva solicitud*. Rellena cliente, "
             "datos económicos y operación, añade las garantías y pulsa *Enviar a Riesgos*.",
    "ltv": "El **LTV** (*loan to value*) es el importe del préstamo dividido entre el valor de la garantía pignorada. "
           f"La política admite un máximo del **{f.pct(store.LTV_MAXIMO_POLITICA, 0)}**. También mostramos el LTV sobre el valor "
           "ajustado por haircut, que es más conservador.",
    "haircut": "El **haircut** es el descuento que se aplica al valor de mercado de un activo para cubrir su volatilidad. "
               "Valores por defecto: " + ", ".join(f"{k} {f.pct(v, 0)}" for k, v in store.HAIRCUT_DEFECTO.items()) + ".",
    "pignoracion": "Un **préstamo pignorado** (o Lombard) está garantizado con una prenda sobre activos financieros del "
                   "cliente: carteras de valores, fondos, renta fija o depósitos. Si la garantía pierde valor puede exigirse "
                   "aportar más colateral (*margin call*).",
    "modalidad": "Las garantías se pueden aportar de dos formas:\n\n- **% de cartera**: se pignora un porcentaje del valor "
                 "de una cartera o cuenta.\n- **Individual**: se pignora un instrumento concreto (ISIN), con nº de títulos y precio.",
    "dossier": "El **dossier para Comité** se descarga en PDF desde la ficha de la solicitud (botón *Dossier PDF*) o "
               "desde las pestañas de Legal y Comité. Incluye solicitud, garantías, dictámenes y trazabilidad.",
    "historial": "Cada solicitud tiene una pestaña **Historial** con todos los cambios de estado, dictámenes, descargas y "
                 "comentarios, con fecha y usuario.",
    "notaria": "Tras formalizar, la pestaña **Formalización** permite descargar la **póliza de prenda** en PDF. En ella el "
               "cliente constituye prenda sobre las garantías a favor del banco, con los activos en el Anexo I y los "
               "umbrales de LTV en el Anexo II. Banco y cliente la firman ante notario. Es un modelo que deben revisar "
               "Asesoría Jurídica y el notario.",
}

# (regex sobre texto normalizado, manejador o clave de respuesta fija). El orden importa.
_REGLAS = [
    (r"sol-\d{4}-\d{4}", _estado_solicitud),
    (r"\b(denegad|rechazad)\w*", _denegadas),
    (r"\bformalizad[ao]s\b", _formalizadas),
    (r"\b(cuant[ao]s?|pendientes?|cola|bandeja|esperando)\b.*\b(riesgo|legal|juridic|comite|formaliz|firma|borrador)", _pendientes),
    (r"\b(riesgo|legal|comite|formaliz)\w*\b.*\b(pendientes?|cola)\b", _pendientes),
    (r"\b(resumen|pipeline|situacion|como vamos|cuantas solicitudes|total de solicitudes)\b", _resumen),
    (r"\b(crear|nueva|alta|abrir|registrar|dar de alta)\b.*\b(solicitud|operacion|prestamo)", "nueva"),
    (r"\b(fases?|pasos?|workflow|flujo|circuito|etapas?)\b|proceso de admision", "fases"),
    (r"\bltv\b|loan to value", "ltv"),
    (r"notari|poliza de prenda|contrato de prenda|escritura|ante notario|firma ante", "notaria"),
    (r"haircut|aforo|descuento", "haircut"),
    (r"porcentaje|individual|modalidad", "modalidad"),
    (r"pignor|prenda|lombard", "pignoracion"),
    (r"\bpdf\b|dossier|documento para comite", "dossier"),
    (r"historial|trazab|auditoria", "historial"),
    (r"(solicitud|estado|expediente|operacion)\w* (de|del|para) (?P<nombre>[a-z ]{3,})", _buscar_cliente),
    (r"\b(contratos?|clientes?|colaterales?|carteras?|simulador|simular|informes?|reports?|dashboard)\b", _secciones),
    (r"\b(ayuda|que puedes hacer|que sabes|opciones|help)\b", "ayuda"),
    (r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|hi)\b", "saludo"),
    (r"\bgracias\b", "gracias"),
    (r"\b(adios|hasta luego|chao|bye)\b", "adios"),
]


def responder(mensaje: str) -> dict:
    texto = normalizar(mensaje)
    if not texto:
        return _resp("Escribe tu pregunta y te ayudo.")
    for patron, accion in _REGLAS:
        match = re.search(patron, texto)
        if not match:
            continue
        if isinstance(accion, str):
            links = [["Solicitudes y admisiones", "/admisiones"]] if accion in ("nueva", "fases", "dossier", "historial", "notaria") else []
            return _resp(_FIJAS[accion], links)
        try:
            respuesta = accion(match, texto)
        except Exception:
            respuesta = _resp("No he podido consultar los datos ahora mismo. Inténtalo de nuevo en unos segundos.")
        if respuesta:
            return respuesta
    return _resp("No te he entendido del todo. Prueba con alguna de estas preguntas o escribe *ayuda*.")
