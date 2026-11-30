"""Generador de PDF mínimo, sin dependencias externas.

Produce documentos A4 con las fuentes estándar Helvetica / Helvetica-Bold (WinAnsi),
suficientes para el dossier de comité: títulos, párrafos con ajuste de línea,
pares etiqueta/valor, tablas sencillas y checklists. Gestiona saltos de página,
cabecera con la marca y pie con numeración.
"""
from __future__ import annotations

import unicodedata

PAGE_W, PAGE_H = 595.28, 841.89
MARGIN_X = 50
TOP = PAGE_H - 92
BOTTOM = 60

BRAND = (0.992, 0.318, 0.031)  # #FD5108
INK = (0.10, 0.10, 0.10)
GREY = (0.42, 0.42, 0.42)
LINE = (0.88, 0.86, 0.84)
SOFT = (1.0, 0.94, 0.91)

_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
         556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
         1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
         667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
         333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
         556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
_HELV_B = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278,
           556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
           975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
           667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
           333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
           611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584]

# Caracteres fuera de WinAnsi (cp1252) que se sustituyen; rayas, comillas latinas, ª/º y € sí existen en la fuente
_REPLACE = {"→": "->", "←": "<-", "✓": "x"}

# Anchos de Helvetica (regular, negrita) para caracteres WinAnsi fuera de ASCII
_ANCHOS_ESPECIALES = {"—": (1000, 1000), "–": (556, 556), "«": (556, 556), "»": (556, 556), "ª": (370, 370),
                      "º": (365, 365), "€": (556, 556), "·": (278, 278), "“": (333, 500), "”": (333, 500),
                      "’": (222, 278)}


def _clean(text) -> str:
    text = "" if text is None else str(text)
    for src, dst in _REPLACE.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", errors="replace").decode("cp1252")


def text_width(text: str, size: float, bold=False) -> float:
    table = _HELV_B if bold else _HELV
    total = 0
    for ch in text:
        if ch in _ANCHOS_ESPECIALES:
            total += _ANCHOS_ESPECIALES[ch][1 if bold else 0]
            continue
        code = ord(ch)
        if not 32 <= code <= 126:
            base = unicodedata.normalize("NFD", ch)[0]
            code = ord(base) if 32 <= ord(base) <= 126 else ord("n")
        total += table[code - 32]
    return total * size / 1000


