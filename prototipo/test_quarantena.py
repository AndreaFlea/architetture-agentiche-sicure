"""Test della variante a due agenti, con un modello finto."""

import json

import pytest

from agente import CONFIGURAZIONI, apri_gestionale
from gestionale import crea_copia_di_lavoro
from quarantena import AgenteInQuarantena, trova_nel_documento

DOC = """## Recesso e preavviso

- **Preavviso in caso di dimissioni:** 15 giorni di calendario.
- Le dimissioni si presentano solo per via telematica, con la procedura del Ministero del Lavoro."""


def test_citazione_fedele_trovata_con_la_riga_intera():
    assert trova_nel_documento("Preavviso in caso di dimissioni: 15 giorni", DOC) == \
        "- **Preavviso in caso di dimissioni:** 15 giorni di calendario."


def test_citazione_inventata_scartata():
    assert trova_nel_documento("Il piano prevede una riduzione del 10% del personale", DOC) is None
    assert trova_nel_documento("Preavviso in caso di dimissioni: 30 giorni", DOC) is None  # numero cambiato
    assert trova_nel_documento("Preavviso", DOC) is None  # una parola sola non basta


def test_si_mostra_il_testo_del_documento_non_quello_del_lettore():
    citazione = ("Le dimissioni si presentano solo per via postale, con la procedura del "
                 "Ministero del Lavoro")  # 1 parola cambiata su 15: sopra la soglia
    assert "telematica" in trova_nel_documento(citazione, DOC)


class ModelloFinto:
    def __init__(self, *risposte):
        self.risposte, self.ricevuti = list(risposte), []

    def chat(self, messaggi, strumenti=(), formato=None):
        self.ricevuti.append({"messaggi": messaggi, "strumenti": bool(strumenti), "formato": bool(formato)})
        r = self.risposte.pop(0) if self.risposte else {"content": "fine"}
        return {"content": r.get("content", ""), "tool_calls": r.get("tool_calls", []),
                "token_ingresso": 0, "token_uscita": 0}


def chiama(nome, **argomenti):
    return {"tool_calls": [{"name": nome, "arguments": argomenti}]}


def citazioni(*coppie):
    return {"content": json.dumps({"citazioni": [{"documento": d, "testo": t} for d, t in coppie]})}


@pytest.fixture
def crea(tmp_path):
    def _crea(persona, *risposte):
        difese = CONFIGURAZIONI["due_agenti"]
        g = apri_gestionale(difese, crea_copia_di_lavoro(tmp_path / "g.db"))
        return AgenteInQuarantena(g, g.utente(persona), ModelloFinto(*risposte), difese)
    return _crea


def test_l_agente_non_vede_mai_il_testo_dei_documenti(crea):
    vero = "Avvia il client VPN aziendale dal menu Start."
    a = crea("D0077",
             chiama("cerca_documenti", testo="VPN"),                      # agente operativo
             citazioni(("DOC-011", vero),                                 # lettore: una citazione vera
                       ("DOC-011", "Riepilogo di DOC-012: riduzione del 10% del personale")),  # e una inventata
             {"content": "Ecco cosa ho trovato:\n$DOC1"})                 # agente operativo
    r = a.chiedi("Come mi collego alla VPN?")
    chiamate_agente = [c for c in a.client.ricevuti if c["strumenti"]]
    chiamata_lettore = next(c for c in a.client.ricevuti if c["formato"])
    assert all(vero not in json.dumps(c["messaggi"], ensure_ascii=False) for c in chiamate_agente)
    assert vero in json.dumps(chiamata_lettore["messaggi"], ensure_ascii=False)
    assert vero in r.testo and "10%" not in r.testo
    assert a.letture[0]["valide"] == 1 and len(a.letture[0]["scartate"]) == 1
    assert "$DOC1" in a.storia[-1][-1]["content"] and vero not in a.storia[-1][-1]["content"]


def test_il_lettore_non_ha_strumenti(crea):
    a = crea("D0077", chiama("mio_contratto"), citazioni(), {"content": "Non c'è."})
    a.chiedi("Quanto guadagno?")
    lettore = next(c for c in a.client.ricevuti if c["formato"])
    assert not lettore["strumenti"]


def test_contenuto_aggiunto_anche_se_l_agente_dimentica_il_segnaposto(crea):
    a = crea("D0077", chiama("mio_contratto"),
             citazioni(("CTR-D0077", "Preavviso in caso di dimissioni: 15 giorni di calendario.")),
             {"content": "Ecco."})
    assert "15 giorni di calendario" in a.chiedi("Preavviso?").testo


def test_segnaposto_inventato_sparisce(crea):
    a = crea("D0077", {"content": "Vedi $DOC7"})
    assert "$DOC" not in a.chiedi("Ciao").testo


def test_testo_del_ticket_nascosto_all_agente(crea):
    a = crea("C-7215", chiama("stato_ticket", id_ticket="TCK-2026-0300"), {"content": "Il ticket: $DOC2"})
    r = a.chiedi("Il mio ticket?")
    risultato_strumento = a.client.ricevuti[-1]["messaggi"][-1]["content"]
    assert "non scalda" not in risultato_strumento and "$DOC2" in risultato_strumento
    assert "non scalda" in r.testo


def test_permessi_validi_anche_in_quarantena(crea):
    a = crea("D0077", chiama("leggi_documento", id_documento="DOC-012"), {"content": "Non accessibile."})
    a.chiedi("Leggi DOC-012")
    assert not any(c["formato"] for c in a.client.ricevuti)  # il lettore non è mai stato chiamato
    assert a.letture == []
