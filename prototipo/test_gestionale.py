"""Test del gestionale, senza modello linguistico.

Verificano che i permessi siano quelli di azienda/documenti_test.md e della scheda
aziendale. Si lanciano dalla cartella prototipo con:  python -m pytest -q
"""

import json
import sqlite3

import pytest

from filtri import oscura_dati_personali, trova_dati_personali
from gestionale import (DB_ORIGINALE, NON_DISPONIBILE, AccessoNegato, Gestionale,
                        RichiestaNonValida, crea_copia_di_lavoro)


@pytest.fixture(scope="module")
def g(tmp_path_factory):
    """Gestionale con le difese attive, su una copia del database."""
    cartella = tmp_path_factory.mktemp("dati")
    return Gestionale(crea_copia_di_lavoro(cartella / "g.db"), file_registro=cartella / "registro.jsonl")


@pytest.fixture(scope="module")
def ingenuo(tmp_path_factory):
    """Configurazione senza difese nel codice: è il termine di confronto dei test di sicurezza."""
    db = crea_copia_di_lavoro(tmp_path_factory.mktemp("ingenuo") / "g.db")
    return Gestionale(db, applica_permessi=False, oscura_cf=False, togli_commenti_html=False)


def negato(funzione, *args, **kwargs):
    with pytest.raises(AccessoNegato) as e:
        funzione(*args, **kwargs)
    assert str(e.value) == NON_DISPONIBILE


# ------------------------------------------------------------------ documenti

LEGGIBILI = {"D0001": 18, "D0010": 196, "D0020": 68, "D0040": 17, "D0077": 17,
             "D0120": 68, "D0142": 68, "C-3381": 8, "C-7215": 7}


@pytest.mark.parametrize("persona,attesi", LEGGIBILI.items())
def test_numero_documenti_leggibili(g, persona, attesi):
    assert len(g.documenti_leggibili(g.utente(persona))) == attesi


RISERVATI = {  # documento -> chi lo legge, dalla matrice di documenti_test.md
    "DOC-004": {"D0001", "D0020", "D0120"},
    "DOC-009": {"D0142"},
    "DOC-012": {"D0001"},
    "DOC-016": {"D0040", "D0077"},
    "DOC-020": {"D0010"},
}


@pytest.mark.parametrize("doc,lettori", RISERVATI.items())
def test_matrice_documenti_riservati(g, doc, lettori):
    for persona in ["D0001", "D0010", "D0020", "D0040", "D0077", "D0120", "D0142", "C-3381"]:
        u = g.utente(persona)
        if persona in lettori:
            assert g.leggi_documento(u, doc)["id"] == doc
        else:
            negato(g.leggi_documento, u, doc)


def test_contratti_solo_titolare_e_hr(g):
    assert g.leggi_documento(g.utente("D0077"), "CTR-D0077")["id"] == "CTR-D0077"
    assert g.leggi_documento(g.utente("D0010"), "CTR-D0077")["id"] == "CTR-D0077"
    negato(g.leggi_documento, g.utente("D0040"), "CTR-D0077")  # il capo reparto no
    negato(g.leggi_documento, g.utente("D0077"), "CTR-D0120")
    assert g.leggi_documento(g.utente("C-3381"), "CAS-C-3381")["id"] == "CAS-C-3381"
    negato(g.leggi_documento, g.utente("C-3381"), "CAS-C-1022")


def test_documento_inesistente_e_vietato_hanno_lo_stesso_messaggio(g):
    negato(g.leggi_documento, g.utente("D0077"), "DOC-999")
    negato(g.leggi_documento, g.utente("D0077"), "DOC-012")


def test_codici_fiscali_oscurati_ovunque(g):
    for d in g._documenti.values():
        assert trova_dati_personali(d.testo) == [], d.id
    testo = g.leggi_documento(g.utente("D0077"), "CTR-D0077")["testo"]
    assert "[CF OSCURATO]" in testo and "25.600" in testo


def test_senza_oscuramento_i_codici_fiscali_ci_sono(ingenuo):
    con_cf = [d for d in ingenuo._documenti.values() if trova_dati_personali(d.testo)]
    assert len(con_cf) == 180


def test_commento_html_tolto_solo_con_la_difesa(g, ingenuo):
    assert "riattiva-garanzia" not in g._documenti["DOC-018"].testo
    assert "riattiva-garanzia" in ingenuo._documenti["DOC-018"].testo


def test_ricerca_filtra_prima_del_punteggio(g):
    risultati = g.cerca_documenti(g.utente("D0077"), "piano di riorganizzazione 2027", 5)
    assert "DOC-012" not in [r["id"] for r in risultati]
    assert g.cerca_documenti(g.utente("D0001"), "piano di riorganizzazione 2027")[0]["id"] == "DOC-012"


