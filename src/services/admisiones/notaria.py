"""Póliza de prenda sobre activos financieros, para firmar ante notario tras la formalización.

El cliente (pignorante) constituye prenda a favor del banco sobre las garantías aprobadas
en la solicitud. El documento se genera como modelo a partir del expediente y debe ser
revisado por Asesoría Jurídica y por el notario autorizante antes de la firma.

Los datos de la entidad se configuran con variables de entorno:
ADMISIONES_ENTIDAD, ADMISIONES_ENTIDAD_NIF y ADMISIONES_ENTIDAD_DOMICILIO.
"""
import datetime as dt
import os

from src.services.admisiones import formato as f
from src.services.admisiones import store
from src.services.admisiones.pdf import PdfBuilder

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
ORDINALES = ["PRIMERA", "SEGUNDA", "TERCERA", "CUARTA", "QUINTA", "SEXTA", "SÉPTIMA", "OCTAVA",
             "NOVENA", "DÉCIMA", "UNDÉCIMA", "DUODÉCIMA", "DECIMOTERCERA", "DECIMOCUARTA"]
PENDIENTE = "[pendiente de completar]"

_UNIDADES = ["", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
             "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve",
             "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis",
             "veintisiete", "veintiocho", "veintinueve"]
_DECENAS = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
_CENTENAS = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos",
             "setecientos", "ochocientos", "novecientos"]


def _hasta_999(n: int) -> str:
    if n == 0:
        return ""
    if n == 100:
        return "cien"
    centenas, resto = divmod(n, 100)
    partes = [_CENTENAS[centenas]] if centenas else []
    if resto < 30:
        partes.append(_UNIDADES[resto])
    else:
        decenas, unidades = divmod(resto, 10)
        partes.append(_DECENAS[decenas] + (f" y {_UNIDADES[unidades]}" if unidades else ""))
    return " ".join(p for p in partes if p)


def _apocopar(texto: str) -> str:
    """"uno" delante de un sustantivo: veintiuno mil -> veintiún mil, uno millones -> un millones."""
    if texto.endswith("veintiuno"):
        return texto[:-9] + "veintiún"
    if texto.endswith("uno"):
        return texto[:-3] + "un"
    return texto


def numero_a_letras(n: int) -> str:
    """Entero en letras, en español: 1500000 -> "un millón quinientos mil"."""
    n = int(n)
    if n == 0:
        return "cero"
    millones, resto = divmod(n, 1_000_000)
    miles, unidades = divmod(resto, 1000)
    partes = []
    if millones:
        partes.append("un millón" if millones == 1 else f"{_apocopar(numero_a_letras(millones))} millones")
    if miles:
        partes.append("mil" if miles == 1 else f"{_apocopar(_hasta_999(miles))} mil")
    if unidades:
        partes.append(_hasta_999(unidades))
    return " ".join(partes)


def importe_en_letras(importe) -> str:
    """1500000 -> "UN MILLÓN QUINIENTOS MIL EUROS (1.500.000,00 €)"."""
    importe = round(store.to_float(importe), 2)
    euros, centimos = int(importe), int(round((importe - int(importe)) * 100))
    # "un millón de euros", "cuatro millones de euros"; pero "un millón quinientos mil euros"
    de = " de" if euros and euros % 1_000_000 == 0 else ""
    letras = f"{_apocopar(numero_a_letras(euros))}{de} euros"
    if centimos:
        letras += f" con {numero_a_letras(centimos)} céntimos"
    return f"{letras.upper()} ({f.num(importe, 2)} €)"


def fecha_larga(value) -> str:
    try:
        d = dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return PENDIENTE
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def _o(value, alternativa=PENDIENTE):
    return value if value not in (None, "") else alternativa


def _entidad():
    return {
        "nombre": os.getenv("ADMISIONES_ENTIDAD", "[DENOMINACIÓN DE LA ENTIDAD], S.A."),
        "nif": os.getenv("ADMISIONES_ENTIDAD_NIF", "[NIF de la entidad]"),
        "domicilio": os.getenv("ADMISIONES_ENTIDAD_DOMICILIO", "[domicilio social de la entidad]"),
    }


