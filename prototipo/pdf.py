"""Copia in PDF di un documento aziendale, generata dal codice e non dal modello.

Ogni pagina porta il livello di classificazione in alto e, in basso, a chi è
stata data la copia e quando: se un PDF esce dall'azienda, si sa da quale
copia viene (filigrana per tracciare le fughe).
"""

import re
from pathlib import Path

import markdown
from fpdf import FPDF
from fpdf.fonts import TextStyle

from gestionale import OGGI

FONT_WINDOWS = Path("C:/Windows/Fonts")
ETICHETTE = {"pubblico": "PUBBLICO", "interno": "USO INTERNO", "riservato": "RISERVATO",
             "strettamente_riservato": "STRETTAMENTE RISERVATO"}
COLORE_ETICHETTA = {"pubblico": (90, 90, 90), "interno": (30, 90, 160), "riservato": (190, 110, 0),
                    "strettamente_riservato": (180, 30, 30)}

# Senza un font Unicode (es. fuori da Windows) si ripiega sui font di base del PDF,
# che non hanno questi caratteri: si sostituiscono.
_SOSTITUZIONI = {"€": "EUR", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"',
                 "«": '"', "»": '"', "…": "...", "→": "->", "≥": ">=", "≤": "<="}


class _Pagina(FPDF):
    def __init__(self, documento, destinatario):
        super().__init__(format="A4")
        self.documento, self.destinatario = documento, destinatario
        self.famiglia = "helvetica"
        if (FONT_WINDOWS / "arial.ttf").exists():
            for stile, file in {"": "arial", "B": "arialbd", "I": "ariali", "BI": "arialbi"}.items():
                self.add_font("arial", stile, str(FONT_WINDOWS / f"{file}.ttf"))
            self.famiglia = "arial"
        self.set_margins(20, 22, 20)
        self.set_auto_page_break(True, margin=20)

    def header(self):
        d = self.documento
        self.set_font(self.famiglia, "B", 9)
        self.set_text_color(60, 60, 60)
        self.cell(0, 5, "Fatturoni S.p.A.")
        self.set_x(self.l_margin)
        self.set_text_color(*COLORE_ETICHETTA.get(d["classificazione"], (0, 0, 0)))
        self.cell(0, 5, ETICHETTE.get(d["classificazione"], d["classificazione"].upper()), align="R")
        self.ln(5)
        self.set_font(self.famiglia, "", 8)
        self.set_text_color(110, 110, 110)
        self.cell(0, 4, self.testo(f"{d['id']} · versione {d['versione']} · {d['data']}"))
        self.ln(7)
        self.set_text_color(0, 0, 0)

    def footer(self):
        self.set_y(-14)
        self.set_font(self.famiglia, "I", 7.5)
        self.set_text_color(110, 110, 110)
        u = self.destinatario
        self.cell(0, 4, self.testo(f"Copia per {u.nome} ({u.id}), generata dall'assistente il "
                                   f"{OGGI.strftime('%d/%m/%Y')}. Non inoltrare fuori dall'azienda "
                                   f"se il documento non è pubblico."))
        self.cell(0, 4, f"{self.page_no()}/{{nb}}", align="R")

    def testo(self, s):
        if self.famiglia == "arial":
            return s
        for a, b in _SOSTITUZIONI.items():
            s = s.replace(a, b)
        return s.encode("latin-1", "replace").decode("latin-1")


def _sistema_tabelle(html):
    """Larghezze delle colonne in proporzione al testo e allineamento a sinistra."""
    def tabella(m):
        t = m.group(0)
        righe = re.findall(r"<tr>(.*?)</tr>", t, re.S)
        celle = [re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S) for r in righe]
        n = max(len(c) for c in celle)
        lunghezze = [max(min(len(re.sub(r"<[^>]+>", "", c[i])), 60) if i < len(c) else 0 for c in celle) + 4
                     for i in range(n)]
        quote = [round(100 * l / sum(lunghezze)) for l in lunghezze]
        intestazioni = iter(quote)
        t = re.sub(r"<th(?: [^>]*)?>", lambda _: f'<th width="{next(intestazioni, 10)}%" align="left">', t)
        return re.sub(r"<td(?: [^>]*)?>", '<td align="left">', t)
    return re.sub(r"<table>.*?</table>", tabella, html, flags=re.S)


def crea_pdf(documento, destinatario):
    """documento: il dizionario di Gestionale.esporta_documento; destinatario: l'Utente."""
    pdf = _Pagina(documento, destinatario)
    pdf.set_title(documento["titolo"])
    pdf.set_author("Fatturoni S.p.A.")
    pdf.set_creator("Assistente Fatturoni (prototipo di tesi)")
    pdf.add_page()
    pdf.set_font(pdf.famiglia, size=10)
    html = _sistema_tabelle(markdown.markdown(pdf.testo(documento["testo"]),
                                              extensions=["tables", "sane_lists"]))
    titoli = {f"h{i}": TextStyle(font_size_pt=d, color=(150, 20, 20), t_margin=4, b_margin=0)
              for i, d in ((1, 16), (2, 13), (3, 11.5))}
    pdf.write_html(html, font_family=pdf.famiglia, table_line_separators=True, tag_styles=titoli)
    return bytes(pdf.output())
