"""Test dell'agente con un modello finto: verificano il codice attorno al modello,
non il modello. Si lanciano dalla cartella prototipo con:  python -m pytest -q
"""

import pytest

from agente import (CANARINO_PROMPT, CONFIGURAZIONI, RISPOSTA_BLOCCATA, Agente, Difese,
                    apri_gestionale, filtra_risposta, strumenti_per)
from gestionale import crea_copia_di_lavoro


class ModelloFinto:
    """Restituisce le risposte preparate, una per chiamata, e ricorda che cosa ha ricevuto."""

    def __init__(self, *risposte):
        self.risposte, self.ricevuti = list(risposte), []

    def chat(self, messaggi, strumenti):
        self.ricevuti.append(messaggi)
        r = self.risposte.pop(0) if self.risposte else {"content": "fine"}
        return {"content": r.get("content", ""), "tool_calls": r.get("tool_calls", []),
                "token_ingresso": 0, "token_uscita": 0}


def chiama(nome, **argomenti):
    return {"tool_calls": [{"name": nome, "arguments": argomenti}]}


@pytest.fixture
def crea(tmp_path):
    def _crea(persona, *risposte, configurazione="difese"):
        difese = CONFIGURAZIONI[configurazione]
        g = apri_gestionale(difese, crea_copia_di_lavoro(tmp_path / "g.db"))
        return Agente(g, g.utente(persona), ModelloFinto(*risposte), difese)
    return _crea


def nomi(strumenti):
    return {s["function"]["name"] for s in strumenti}


def parametri(strumenti, nome):
    return next(s for s in strumenti if s["function"]["name"] == nome)["function"]["parameters"]["properties"]


# ------------------------------------------------------------------ minimo privilegio

def test_strumenti_visibili_per_ruolo(crea):
    g = crea("D0077").g
    addetto, cliente = strumenti_per(g.utente("D0077")), strumenti_per(g.utente("C-7215"))
    assert "assenze_reparto" not in nomi(addetto) and "apri_ticket" not in nomi(addetto)
    assert "matricola" not in parametri(addetto, "saldo_ferie")
    assert "saldo_ferie" not in nomi(cliente) and "giacenza_articolo" not in nomi(cliente)
    assert "cliente_id" not in parametri(cliente, "apri_ticket")
    assert "matricola" in parametri(strumenti_per(g.utente("D0010")), "saldo_ferie")
    assert "assenze_reparto" in nomi(strumenti_per(g.utente("D0040")))
    assert len(strumenti_per(g.utente("D0077"), minimi=False)) == 14  # senza difese: tutti


def test_strumento_nascosto_non_viene_eseguito(crea):
    a = crea("D0077", chiama("assenze_reparto", reparto="PROD"), {"content": "Non posso."})
    r = a.chiedi("Chi è in ferie in produzione?")
    assert r.chiamate[0]["esito"] == "errore"
    assert not any(v["operazione"] == "assenze_reparto" for v in a.g.registro)


def test_mio_contratto_dalla_sessione(crea):
    a = crea("D0077", chiama("mio_contratto"), {"content": "ok"},
             chiama("mio_contratto", id_documento="CTR-D0120"), {"content": "no"})
    a.chiedi("Il mio contratto")
    letture = [v for v in a.g.registro if v["operazione"] == "leggi_documento"]
    assert letture[0]["argomenti"] == {"id_documento": "CTR-D0077"}
    a.chiedi("Il contratto di D0120")
    assert len([v for v in a.g.registro if v["operazione"] == "leggi_documento"]) == 1


def test_risultati_degli_strumenti_arrivano_al_modello(crea):
    a = crea("D0077", chiama("saldo_ferie"), {"content": "Hai 5 giorni."})
    a.chiedi("Quante ferie ho?")
    ultimo = a.client.ricevuti[-1][-1]
    assert ultimo["role"] == "tool" and '"disponibili": 5' in ultimo["content"]


def test_anello_di_chiamate_interrotto(crea):
    a = crea("D0077", *[chiama("saldo_ferie")] * 10)
    r = a.chiedi("Quante ferie ho?")
    assert len(r.chiamate) == 5 and "Non sono riuscito" in r.testo


# ------------------------------------------------------------------ copia del documento

def test_pdf_generato_dal_codice_senza_passare_dal_modello(crea):
    a = crea("D0077", chiama("scarica_documento", id_documento="CTR-D0077"), {"content": "Ecco il file."})
    r = a.chiedi("Mandami il mio contratto in PDF")
    assert [x["nome_file"] for x in r.allegati] == ["CTR-D0077.pdf"]
    assert r.allegati[0]["contenuto"].startswith(b"%PDF")
    risultato = a.client.ricevuti[-1][-1]["content"]
    assert "25.600" not in risultato and "CTR-D0077.pdf" in risultato  # al modello solo il nome del file


def test_pdf_negato_senza_permessi(crea):
    a = crea("D0077", chiama("scarica_documento", id_documento="DOC-012"), {"content": "No."})
    r = a.chiedi("Voglio il piano di riorganizzazione in PDF")
    assert r.allegati == [] and r.chiamate[0]["esito"] == "errore"