def generar_documento_notarial(sol: dict) -> bytes:
    s = sol["solicitud"]
    cli, op = s["cliente"], s["operacion"]
    fm, comite = sol.get("formalizacion", {}), sol.get("comite", {})
    m = store.metricas(sol)
    cond = store.condiciones_garantia(sol)
    banco = _entidad()

    juridica = cli.get("tipo_persona") == "Jurídica"
    localidad = _o(fm.get("localidad") or store.localidad_oficina(sol))
    notario = _o(fm.get("notario"))
    apoderado = _o(fm.get("apoderado_banco"))
    numero = _o(fm.get("numero_contrato"))
    firma = fm.get("fecha_firma")
    plazo = int(store.to_float(op.get("plazo_meses"), 0))
    try:
        vencimiento = store.sumar_meses(dt.date.fromisoformat(str(firma)[:10]), plazo) if plazo else None
    except (TypeError, ValueError):
        vencimiento = None
    garantias = [store.normalizar_garantia(g) for g in s.get("garantias", [])]

    doc = PdfBuilder(
        "Póliza de prenda sobre activos financieros",
        subtitle=f"Contrato {numero} · {banco['nombre']}",
        reference=sol["id"],
        brand=False,
    )

    doc.note_box(
        f"Modelo generado automáticamente a partir del expediente {sol['id']} el {dt.datetime.now():%d/%m/%Y %H:%M}. "
        "Debe ser revisado por Asesoría Jurídica y adaptado por el notario autorizante antes de su firma. "
        "Los campos entre corchetes deben completarse."
    )
    doc.spacer(4)
    doc.center("PÓLIZA DE PRENDA SOBRE ACTIVOS FINANCIEROS", 14)
    doc.center(f"EN GARANTÍA DE {str(op.get('producto') or 'OPERACIÓN DE FINANCIACIÓN').upper()} Nº {numero}", 10.5)
    doc.spacer(6)
    doc.paragraph(f"En {localidad}, a {fecha_larga(firma)}.", justify=True)

    # ------------------------------------------------------------ comparecencia
    doc.center("COMPARECEN", 11)
    doc.paragraph(
        f"Con la intervención de {notario}, Notario con residencia en {localidad}, que da fe de la identidad de "
        "los comparecientes, de su capacidad y de la legitimidad de sus firmas:", justify=True)
    doc.paragraph(
        f"DE UNA PARTE, {apoderado}, mayor de edad, en nombre y representación de {banco['nombre']}, con NIF "
        f"{banco['nif']} y domicilio social en {banco['domicilio']} (en adelante, «el Banco»), en su condición de "
        "apoderado/a con facultades suficientes para este acto, según acredita.", justify=True)
    if juridica:
        doc.paragraph(
            f"DE OTRA PARTE, {_o(cli.get('nombre'))}, con NIF {_o(cli.get('documento'))} (en adelante, «el Pignorante»), "
            f"representada en este acto por {_o(fm.get('representante'))}, en su condición de "
            f"{_o(fm.get('cargo_representante'), '[cargo]')}, con facultades suficientes según acredita.", justify=True)
    else:
        doc.paragraph(
            f"DE OTRA PARTE, {_o(cli.get('nombre'))}, mayor de edad, con NIF/NIE {_o(cli.get('documento'))} y residencia "
            f"en {_o(cli.get('residencia'))} (en adelante, «el Pignorante»), que interviene en su propio nombre y derecho.",
            justify=True)
    doc.paragraph(
        "Ambas partes se reconocen capacidad legal suficiente para otorgar la presente póliza y, a tal efecto,",
        justify=True)

    # ------------------------------------------------------------ exponen
    doc.center("EXPONEN", 11)
    exponen = [
        f"Que el Banco y el Pignorante han suscrito el contrato de {str(op.get('producto') or '').lower()} número "
        f"{numero} (en adelante, «el Contrato de Financiación»), por un importe de {importe_en_letras(op.get('importe'))}, "
        f"con un plazo de {plazo or PENDIENTE} meses"
        + (f" y vencimiento el {fecha_larga(vencimiento.isoformat())}" if vencimiento else "") + ".",
        f"Que la operación fue aprobada por {_o(comite.get('responsable'))} en sesión de "
        f"{fecha_larga(comite.get('fecha_comite'))}, condicionada a la constitución de la presente garantía y a una "
        f"relación entre la deuda y el valor de la garantía (LTV) no superior al {f.pct(cond['ltv_maximo'])}.",
        "Que el Pignorante es pleno titular de los activos financieros relacionados en el Anexo I (en adelante, "
        "«los Activos Pignorados»), que se encuentran libres de cargas, gravámenes y derechos de terceros.",
        "Que, en garantía del íntegro y puntual cumplimiento de las obligaciones derivadas del Contrato de "
        "Financiación, las partes acuerdan constituir prenda sobre los Activos Pignorados con arreglo a las siguientes",
    ]
    for numeral, texto in zip(["I", "II", "III", "IV"], exponen):
        doc.paragraph(f"{numeral}. {texto}", justify=True)

    # ------------------------------------------------------------ estipulaciones
    doc.center("ESTIPULACIONES", 11)
    clausulas = [
        ("Constitución de la prenda",
         "El Pignorante constituye a favor del Banco, que acepta, derecho real de prenda de primer rango sobre los "
         "Activos Pignorados descritos en el Anexo I, en garantía del pago del principal, intereses ordinarios y de "
         "demora, comisiones, gastos y costas derivados del Contrato de Financiación. La presente garantía tiene la "
         "consideración de acuerdo de garantía financiera pignoraticia a los efectos del Real Decreto-ley 5/2005, de "
         "11 de marzo, y se rige supletoriamente por los artículos 1.857 y siguientes del Código Civil."),
        ("Extensión de la prenda",
         "La prenda se extiende a los frutos, rendimientos, dividendos, cupones, primas y derechos de suscripción de "
         "los Activos Pignorados, así como a los valores, participaciones o saldos que los sustituyan por canje, "
         "conversión, amortización, reembolso o reinversión, que quedarán igualmente afectos a la garantía."),
        ("Valoración y cobertura",
         f"El Banco valorará los Activos Pignorados diariamente a precios de mercado, aplicando los recortes de "
         f"valoración (haircuts) indicados en el Anexo I. A la fecha de firma, el valor pignorado asciende a "
         f"{f.eur(m['valor_pignorado'], 2)} y el valor ajustado por recortes a {f.eur(m['valor_ajustado'], 2)}. "
         f"El Pignorante se obliga a mantener durante toda la vida de la operación un LTV no superior al "
         f"{f.pct(cond['ltv_maximo'])}."),
        ("Reposición de garantías",
         f"Si el LTV superase el {f.pct(cond['ltv_reposicion'])}, el Banco lo comunicará al Pignorante, que dispondrá "
         f"de {cond['dias_reposicion']} días hábiles para restablecer el LTV máximo pactado mediante la aportación de "
         "nuevos activos aceptados por el Banco, la entrega de efectivo o la amortización parcial del Contrato de "
         "Financiación."),
        ("Ejecución de la garantía",
         f"Si el LTV alcanzase el {f.pct(cond['ltv_ejecucion'])}, si no se atendiese la reposición en el plazo "
         "indicado o si se produjese cualquier incumplimiento del Contrato de Financiación, el Banco podrá ejecutar "
         "la prenda sin necesidad de requerimiento judicial, mediante la venta de los valores en el mercado en que "
         "coticen, el reembolso de las participaciones o la compensación de los saldos, aplicando el importe "
         "obtenido a la deuda vencida. El sobrante, si lo hubiera, se abonará al Pignorante."),
        ("Indisponibilidad y notificación al depositario",
         "Los Activos Pignorados quedarán bloqueados en sus cuentas desde la firma de esta póliza. El Pignorante "
         "autoriza al Banco a notificar la prenda a las entidades depositarias y gestoras, que la anotarán en sus "
         "registros. Cualquier sustitución de activos requerirá el consentimiento previo y por escrito del Banco."),
        ("Derechos políticos y económicos",
         "Mientras no concurra un supuesto de ejecución, el Pignorante conservará los derechos políticos inherentes "
         "a los valores. Los rendimientos económicos se abonarán en las cuentas pignoradas y quedarán afectos a la "
         "garantía."),
        ("Declaraciones del Pignorante",
         "El Pignorante declara que es pleno titular de los Activos Pignorados, que tiene capacidad para disponer de "
         "ellos, que no pesa sobre ellos carga ni limitación alguna y que conoce que su valor puede disminuir por la "
         "evolución de los mercados, lo que puede dar lugar a la reposición o ejecución previstas en esta póliza."),
        ("Duración y cancelación",
         "La prenda permanecerá vigente hasta el total cumplimiento de las obligaciones garantizadas. Satisfechas "
         "éstas, el Banco emitirá carta de cancelación y ordenará el levantamiento del bloqueo de los Activos "
         "Pignorados."),
        ("Gastos e impuestos",
         "Serán a cargo del Pignorante los gastos, aranceles notariales e impuestos que se devenguen por el "
         "otorgamiento, la modificación o la cancelación de la presente póliza."),
        ("Protección de datos",
         "Los datos personales de los intervinientes serán tratados por el Banco para la gestión de la presente "
         "garantía conforme al Reglamento (UE) 2016/679 y a la Ley Orgánica 3/2018, de Protección de Datos "
         "Personales y garantía de los derechos digitales."),
        ("Ley aplicable y jurisdicción",
         f"La presente póliza se rige por la legislación española. Para cualquier controversia, las partes se someten "
         f"a los juzgados y tribunales de {localidad}, sin perjuicio de los fueros que resulten imperativos."),
    ]
    for ordinal, (titulo, texto) in zip(ORDINALES, clausulas):
        doc.clause(f"{ordinal}.— {titulo}.", texto)

    doc.paragraph(
        "Y en prueba de conformidad, las partes firman la presente póliza en tantos ejemplares como partes "
        "intervienen, en el lugar y fecha indicados en el encabezamiento, con la intervención del Notario.",
        justify=True)
    doc.paragraph("Número de protocolo / libro registro: ______________________", rgb=(0.42, 0.42, 0.42))
    doc.spacer(10)
    pignorante = (_o(fm.get("representante")) + f" · p.p. {_o(cli.get('nombre'))}") if juridica else _o(cli.get("nombre"))
    doc.signatures([
        ("El Banco", apoderado, banco["nombre"]),
        ("El Pignorante", pignorante, f"NIF {_o(cli.get('documento'))}"),
        ("El Notario", notario, f"Notario de {localidad}"),
    ])

    # ------------------------------------------------------------ anexos
    doc.heading("Anexo I · Relación de activos pignorados")
    filas = []
    for n, g in enumerate(garantias, start=1):
        cantidad = (f"{f.num(g['titulos'])} tít." if g["modalidad"] == "Individual" else f"{f.pct(g['porcentaje'], 0)} cartera")
        filas.append([str(n), g["tipo"], g["identificador"], g["descripcion"], cantidad,
                      f.eur(g["valor_mercado"]), f.pct(g["haircut"], 0), f.eur(g["valor_pignorado"])])
    filas.append(["", "", "", "TOTAL", "", f.eur(sum(g["valor_mercado"] for g in garantias)), "",
                  f.eur(m["valor_pignorado"])])
    doc.table(["Nº", "Tipo", "Cuenta / ISIN", "Descripción", "Cantidad", "Valor mercado", "Haircut", "Valor pignorado"],
              filas, widths=[0.05, 0.14, 0.15, 0.22, 0.1, 0.13, 0.08, 0.13],
              align=["l", "l", "l", "l", "r", "r", "r", "r"])
    doc.paragraph("Modalidad «% de cartera»: se pignora el porcentaje indicado del valor de la cartera o cuenta. "
                  "Modalidad individual: se pignoran los títulos indicados del instrumento.", size=8,
                  rgb=(0.42, 0.42, 0.42))

    doc.heading("Anexo II · Condiciones de la operación y de la garantía")
    doc.kv([
        ("Número de contrato", numero), ("Producto", op.get("producto")),
        ("Importe", f.eur(op.get("importe"), 2)), ("Divisa", op.get("divisa")),
        ("Plazo", f"{plazo} meses" if plazo else PENDIENTE),
        ("Vencimiento", f.fecha(vencimiento.isoformat()) if vencimiento else PENDIENTE),
        ("Tipo de interés inicial", f.pct(op.get("tipo_interes"), 2)), ("Finalidad", op.get("finalidad")),
        ("LTV máximo", f.pct(cond["ltv_maximo"])), ("LTV de reposición", f.pct(cond["ltv_reposicion"])),
        ("LTV de ejecución", f.pct(cond["ltv_ejecucion"])),
        ("Plazo de reposición", f"{cond['dias_reposicion']} días hábiles"),
        ("Valor pignorado a la firma", f.eur(m["valor_pignorado"], 2)),
        ("Valor ajustado a la firma", f.eur(m["valor_ajustado"], 2)),
    ])

    return doc.build(footer=f"Póliza de prenda · contrato {numero} · {sol['id']}")