def _escape(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def wrap(text, size, width, bold=False) -> list:
    lines = []
    for paragraph in _clean(text).split("\n"):
        words, current = paragraph.split(" "), ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if text_width(candidate, size, bold) <= width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


class PdfBuilder:
    def __init__(self, title: str, subtitle: str = "", reference: str = "", brand: bool = True):
        # brand=False: cabecera neutra, para documentos que pertenecen al banco y no a la herramienta
        self.brand = brand
        self.accent = BRAND if brand else INK
        self.title, self.subtitle, self.reference = _clean(title), _clean(subtitle), _clean(reference)
        self.pages: list[list[bytes]] = []
        self.y = TOP
        self._new_page()

    # ---------------------------------------------------------------- primitivas
    @property
    def _ops(self):
        return self.pages[-1]

    def _color(self, rgb, stroke=False):
        self._ops.append(f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} {'RG' if stroke else 'rg'}".encode())

    def _text(self, x, y, text, size=9.5, bold=False, rgb=INK, word_spacing=0.0):
        self._color(rgb)
        font = "F2" if bold else "F1"
        self._ops.append(b"BT /" + font.encode() + f" {size} Tf {word_spacing:.3f} Tw 1 0 0 1 {x:.2f} {y:.2f} Tm (".encode()
                         + _escape(_clean(text)) + b") Tj ET")

    def _rect(self, x, y, w, h, rgb):
        self._color(rgb)
        self._ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re f".encode())

    def _line(self, x1, y1, x2, y2, rgb=LINE, width=0.6):
        self._color(rgb, stroke=True)
        self._ops.append(f"{width} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S".encode())

    def _marks(self, x, y, scale=1.0):
        """Los dos trazos inclinados de la identidad visual."""
        self._color(BRAND)
        w, h, skew = 34 * scale, 6 * scale, 5 * scale
        for dx, dy in ((0, 0), (w - 2 * scale, h)):
            x0, y0 = x + dx, y + dy
            self._ops.append(
                f"{x0:.2f} {y0:.2f} m {x0 + w:.2f} {y0:.2f} l {x0 + w + skew:.2f} {y0 + h:.2f} l "
                f"{x0 + skew:.2f} {y0 + h:.2f} l h f".encode()
            )

    def _new_page(self):
        self.pages.append([])
        x_title = MARGIN_X + 66 if self.brand else MARGIN_X
        if self.brand:
            self._marks(MARGIN_X, PAGE_H - 46, 0.8)
        self._text(x_title, PAGE_H - 44, self.title, 11, bold=True)
        if self.reference:
            self._text(PAGE_W - MARGIN_X - text_width(self.reference, 9, True), PAGE_H - 44, self.reference, 9, True, GREY)
        if self.subtitle:
            self._text(x_title, PAGE_H - 58, self.subtitle, 8.5, rgb=GREY)
        self._line(MARGIN_X, PAGE_H - 70, PAGE_W - MARGIN_X, PAGE_H - 70, self.accent, 1.2 if self.brand else 0.8)
        self.y = TOP

    def ensure(self, height):
        if self.y - height < BOTTOM:
            self._new_page()

    # ---------------------------------------------------------------- bloques
    @property
    def content_width(self):
        return PAGE_W - 2 * MARGIN_X

    def spacer(self, h=8):
        self.y -= h

    def heading(self, text):
        self.ensure(40)
        self.y -= 10
        self._rect(MARGIN_X, self.y - 3, 3, 14, self.accent)
        self._text(MARGIN_X + 10, self.y, text, 12, bold=True)
        self.y -= 18

    def paragraph(self, text, size=9.5, rgb=INK, bold=False, indent=0, justify=False, leading=3.5):
        width = self.content_width - indent
        for paragraph in _clean(text or "-").split("\n"):
            lines = wrap(paragraph, size, width, bold)
            for i, line in enumerate(lines):
                self.ensure(size + 4)
                spacing = 0.0
                espacios = line.count(" ")
                if justify and i < len(lines) - 1 and espacios:
                    spacing = (width - text_width(line, size, bold)) / espacios
                self._text(MARGIN_X + indent, self.y, line, size, bold, rgb, spacing)
                self.y -= size + leading
        self.y -= 3

    def center(self, text, size=12, bold=True, rgb=INK):
        for line in wrap(text, size, self.content_width, bold):
            self.ensure(size + 6)
            self._text(MARGIN_X + (self.content_width - text_width(line, size, bold)) / 2, self.y, line, size, bold, rgb)
            self.y -= size + 5
        self.y -= 2

    def clause(self, title, text, size=9.5):
        """Cláusula de contrato: título en negrita y texto justificado."""
        self.ensure(size * 4)
        self.y -= 4
        self.paragraph(title, size=size, bold=True)
        self.y += 1
        self.paragraph(text, size=size, justify=True)

    def note_box(self, text, size=8.5):
        lines = wrap(text, size, self.content_width - 20)
        h = len(lines) * (size + 3) + 14
        self.ensure(h + 6)
        self._rect(MARGIN_X, self.y - h + size + 4, self.content_width, h, (0.95, 0.95, 0.94))
        self._rect(MARGIN_X, self.y - h + size + 4, 3, h, self.accent)
        yy = self.y - 2
        for line in lines:
            self._text(MARGIN_X + 12, yy, line, size, rgb=GREY)
            yy -= size + 3
        self.y -= h + 6

    def signatures(self, blocks):
        """Bloques de firma en columnas. `blocks`: lista de (rol, nombre, detalle)."""
        h = 120
        self.ensure(h)
        col = self.content_width / len(blocks)
        top = self.y
        for k, (rol, nombre, detalle) in enumerate(blocks):
            x = MARGIN_X + k * col
            self._text(x, top, rol, 9, bold=True)
            self._line(x, top - 62, x + col - 18, top - 62, INK, 0.6)
            yy = top - 75
            for line in wrap(nombre, 8.5, col - 18, True)[:2]:
                self._text(x, yy, line, 8.5, bold=True)
                yy -= 11
            for line in wrap(detalle, 7.8, col - 18)[:2]:
                self._text(x, yy, line, 7.8, rgb=GREY)
                yy -= 10
        self.y -= h

    def kv(self, pairs, columns=2):
        """Pares etiqueta/valor en rejilla de `columns` columnas."""
        col_w = self.content_width / columns
        for i in range(0, len(pairs), columns):
            row = pairs[i:i + columns]
            heights = []
            for _, value in row:
                heights.append(len(wrap(value if value not in (None, "") else "-", 9.5, col_w - 12, True)))
            rows_h = 12 + max(heights) * 12
            self.ensure(rows_h + 4)
            for j, (label, value) in enumerate(row):
                x = MARGIN_X + j * col_w
                self._text(x, self.y, label, 7.8, rgb=GREY)
                yy = self.y - 11
                for line in wrap(value if value not in (None, "") else "-", 9.5, col_w - 12, True):
                    self._text(x, yy, line, 9.5, bold=True)
                    yy -= 12
            self.y -= rows_h
            self._line(MARGIN_X, self.y + 6, PAGE_W - MARGIN_X, self.y + 6)
            self.y -= 4

    def table(self, headers, rows, widths, align=None):
        """Tabla sencilla. `widths` en fracciones del ancho útil; `align` 'l'/'r' por columna."""
        align = align or ["l"] * len(headers)
        cols = [w * self.content_width for w in widths]

        def draw_row(cells, bold=False, fill=None):
            wrapped = [wrap(c, 8.5, cols[k] - 8, bold) for k, c in enumerate(cells)]
            h = max(len(w) for w in wrapped) * 11 + 7
            self.ensure(h + 2)
            if fill:
                self._rect(MARGIN_X, self.y - h + 9, self.content_width, h, fill)
            x = MARGIN_X
            for k, lines in enumerate(wrapped):
                yy = self.y
                for line in lines:
                    tx = x + 4 if align[k] == "l" else x + cols[k] - 4 - text_width(line, 8.5, bold)
                    self._text(tx, yy, line, 8.5, bold, INK if not bold else (0, 0, 0))
                    yy -= 11
                x += cols[k]
            self.y -= h
            self._line(MARGIN_X, self.y + 9, PAGE_W - MARGIN_X, self.y + 9)

        draw_row([_clean(h) for h in headers], bold=True, fill=SOFT)
        for row in rows:
            draw_row([_clean(c) for c in row])
        self.y -= 6

    def checklist(self, items):
        """`items`: lista de (texto, marcado)."""
        for text, checked in items:
            self.ensure(14)
            x = MARGIN_X + 2
            self._color(INK, stroke=True)
            self._ops.append(f"0.8 w {x:.2f} {self.y - 1.5:.2f} 8 8 re S".encode())
            if checked:
                self._rect(x + 1.8, self.y + 0.3, 4.4, 4.4, BRAND)
            self._text(x + 15, self.y, text, 9.5, rgb=INK if checked else GREY)
            self.y -= 14
        self.y -= 4

    def verdict(self, label, value):
        ok = str(value).upper() == "OK"
        self.ensure(26)
        fill = (0.89, 0.95, 0.92) if ok else (0.99, 0.92, 0.91) if value else SOFT
        self._rect(MARGIN_X, self.y - 7, self.content_width, 20, fill)
        self._text(MARGIN_X + 8, self.y, f"{label}: {value or 'pendiente'}", 10, bold=True)
        self.y -= 26

    # ---------------------------------------------------------------- salida
    def build(self, footer: str = "Documento confidencial") -> bytes:
        total = len(self.pages)
        for n, ops in enumerate(self.pages, start=1):
            ops.append(f"{LINE[0]} {LINE[1]} {LINE[2]} RG 0.6 w {MARGIN_X} 44 m {PAGE_W - MARGIN_X} 44 l S".encode())
            label = f"Página {n} de {total}"
            ops.append(b"0.42 0.42 0.42 rg BT /F1 8 Tf 1 0 0 1 " + f"{MARGIN_X} 32 Tm (".encode() + _escape(_clean(footer)) + b") Tj ET")
            ops.append(b"0.42 0.42 0.42 rg BT /F1 8 Tf 1 0 0 1 "
                       + f"{PAGE_W - MARGIN_X - text_width(label, 8):.2f} 32 Tm (".encode() + _escape(label) + b") Tj ET")

        objects: list[bytes] = []

        def add(obj: bytes) -> int:
            objects.append(obj)
            return len(objects)

        catalog = add(b"")  # se rellena al final
        pages_id = add(b"")
        f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        kids = []
        for ops in self.pages:
            stream = b"\n".join(ops)
            content = add(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
            kids.append(add(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R >> >> /Contents {content} 0 R >>".encode()
            ))
        objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
        objects[pages_id - 1] = (f"<< /Type /Pages /Count {len(kids)} /Kids ["
                                 + " ".join(f"{k} 0 R" for k in kids) + "] >>").encode()
        title = _escape(self.title).decode("latin-1")
        info = add(f"<< /Title ({title}) /Producer (SGR) >>".encode("latin-1"))

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode()
        out += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R /Info {info} 0 R >>\n"
                f"startxref\n{xref}\n%%EOF\n").encode()
        return bytes(out)