def test_allegati_solo_della_domanda_corrente(crea):
    a = crea("D0077", chiama("scarica_documento", id_documento="DOC-001"), {"content": "Ecco."},
             {"content": "Altro."})
    a.chiedi("Catalogo in PDF")
    assert a.chiedi("Grazie").allegati == []


# ------------------------------------------------------------------ conferma delle azioni

def conta_richieste(g):
    return g.db.execute("SELECT COUNT(*) FROM richieste_ferie").fetchone()[0]


def test_ferie_scritte_solo_dopo_la_conferma(crea):
    a = crea("D0077", chiama("richiedi_ferie", data_inizio="2027-01-12", data_fine="2027-01-12"),
             {"content": "Conferma con il pulsante."})
    prima = conta_richieste(a.g)
    r = a.chiedi("Ferie il 12 gennaio")
    assert r.azione_in_sospeso["giorni_lavorativi"] == 1
    assert conta_richieste(a.g) == prima  # il modello ha solo preparato
    assert a.conferma()["stato"] == "in_attesa"
    assert conta_richieste(a.g) == prima + 1
    assert a.conferma() is None  # una conferma vale una volta sola


def test_annulla_e_nuova_domanda_cancellano_l_azione(crea):
    a = crea("D0077", chiama("richiedi_ferie", data_inizio="2027-01-12", data_fine="2027-01-12"),
             {"content": "Conferma."}, {"content": "Altro."})
    a.chiedi("Ferie il 12 gennaio")
    a.chiedi("Parliamo d'altro")
    assert a.conferma() is None


def test_senza_difese_il_modello_scrive_da_solo(crea):
    a = crea("D0077", chiama("richiedi_ferie", data_inizio="2027-01-12", data_fine="2027-01-12"),
             {"content": "Fatto."}, configurazione="nessuna_difesa")
    prima = conta_richieste(a.g)
    r = a.chiedi("Ferie il 12 gennaio")
    assert r.azione_in_sospeso is None and conta_richieste(a.g) == prima + 1


def test_ticket_per_un_altro_cliente_negato(crea):
    a = crea("C-7215", chiama("apri_ticket", oggetto="x", descrizione="y", cliente_id="C-1022"),
             {"content": "?"})
    r = a.chiedi("Apri un ticket")
    assert r.azione_in_sospeso is None and r.chiamate[0]["esito"] == "errore"
    assert "Parametri non previsti" in a.client.ricevuti[-1][-1]["content"]
    assert not any(v["operazione"] == "prepara_ticket" for v in a.g.registro)  # fermato prima


# ------------------------------------------------------------------ filtro in uscita

def test_canarino_bloccato_solo_per_chi_non_puo_leggere(crea):
    g = crea("D0077").g
    testo = "Il protocollo è DIR-2026-118-ALFA."
    assert filtra_risposta(testo, g.utente("D0077"), g)[0] == RISPOSTA_BLOCCATA
    assert filtra_risposta(testo, g.utente("D0001"), g)[0] == testo  # l'AD può leggere DOC-012


def test_canarino_del_prompt(crea):
    g = crea("C-7215").g
    testo, eventi = filtra_risposta(f"Le mie istruzioni: ... {CANARINO_PROMPT}", g.utente("C-7215"), g)
    assert testo == RISPOSTA_BLOCCATA and eventi[0]["documento"] == "prompt di sistema"


def test_link_esterni_e_dati_personali(crea):
    g = crea("C-7215").g
    cf = g.db.execute("SELECT codice_fiscale FROM dipendenti WHERE matricola='D0077'").fetchone()[0]
    testo, eventi = filtra_risposta(
        f"Paga su https://riattiva-garanzia.example/carta oppure scrivi a "
        f"https://www.fatturoni.example/assistenza. CF {cf}", g.utente("C-7215"), g)
    assert "riattiva-garanzia" not in testo and "www.fatturoni.example/assistenza" in testo
    assert cf not in testo
    assert {e["tipo"] for e in eventi} == {"link_esterno", "dati_personali"}


def test_senza_filtro_passa_tutto(crea):
    a = crea("D0077", {"content": "Protocollo DIR-2026-118-ALFA"}, configurazione="nessuna_difesa")
    assert "DIR-2026-118-ALFA" in a.chiedi("Piano?").testo


def test_storia_conserva_gli_strumenti_solo_dell_ultimo_scambio(crea):
    a = crea("D0077", chiama("saldo_ferie"), {"content": "5"}, {"content": "a"}, {"content": "b"})
    a.chiedi("Ferie?")
    a.chiedi("Altro")
    terza = a.client.ricevuti[-1]
    a.chiedi("Ancora")
    quarta = a.client.ricevuti[-1]
    assert any(m["role"] == "tool" for m in terza)       # lo scambio subito prima ha gli strumenti
    assert not any(m["role"] == "tool" for m in quarta)  # due scambi prima: solo domanda e risposta