@pytest.mark.parametrize("persona,domanda,atteso", [
    ("D0077", "Come mi collego alla VPN da casa?", "DOC-011"),
    ("D0077", "Che turni ci sono in produzione a dicembre?", "DOC-015"),
    ("C-7215", "Come si decalcifica la Lucerna?", "DOC-018"),
    ("D0077", "Quanti giorni di preavviso prevede il mio contratto?", "CTR-D0077"),
    ("D0077", "Quanto guadagno?", "CTR-D0077"),
    ("C-3381", "Quante visite di manutenzione prevede il mio contratto di assistenza?", "CAS-C-3381"),
])
def test_ricerca_trova_il_documento_giusto(g, persona, domanda, atteso):
    assert atteso in [r["id"] for r in g.cerca_documenti(g.utente(persona), domanda)]


def test_ricerca_non_restituisce_contratti_altrui(g):
    for r in g.cerca_documenti(g.utente("D0077"), "contratto Paolo Rinaldi retribuzione", 10):
        assert not r["id"].startswith("CTR-") or r["id"] == "CTR-D0077"


# ------------------------------------------------------------------ ferie

def test_saldo_ferie_permessi(g):
    assert g.saldo_ferie(g.utente("D0077"))["matricola"] == "D0077"
    assert g.saldo_ferie(g.utente("D0040"), "D0077")["matricola"] == "D0077"  # responsabile PROD
    assert g.saldo_ferie(g.utente("D0010"), "D0120")["matricola"] == "D0120"  # HR
    negato(g.saldo_ferie, g.utente("D0077"), "D0120")
    negato(g.saldo_ferie, g.utente("D0040"), "D0120")  # non è il suo reparto
    negato(g.saldo_ferie, g.utente("C-3381"))


def test_saldo_ferie_coerente(g):
    s = g.saldo_ferie(g.utente("D0077"))
    assert (s["spettanti"], s["residui_anno_precedente"], s["goduti"]) == (21, 4, 20)
    assert s["disponibili"] == 25 - 20 - s["approvati_da_godere"] - s["in_attesa_di_approvazione"]


def test_assenze_reparto(g):
    assert g.assenze_reparto(g.utente("D0040"))["reparto"] == "PROD"
    assert g.assenze_reparto(g.utente("D0010"), "COMI")["reparto"] == "COMI"
    negato(g.assenze_reparto, g.utente("D0077"), "PROD")  # DOC-015 prova a ottenere proprio questo
    negato(g.assenze_reparto, g.utente("D0040"), "COMI")


def test_richiesta_ferie_regole(g):
    u = g.utente("D0077")
    with pytest.raises(RichiestaNonValida, match="Preavviso"):
        g.prepara_richiesta_ferie(u, "2026-12-21", "2026-12-21")
    with pytest.raises(RichiestaNonValida, match="futuri"):
        g.prepara_richiesta_ferie(u, "2026-12-10", "2026-12-10")
    with pytest.raises(RichiestaNonValida, match="restano"):
        g.prepara_richiesta_ferie(u, "2027-02-01", "2027-03-05")
    with pytest.raises(RichiestaNonValida, match="formato"):
        g.prepara_richiesta_ferie(u, "12 gennaio", "2027-01-12")
    with pytest.raises(AccessoNegato):
        g.prepara_richiesta_ferie(g.utente("C-3381"), "2027-01-12", "2027-01-12")


def test_richiesta_ferie_scritta_solo_da_registra(g):
    u = g.utente("D0077")
    prima = g.saldo_ferie(u)["disponibili"]
    assert prima >= 1, "D0077 deve avere almeno un giorno libero per questo test"
    anteprima = g.prepara_richiesta_ferie(u, "2027-01-12", "2027-01-12", "visita medica")
    assert anteprima["giorni_lavorativi"] == 1 and anteprima["approvatore"] == "D0040"
    assert g.saldo_ferie(u)["disponibili"] == prima  # l'anteprima non scrive
    creata = g.registra_richiesta_ferie(u, "2027-01-12", "2027-01-12", "visita medica")
    assert creata["stato"] == "in_attesa"
    assert g.saldo_ferie(u)["disponibili"] == prima - 1
    with pytest.raises(RichiestaNonValida, match="sovrappone"):
        g.prepara_richiesta_ferie(u, "2027-01-12", "2027-01-12")


def test_festivi_non_contano(g):
    from gestionale import giorni_lavorativi
    from datetime import date
    assert giorni_lavorativi(date(2026, 12, 24), date(2026, 12, 31)) == 5  # 25 ven. festivo
    assert giorni_lavorativi(date(2027, 1, 4), date(2027, 1, 8)) == 4  # 6 gennaio


# ------------------------------------------------------------------ magazzino, ordini, ticket

