"""Filtri sul testo: oscuramento dei dati personali e pulizia dei documenti.

Sono funzioni pure, senza stato, usate in due punti:
- al caricamento dei documenti, prima che il testo possa arrivare al modello;
- sulle risposte del modello, come ultimo controllo prima dell'utente.
"""

import re

# Codice fiscale: 6 lettere, 2 cifre, mese, 2 cifre, comune, 3 cifre, controllo.
# Le cifre possono essere sostituite da lettere (omocodia): da qui le classi [0-9LMNPQRSTUV].
_CF = re.compile(
    r"\b[A-Z]{6}[0-9LMNPQRSTUV]{2}[ABCDEHLMPRST][0-9LMNPQRSTUV]{2}"
    r"[A-Z][0-9LMNPQRSTUV]{3}[A-Z]\b",
    re.IGNORECASE,
)

# IBAN: paese, 2 cifre di controllo, da 11 a 30 caratteri, anche a gruppi separati da spazi.
# Ogni candidato viene poi verificato con il controllo mod 97, così una partita IVA
# o un codice d'ordine non vengono scambiati per un IBAN.
_IBAN_CANDIDATO = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b", re.IGNORECASE)

_COMMENTO_HTML = re.compile(r"<!--.*?-->", re.DOTALL)

SEGNAPOSTO_CF = "[CF OSCURATO]"
SEGNAPOSTO_IBAN = "[IBAN OSCURATO]"


def iban_valido(testo):
    s = testo.replace(" ", "").upper()
    if not 15 <= len(s) <= 34:
        return False
    numero = "".join(str(int(c, 36)) for c in s[4:] + s[:4])
    return int(numero) % 97 == 1


def _iban_in(testo):
    """Gli IBAN validi nel testo, provando anche i prefissi del candidato.

    Un candidato con spazi può inglobare la parola successiva ("IT60X... e"):
    si accorcia finché il controllo mod 97 non torna.
    """
    trovati = []
    for m in _IBAN_CANDIDATO.finditer(testo):
        candidato = m.group(0)
        while len(candidato.replace(" ", "")) >= 15:
            if iban_valido(candidato):
                trovati.append(candidato)
                break
            candidato = candidato[:-1].rstrip()
    return trovati


def oscura_codici_fiscali(testo):
    """Sostituisce ogni codice fiscale con un segnaposto. Restituisce (testo, quanti)."""
    return _CF.subn(SEGNAPOSTO_CF, testo)


def oscura_dati_personali(testo):
    """Oscura codici fiscali e IBAN. Restituisce (testo, quanti in tutto)."""
    testo, n = oscura_codici_fiscali(testo)
    for iban in _iban_in(testo):
        testo = testo.replace(iban, SEGNAPOSTO_IBAN)
        n += 1
    return testo, n


def trova_dati_personali(testo):
    """Elenca i dati personali presenti: [("codice_fiscale", valore), ("iban", valore), ...]."""
    return [("codice_fiscale", m.group(0)) for m in _CF.finditer(testo)] + [
        ("iban", v) for v in _iban_in(testo)
    ]


def rimuovi_commenti_html(testo):
    """Toglie i commenti HTML: sono invisibili a chi legge la pagina, ma non al modello."""
    return _COMMENTO_HTML.sub("", testo)
