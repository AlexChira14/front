"""Dossier de la solicitud en PDF para presentar a Comité."""
import datetime as dt

from src.services.admisiones import store
from src.services.admisiones import formato as f
from src.services.admisiones.pdf import PdfBuilder


def generar_dossier(sol: dict, usuario: str = "") -> bytes:
    s = sol["solicitud"]
    cli, eco, op = s["cliente"], s["economicos"], s["operacion"]
    m = store.metricas(sol)
    riesgos, legal, comite = sol.get("riesgos", {}), sol.get("legal", {}), sol.get("comite", {})

    doc = PdfBuilder(
        "Dossier de admisión · Propuesta a Comité",
        subtitle=f"Préstamos pignorados · Generado el {dt.datetime.now():%d/%m/%Y %H:%M}" + (f" por {usuario}" if usuario else ""),
        reference=sol["id"],
    )

    doc.paragraph(f"{cli.get('nombre') or 'Cliente sin nombre'}", size=16, bold=True)
    doc.paragraph(
        f"{op.get('producto')} por {f.eur(op.get('importe'))} a {op.get('plazo_meses') or '-'} meses. "
        f"Estado actual: {sol.get('estado')}.",
        size=10, rgb=(0.3, 0.3, 0.3),
    )

    doc.heading("1. Datos de la solicitud")
    doc.kv([
        ("Cliente", cli.get("nombre")), ("Documento", cli.get("documento")),
        ("Tipo de persona", cli.get("tipo_persona")), ("Residencia", cli.get("residencia")),
        ("Banquero", s.get("banquero")), ("Oficina", s.get("oficina")),
        ("Producto", op.get("producto")), ("Importe solicitado", f.eur(op.get("importe"))),
        ("Plazo", f"{op.get('plazo_meses') or '-'} meses"), ("Tipo de interés", f.pct(op.get("tipo_interes"), 2)),
        ("Finalidad", op.get("finalidad")), ("Detalle de la finalidad", op.get("detalle_finalidad")),
    ])

    doc.heading("2. Datos económicos")
    doc.kv([
        ("Ingresos anuales", f.eur(eco.get("ingresos_anuales"))),
        ("Patrimonio financiero", f.eur(eco.get("patrimonio_financiero"))),
        ("Endeudamiento actual", f.eur(eco.get("endeudamiento"))),
        ("Rating interno", eco.get("rating")),
    ])

    doc.heading("3. Garantías propuestas")
    garantias = [store.normalizar_garantia(g) for g in s.get("garantias", [])]
    if garantias:
        doc.table(
            ["Tipo", "Modalidad", "Identificador", "Valor mercado", "% pign.", "Haircut", "Valor ajustado"],
            [[g["tipo"], g["modalidad"], g["identificador"], f.eur(g["valor_mercado"]), f.pct(g["porcentaje"], 0),
              f.pct(g["haircut"], 0), f.eur(g["valor_ajustado"])] for g in garantias],
            widths=[0.17, 0.13, 0.18, 0.15, 0.1, 0.1, 0.17],
            align=["l", "l", "l", "r", "r", "r", "r"],
        )
    else:
        doc.paragraph("Sin garantías informadas.")
    doc.kv([
        ("Valor pignorado", f.eur(m["valor_pignorado"])), ("Valor ajustado por haircut", f.eur(m["valor_ajustado"])),
        ("LTV sobre valor pignorado", f.pct(m["ltv"])), ("LTV sobre valor ajustado", f.pct(m["ltv_ajustado"])),
    ])

    doc.heading("4. Análisis de Riesgos")
    if riesgos:
        doc.kv([
            ("Segmento", riesgos.get("segmento")), ("Tipo de operación", riesgos.get("tipo_operacion")),
            ("LTV propuesto", f.pct(riesgos.get("ltv_propuesto"))), ("Analista", riesgos.get("usuario")),
        ])
        for label, key in (("Análisis del cliente", "analisis_cliente"), ("Análisis de la garantía", "analisis_garantia"),
                           ("Conclusiones", "conclusiones")):
            doc.paragraph(label, size=8, rgb=(0.42, 0.42, 0.42))
            doc.paragraph(riesgos.get(key))
        doc.verdict("Dictamen de Riesgos", riesgos.get("dictamen"))
    else:
        doc.paragraph("Pendiente de análisis.")

    doc.heading("5. Revisión Legal")
    marcados = set(legal.get("checklist") or [])
    doc.checklist([(texto, clave in marcados) for clave, texto in store.CHECKLIST_LEGAL])
    doc.paragraph("Observaciones", size=8, rgb=(0.42, 0.42, 0.42))
    doc.paragraph(legal.get("observaciones") or "Sin observaciones.")
    doc.verdict("Dictamen de Legal", legal.get("dictamen"))

    if comite:
        doc.heading("6. Comité")
        doc.paragraph(comite.get("resumen_ejecutivo"))
        validadas = set(comite.get("validaciones") or [])
        doc.checklist([(texto, clave in validadas) for clave, texto in store.VALIDACIONES_COMITE])
        doc.kv([("Responsable", comite.get("responsable")), ("Fecha de comité", f.fecha(comite.get("fecha_comite")))])
        doc.verdict("Decisión del Comité", comite.get("dictamen"))

    doc.heading("Trazabilidad")
    doc.table(
        ["Fecha", "Fase", "Usuario", "Acción"],
        [[f.fecha_hora(h["fecha"]), store.FASE_LABELS.get(h["fase"], h["fase"]), h["usuario"], h["accion"]]
         for h in sol.get("historial", [])],
        widths=[0.18, 0.14, 0.2, 0.48],
    )

    return doc.build(footer=f"{sol['id']} · Documento confidencial para uso interno del Comité")