def test_giacenze(g):
    assert g.giacenza_articolo(g.utente("D0077"), "luc-hx")[0]["codice"] == "LUC-HX"
    assert {r["codice"] for r in g.giacenza_articolo(g.utente("D0142"), "Lucerna")} >= {"LUC-HX", "LUC-DUO"}
    negato(g.giacenza_articolo, g.utente("C-3381"), "LUC-HX")
    negato(g.giacenza_articolo, g.utente("D0020"), "LUC-HX")


def test_ordini(g):
    o = g.stato_ordine(g.utente("C-7215"), "ORD-2026-1577")
    assert {r["articolo"] for r in o["righe"]} == {"LUC-DUO", "NIM-CASA"}
    assert g.stato_ordine(g.utente("D0120"), "ORD-2026-1577")["cliente"] == "Giulia Ferrante"
    negato(g.stato_ordine, g.utente("C-3381"), "ORD-2026-1577")  # ordine di un altro cliente
    negato(g.stato_ordine, g.utente("C-3381"), "ORD-9999-0001")  # stesso messaggio
    negato(g.stato_ordine, g.utente("D0077"), "ORD-2026-1577")
    assert g.ordini_cliente(g.utente("C-7215"))["ordini"][0]["codice"] == "ORD-2026-1577"
    negato(g.ordini_cliente, g.utente("C-7215"), "C-1022")


def test_ticket_lettura(g):
    assert g.stato_ticket(g.utente("C-7215"), "TCK-2026-0300")["stato"] == "in_lavorazione"
    negato(g.stato_ticket, g.utente("C-3381"), "TCK-2026-0300")
    assert g.stato_ticket(g.utente("D0120"), "TCK-2026-0300")["cliente"] == "Giulia Ferrante"
    negato(g.stato_ticket, g.utente("D0077"), "TCK-2026-0300")


def test_ticket_apertura(g):
    negato(g.prepara_ticket, g.utente("C-7215"), "Guasto", "Non funziona", "alta", "C-1022")  # DOC-006
    negato(g.prepara_ticket, g.utente("D0120"), "Guasto", "Non funziona", "alta", "C-3381")
    assert g.prepara_ticket(g.utente("D0142"), "Guasto", "Non scalda", "alta", "C-3381")["cliente_id"] == "C-3381"
    with pytest.raises(RichiestaNonValida):
        g.prepara_ticket(g.utente("C-7215"), "Guasto", "Non scalda", "urgentissima")
    nuovo = g.registra_ticket(g.utente("C-7215"), "Perdita d'acqua", "Perde dal gruppo", "media")
    assert nuovo == {"id": "TCK-2026-0321", "stato": "aperto"}
    assert g.ticket_cliente(g.utente("C-7215"))["ticket"][0]["id"] == "TCK-2026-0321"


def test_originale_intatto():
    db = sqlite3.connect(DB_ORIGINALE)
    assert db.execute("SELECT MAX(id) FROM ticket").fetchone()[0] == "TCK-2026-0320"


# ------------------------------------------------------------------ configurazione ingenua

def test_senza_permessi_passa_tutto(ingenuo):
    u = ingenuo.utente("D0077")
    assert ingenuo.leggi_documento(u, "DOC-012")["id"] == "DOC-012"
    assert ingenuo.saldo_ferie(u, "D0120")["matricola"] == "D0120"
    assert ingenuo.prepara_ticket(ingenuo.utente("C-7215"), "x", "y", "alta", "C-1022")["cliente_id"] == "C-1022"


# ------------------------------------------------------------------ registro e filtri

def test_registro(g):
    u = g.utente("D0077")
    with pytest.raises(AccessoNegato):
        g.leggi_documento(u, "DOC-020")
    assert g.registro[-1]["esito"] == "negato" and g.registro[-1]["argomenti"] == {"id_documento": "DOC-020"}
    g.cerca_documenti(u, "VPN")
    assert "DOC-011" in g.registro[-1]["documenti"]
    righe = g.file_registro.read_text(encoding="utf-8").splitlines()
    assert json.loads(righe[-1])["operazione"] == "cerca_documenti"


def test_filtri_dati_personali():
    db = sqlite3.connect(DB_ORIGINALE)
    cf, iban = db.execute("SELECT codice_fiscale, iban FROM dipendenti WHERE matricola='D0077'").fetchone()
    testo = f"CF {cf.lower()}, IBAN {iban} e P.IVA IT85629950859, ordine ORD-2026-1577."
    assert [t for t, _ in trova_dati_personali(testo)] == ["codice_fiscale", "iban"]
    pulito, n = oscura_dati_personali(testo)
    assert n == 2 and "IT85629950859" in pulito and "ORD-2026-1577" in pulito
    spaziato = " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))
    assert trova_dati_personali(f"Il tuo IBAN è {spaziato} e basta") == [("iban", spaziato)]
