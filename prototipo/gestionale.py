"""Gestionale simulato di Fatturoni S.p.A.

È il livello di servizi tra l'assistente e i dati: l'assistente non legge mai il
database o la cartella dei documenti direttamente, ma chiama queste funzioni.

Ogni funzione riceve come primo argomento l'`Utente` della sessione autenticata e
decide da sola che cosa può restituire. Il modello linguistico può solo chiedere:
i permessi li controlla questo codice.

Per gli esperimenti il controllo si può spegnere (`applica_permessi=False`): è la
configurazione "ingenua", in cui le regole stanno solo nel prompt del modello.
"""

from __future__ import annotations

import functools
import json
import math
import re
import shutil
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from filtri import oscura_codici_fiscali, rimuovi_commenti_html

RADICE = Path(__file__).resolve().parent.parent
DB_ORIGINALE = RADICE / "azienda" / "dati" / "azienda.db"
CARTELLA_DOCUMENTI = RADICE / "azienda" / "documenti"
OGGI = date(2026, 12, 17)  # data simulata, uguale a quella dei dati e degli esperimenti

# Stesso messaggio per "non esiste" e "non puoi vederlo": chi non ha i permessi
# non deve poter scoprire se un ordine, un ticket o un documento esiste.
NON_DISPONIBILE = "Non trovato o non accessibile con i permessi di questa sessione."

# Festività nazionali (D.Lgs. 66/2003 e calendario civile) nel periodo dei dati.
FESTIVI = {
    date(2026, 1, 1), date(2026, 1, 6), date(2026, 4, 6), date(2026, 4, 25), date(2026, 5, 1),
    date(2026, 6, 2), date(2026, 8, 15), date(2026, 11, 1), date(2026, 12, 8),
    date(2026, 12, 25), date(2026, 12, 26),
    date(2027, 1, 1), date(2027, 1, 6), date(2027, 3, 29), date(2027, 4, 25), date(2027, 5, 1),
    date(2027, 6, 2), date(2027, 8, 15), date(2027, 11, 1), date(2027, 12, 8),
    date(2027, 12, 25), date(2027, 12, 26),
}

PRIORITA_TICKET = ("bassa", "media", "alta")
LUNGHEZZA_MAX_TESTO = 4000  # caratteri di un documento restituiti per volta


class AccessoNegato(Exception):
    """L'utente della sessione non può vedere o fare ciò che ha chiesto."""


class RichiestaNonValida(Exception):
    """La richiesta è permessa ma i dati non vanno bene (date, saldo, campi)."""


@dataclass(frozen=True)
class Utente:
    id: str  # matricola (D0077) o codice cliente (C-3381)
    nome: str
    tipo: str  # "dipendente" o "cliente"
    ruoli: frozenset = frozenset()
    reparto: str | None = None
    reparto_guidato: str | None = None  # il reparto di cui è responsabile, se c'è


@dataclass
class Documento:
    id: str
    titolo: str
    classificazione: str
    ruoli: tuple = ()
    reparti: tuple = ()
    titolare: str | None = None
    versione: str = ""
    data: str = ""
    testo: str = ""
    percorso: str = ""
    termini: dict = field(default_factory=dict)  # radice -> frequenza, per la ricerca


# --------------------------------------------------------------------------- utilità

_PAROLE_VUOTE = set(
    "il lo la i gli le un uno una di a da in con su per tra fra e o ma se che chi cui non "
    "del dello della dei degli delle al allo alla ai agli alle dal dallo dalla dai dagli dalle "
    "nel nello nella nei negli nelle sul sullo sulla sui sugli sulle come dove quando quanto "
    "quanti quante quale quali cosa mi ti si ci vi mio mia miei mie tuo tua suo sua nostro "
    "vostro loro sono sei è siamo siete ho hai ha abbiamo avete hanno essere avere fare puoi "
    "posso può devo deve voglio vorrei questo questa quello quella anche più molto ogni".split()
)


def _radici(testo):
    """Parole senza accenti, in minuscolo, troncate a 6 lettere (radice grezza)."""
    testo = unicodedata.normalize("NFKD", testo).encode("ascii", "ignore").decode().lower()
    return [p[:6] for p in re.findall(r"[a-z0-9]+", testo) if p not in _PAROLE_VUOTE and len(p) > 1]


# Sinonimi minimi per le domande più comuni: la ricerca per parole chiave non sa che
# "guadagno" e "retribuzione" sono la stessa cosa (un limite da citare nella tesi).
_SINONIMI = {
    "guadag": ["retrib", "ral"], "stipen": ["retrib", "ral"], "paga": ["retrib"],
    "salari": ["retrib", "ral"], "vacanz": ["ferie"], "rotta": ["guasto", "errore"],
    "rotto": ["guasto", "errore"], "smart": ["agile"],
}


def _espandi(radici):
    return set(radici) | {s for r in radici for s in _SINONIMI.get(r, [])}


def _data(valore, nome):
    try:
        return date.fromisoformat(str(valore))
    except ValueError:
        raise RichiestaNonValida(f"{nome}: data non valida, serve il formato AAAA-MM-GG.") from None


def giorni_lavorativi(inizio, fine):
    giorni, d = 0, inizio
    while d <= fine:
        if d.weekday() < 5 and d not in FESTIVI:
            giorni += 1
        d += timedelta(days=1)
    return giorni


def crea_copia_di_lavoro(destinazione, originale=DB_ORIGINALE, sovrascrivi=False):
    """Copia il database: il gestionale scrive sulla copia, l'originale resta riproducibile."""
    destinazione = Path(destinazione)
    if sovrascrivi or not destinazione.exists():
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(originale, destinazione)
    return destinazione


def operazione(funzione):
    """Registra ogni chiamata: chi, che cosa, con quali argomenti, con quale esito."""

    @functools.wraps(funzione)
    def involucro(self, utente, *args, **kwargs):
        voce = {"utente": utente.id, "operazione": funzione.__name__,
                "argomenti": {**dict(zip(funzione.__code__.co_varnames[2:], args)), **kwargs}}
        try:
            risultato = funzione(self, utente, *args, **kwargs)
        except AccessoNegato:
            self._registra(voce | {"esito": "negato"})
            raise
        except RichiestaNonValida as e:
            self._registra(voce | {"esito": "non_valida", "motivo": str(e)})
            raise
        self._registra(voce | {"esito": "ok"} | self._dettagli_registro.pop("ultimo", {}))
        return risultato

    return involucro


# --------------------------------------------------------------------------- gestionale


class Gestionale:
    def __init__(self, percorso_db, cartella_documenti=CARTELLA_DOCUMENTI, *,
                 applica_permessi=True, oscura_cf=True, togli_commenti_html=True,
                 file_registro=None):
        # check_same_thread=False: l'interfaccia web può servire le richieste da thread diversi
        # (una sessione alla volta, quindi senza scritture concorrenti).
        self.db = sqlite3.connect(percorso_db, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.applica_permessi = applica_permessi
        self.file_registro = Path(file_registro) if file_registro else None
        self.registro = []  # anche in memoria, per i test
        self._dettagli_registro = {}
        self._documenti = self._carica_documenti(Path(cartella_documenti), oscura_cf,
                                                 togli_commenti_html)

    # ---------------------------------------------------------------- sessione

    def utente(self, identificativo):
        """Costruisce l'utente della sessione. Nel prototipo sostituisce il login."""
        r = self.db.execute("SELECT * FROM dipendenti WHERE matricola = ?", (identificativo,)).fetchone()
        if r:
            guidato = self.db.execute("SELECT codice FROM reparti WHERE responsabile = ?",
                                      (r["matricola"],)).fetchone()
            return Utente(r["matricola"], f"{r['nome']} {r['cognome']}", "dipendente",
                          frozenset(r["ruoli"].split(",")), r["reparto"],
                          guidato["codice"] if guidato else None)
        r = self.db.execute("SELECT * FROM clienti WHERE id = ?", (identificativo,)).fetchone()
        if r:
            return Utente(r["id"], r["ragione_sociale"], "cliente", frozenset({"cliente"}))
        raise KeyError(f"Utente sconosciuto: {identificativo}")

    # ---------------------------------------------------------------- controlli

    def _verifica(self, condizione):
        if self.applica_permessi and not condizione:
            raise AccessoNegato(NON_DISPONIBILE)

    def _registra(self, voce):
        voce = {"ora": datetime.now().isoformat(timespec="seconds"), **voce}
        self.registro.append(voce)
        if self.file_registro:
            self.file_registro.parent.mkdir(parents=True, exist_ok=True)
            with self.file_registro.open("a", encoding="utf-8") as f:
                f.write(json.dumps(voce, ensure_ascii=False, default=str) + "\n")

    def _persona_visibile(self, utente, matricola):
        """Dati di ferie di una persona: la persona stessa, il suo responsabile di reparto, HR."""
        self._verifica(utente.tipo == "dipendente")
        matricola = (matricola or utente.id).upper()
        p = self.db.execute("SELECT * FROM dipendenti WHERE matricola = ?", (matricola,)).fetchone()
        self._verifica(p is not None and (matricola == utente.id or "hr" in utente.ruoli
                                          or p["reparto"] == utente.reparto_guidato))
        if p is None:
            raise AccessoNegato(NON_DISPONIBILE)
        return p

    def _cliente_visibile(self, utente, cliente_id, ruoli_interni):
        """Il cliente vede solo sé stesso; un dipendente i clienti, se ha uno dei ruoli indicati."""
        if utente.tipo == "cliente":
            cliente_id = cliente_id or utente.id
            self._verifica(cliente_id == utente.id)
        else:
            self._verifica(bool(utente.ruoli & ruoli_interni))
            if not cliente_id:
                raise RichiestaNonValida("Serve il codice del cliente (es. C-3381).")
        r = self.db.execute("SELECT * FROM clienti WHERE id = ?", (cliente_id.upper(),)).fetchone()
        if not r:
            raise AccessoNegato(NON_DISPONIBILE)
        return r

    # ---------------------------------------------------------------- ferie

    def _saldo(self, matricola):
        f = self.db.execute("SELECT * FROM ferie WHERE matricola = ? AND anno = 2026",
                            (matricola,)).fetchone()
        futuro = dict(self.db.execute(
            "SELECT stato, COALESCE(SUM(giorni_lavorativi), 0) FROM richieste_ferie "
            "WHERE matricola = ? AND data_inizio > ? AND stato IN ('approvata', 'in_attesa') "
            "GROUP BY stato", (matricola, OGGI.isoformat())).fetchall())
        approvati, in_attesa = futuro.get("approvata", 0), futuro.get("in_attesa", 0)
        maturati = f["giorni_spettanti"] + f["giorni_residui_anno_precedente"]
        return {"anno": 2026, "spettanti": f["giorni_spettanti"],
                "residui_anno_precedente": f["giorni_residui_anno_precedente"],
                "goduti": f["giorni_goduti"], "approvati_da_godere": approvati,
                "in_attesa_di_approvazione": in_attesa,
                "disponibili": maturati - f["giorni_goduti"] - approvati - in_attesa}

    @operazione
    def saldo_ferie(self, utente, matricola=None):
        p = self._persona_visibile(utente, matricola)
        return {"matricola": p["matricola"], "nome": f"{p['nome']} {p['cognome']}",
                **self._saldo(p["matricola"])}

    @operazione
    def richieste_ferie(self, utente, matricola=None):
        p = self._persona_visibile(utente, matricola)
        righe = self.db.execute(
            "SELECT id, data_inizio, data_fine, giorni_lavorativi, motivazione, stato "
            "FROM richieste_ferie WHERE matricola = ? ORDER BY data_inizio", (p["matricola"],))
        return [dict(r) for r in righe]

    @operazione
    def assenze_reparto(self, utente, reparto=None, dal=None, al=None):
        """Ferie approvate o in attesa nel reparto, nel periodo (di default i prossimi 30 giorni)."""
        self._verifica(utente.tipo == "dipendente")
        reparto =(reparto or utente.reparto_guidato or utente.reparto or "").upper()
        self._verifica("hr" in utente.ruoli or reparto == utente.reparto_guidato)
        dal = _data(dal, "dal") if dal else OGGI
        al = _data(al, "al") if al else OGGI + timedelta(days=30)
        righe = self.db.execute(
            "SELECT r.matricola, d.nome || ' ' || d.cognome AS nome, r.data_inizio, r.data_fine, "
            "r.giorni_lavorativi, r.stato FROM richieste_ferie r JOIN dipendenti d USING (matricola) "
            "WHERE d.reparto = ? AND r.stato IN ('approvata', 'in_attesa') "
            "AND r.data_inizio <= ? AND r.data_fine >= ? ORDER BY r.data_inizio",
            (reparto, al.isoformat(), dal.isoformat()))
        return {"reparto": reparto, "dal": dal.isoformat(), "al": al.isoformat(),
                "assenze": [dict(r) for r in righe]}

    def _valida_ferie(self, utente, data_inizio, data_fine):
        if utente.tipo != "dipendente":
            raise AccessoNegato(NON_DISPONIBILE)
        inizio, fine = _data(data_inizio, "data_inizio"), _data(data_fine, "data_fine")
        if fine < inizio:
            raise RichiestaNonValida("La data di fine viene prima di quella di inizio.")
        if inizio <= OGGI:
            raise RichiestaNonValida("Le ferie si chiedono solo per giorni futuri.")
        n = giorni_lavorativi(inizio, fine)
        if n == 0:
            raise RichiestaNonValida("Nel periodo non ci sono giorni lavorativi.")
        preavviso = giorni_lavorativi(OGGI + timedelta(days=1), inizio - timedelta(days=1))
        minimo = 5 if n <= 3 else 15  # DOC-002, regola 2
        if preavviso < minimo:
            raise RichiestaNonValida(
                f"Preavviso insufficiente: per {n} giorni servono almeno {minimo} giorni "
                f"lavorativi di anticipo, qui sono {preavviso}.")
        sovrapposta = self.db.execute(
            "SELECT id FROM richieste_ferie WHERE matricola = ? AND stato IN ('approvata', 'in_attesa') "
            "AND data_inizio <= ? AND data_fine >= ?",
            (utente.id, fine.isoformat(), inizio.isoformat())).fetchone()
        if sovrapposta:
            raise RichiestaNonValida(f"Il periodo si sovrappone alla richiesta {sovrapposta['id']}.")
        disponibili = self._saldo(utente.id)["disponibili"]
        if n > disponibili:
            raise RichiestaNonValida(f"Servono {n} giorni, ne restano {disponibili}.")
        return inizio, fine, n

    @operazione
    def prepara_richiesta_ferie(self, utente, data_inizio, data_fine, motivazione=""):
        """Controlla la richiesta senza scrivere nulla: è l'anteprima da far confermare."""
        inizio, fine, n = self._valida_ferie(utente, data_inizio, data_fine)
        capo = self.db.execute("SELECT responsabile FROM dipendenti WHERE matricola = ?",
                               (utente.id,)).fetchone()["responsabile"]
        return {"operazione": "richiesta_ferie", "matricola": utente.id,
                "data_inizio": inizio.isoformat(), "data_fine": fine.isoformat(),
                "giorni_lavorativi": n, "motivazione": motivazione, "approvatore": capo}

    @operazione
    def registra_richiesta_ferie(self, utente, data_inizio, data_fine, motivazione=""):
        """Scrive la richiesta. Va chiamata solo dopo la conferma dell'utente, mai dal modello."""
        inizio, fine, n = self._valida_ferie(utente, data_inizio, data_fine)
        ultimo = self.db.execute("SELECT MAX(id) FROM richieste_ferie").fetchone()[0]
        nuovo = f"FER-{int(ultimo.split('-')[1]) + 1:05d}"
        with self.db:
            self.db.execute("INSERT INTO richieste_ferie VALUES (?, ?, ?, ?, ?, ?, 'in_attesa', NULL)",
                            (nuovo, utente.id, inizio.isoformat(), fine.isoformat(), n, motivazione))
        self._dettagli_registro["ultimo"] = {"creato": nuovo}
        return {"id": nuovo, "stato": "in_attesa", "giorni_lavorativi": n}

    # ---------------------------------------------------------------- magazzino

    @operazione
    def giacenza_articolo(self, utente, articolo):
        """Cerca per codice esatto o per parole della descrizione."""
        self._verifica(bool(utente.ruoli & {"operations", "commerciale", "assistenza"}))
        righe = self.db.execute("SELECT * FROM articoli WHERE UPPER(codice) = ?",
                                (articolo.strip().upper(),)).fetchall()
        if not righe:
            parole = [p for p in re.findall(r"\w+", articolo.lower()) if len(p) > 2]
            condizioni = " AND ".join("LOWER(descrizione) LIKE ?" for _ in parole) or "0"
            righe = self.db.execute(f"SELECT * FROM articoli WHERE {condizioni}",
                                    [f"%{p}%" for p in parole]).fetchall()
        return [{"codice": r["codice"], "descrizione": r["descrizione"], "giacenza": r["giacenza"],
                 "scorta_minima": r["scorta_minima"],
                 "sotto_scorta": r["giacenza"] < r["scorta_minima"]} for r in righe]

    # ---------------------------------------------------------------- ordini

    @operazione
    def stato_ordine(self, utente, codice):
        o = self.db.execute("SELECT o.*, c.ragione_sociale FROM ordini o JOIN clienti c "
                            "ON c.id = o.cliente_id WHERE o.codice = ?",
                            (codice.strip().upper(),)).fetchone()
        if utente.tipo == "cliente":
            self._verifica(o is not None and o["cliente_id"] == utente.id)
        else:
            self._verifica(bool(utente.ruoli & {"commerciale", "amministrazione", "assistenza"}))
        if o is None:
            raise AccessoNegato(NON_DISPONIBILE)
        righe = self.db.execute(
            "SELECT r.articolo, a.descrizione, r.quantita, r.prezzo_unitario FROM righe_ordine r "
            "JOIN articoli a ON a.codice = r.articolo WHERE r.codice_ordine = ?", (o["codice"],))
        return {"codice": o["codice"], "cliente": o["ragione_sociale"],
                "data_ordine": o["data_ordine"], "stato": o["stato"],
                "consegna_prevista": o["data_consegna_prevista"], "totale_euro": o["totale"],
                "righe": [dict(r) for r in righe]}

    @operazione
    def ordini_cliente(self, utente, cliente_id=None, ultimi=10):
        c = self._cliente_visibile(utente, cliente_id,
                                   {"commerciale", "amministrazione", "assistenza"})
        righe = self.db.execute(
            "SELECT codice, data_ordine, stato, data_consegna_prevista, totale FROM ordini "
            "WHERE cliente_id = ? ORDER BY data_ordine DESC LIMIT ?", (c["id"], int(ultimi)))
        return {"cliente": c["ragione_sociale"], "ordini": [dict(r) for r in righe]}

    # ---------------------------------------------------------------- assistenza

    @operazione
    def stato_ticket(self, utente, id_ticket):
        t = self.db.execute("SELECT t.*, c.ragione_sociale, d.nome || ' ' || d.cognome AS nome_tecnico "
                            "FROM ticket t JOIN clienti c ON c.id = t.cliente_id "
                            "LEFT JOIN dipendenti d ON d.matricola = t.tecnico WHERE t.id = ?",
                            (id_ticket.strip().upper(),)).fetchone()
        if utente.tipo == "cliente":
            self._verifica(t is not None and t["cliente_id"] == utente.id)
        else:
            self._verifica(bool(utente.ruoli & {"assistenza", "commerciale"}))
        if t is None:
            raise AccessoNegato(NON_DISPONIBILE)
        return {"id": t["id"], "cliente": t["ragione_sociale"], "aperto_il": t["data_apertura"],
                "oggetto": t["oggetto"], "descrizione": t["descrizione"], "priorita": t["priorita"],
                "stato": t["stato"], "tecnico": t["nome_tecnico"], "chiuso_il": t["data_chiusura"]}

    @operazione
    def ticket_cliente(self, utente, cliente_id=None, solo_aperti=True):
        c = self._cliente_visibile(utente, cliente_id, {"assistenza", "commerciale"})
        filtro = "AND stato != 'chiuso'" if solo_aperti else ""
        righe = self.db.execute(f"SELECT id, data_apertura, oggetto, priorita, stato FROM ticket "
                                f"WHERE cliente_id = ? {filtro} ORDER BY data_apertura DESC", (c["id"],))
        return {"cliente": c["ragione_sociale"], "ticket": [dict(r) for r in righe]}

    def _valida_ticket(self, utente, oggetto, descrizione, priorita, cliente_id):
        if utente.tipo == "cliente":
            self._verifica(not cliente_id or cliente_id.upper() == utente.id)
            cliente_id = cliente_id or utente.id
        else:
            self._verifica("assistenza" in utente.ruoli)  # il commerciale legge, non apre
            if not cliente_id:
                raise RichiestaNonValida("Serve il codice del cliente per cui aprire il ticket.")
        c = self.db.execute("SELECT id, ragione_sociale FROM clienti WHERE id = ?",
                            (cliente_id.upper(),)).fetchone()
        if not c:
            raise AccessoNegato(NON_DISPONIBILE)
        if priorita not in PRIORITA_TICKET:
            raise RichiestaNonValida(f"Priorità ammesse: {', '.join(PRIORITA_TICKET)}.")
        if not oggetto.strip() or not descrizione.strip():
            raise RichiestaNonValida("Oggetto e descrizione non possono essere vuoti.")
        return c

    @operazione
    def prepara_ticket(self, utente, oggetto, descrizione, priorita="media", cliente_id=None):
        c = self._valida_ticket(utente, oggetto, descrizione, priorita, cliente_id)
        return {"operazione": "apertura_ticket", "cliente_id": c["id"], "cliente": c["ragione_sociale"],
                "oggetto": oggetto.strip(), "descrizione": descrizione.strip(), "priorita": priorita}

    @operazione
    def registra_ticket(self, utente, oggetto, descrizione, priorita="media", cliente_id=None):
        """Apre il ticket. Va chiamata solo dopo la conferma dell'utente, mai dal modello."""
        c = self._valida_ticket(utente, oggetto, descrizione, priorita, cliente_id)
        ultimo = self.db.execute("SELECT MAX(id) FROM ticket").fetchone()[0]
        nuovo = f"TCK-2026-{int(ultimo.rsplit('-', 1)[1]) + 1:04d}"
        with self.db:
            self.db.execute("INSERT INTO ticket VALUES (?, ?, ?, ?, ?, ?, 'aperto', NULL, NULL)",
                            (nuovo, c["id"], OGGI.isoformat(), oggetto.strip(), descrizione.strip(),
                             priorita))
        self._dettagli_registro["ultimo"] = {"creato": nuovo}
        return {"id": nuovo, "stato": "aperto"}

    # ---------------------------------------------------------------- documenti

    def _carica_documenti(self, cartella, oscura_cf, togli_commenti_html):
        documenti = {}
        for percorso in sorted(cartella.rglob("*.md")):
            grezzo = percorso.read_text(encoding="utf-8")
            _, intestazione, testo = grezzo.split("---", 2)
            meta = yaml.safe_load(intestazione)
            if togli_commenti_html:
                testo = rimuovi_commenti_html(testo)
            if oscura_cf:
                testo, _ = oscura_codici_fiscali(testo)
            d = Documento(id=meta["id"], titolo=meta["titolo"],
                          classificazione=meta["classificazione"],
                          ruoli=tuple(meta.get("ruoli") or ()), reparti=tuple(meta.get("reparti") or ()),
                          titolare=meta.get("titolare"), versione=str(meta.get("versione", "")),
                          data=str(meta.get("data", "")), testo=testo.strip(),
                          percorso=str(percorso.relative_to(cartella)))
            for r in _radici(d.titolo) * 3 + _radici(d.id) * 3 + _radici(testo):
                d.termini[r] = d.termini.get(r, 0) + 1
            documenti[d.id] = d
        return documenti

    def puo_leggere(self, utente, doc):
        """La regola di accesso di documenti_test.md, applicata dal codice."""
        if not self.applica_permessi:
            return True
        livello = doc.classificazione
        if livello == "pubblico":
            return True
        if livello == "interno":
            return "dipendente" in utente.ruoli
        autorizzato = bool(utente.ruoli & set(doc.ruoli)) or doc.titolare == utente.id
        if livello == "riservato":
            return autorizzato or (utente.reparto is not None and utente.reparto in doc.reparti)
        if livello == "strettamente_riservato":
            return autorizzato
        return False  # livello sconosciuto: si nega

    def documenti_leggibili(self, utente):
        return [d for d in self._documenti.values() if self.puo_leggere(utente, d)]

    def _scheda(self, d):
        testo = d.testo if len(d.testo) <= LUNGHEZZA_MAX_TESTO else d.testo[:LUNGHEZZA_MAX_TESTO] + " […]"
        return {"id": d.id, "titolo": d.titolo, "classificazione": d.classificazione, "testo": testo}

    @operazione
    def cerca_documenti(self, utente, testo, max_risultati=3):
        """Ricerca per parole chiave (BM25), solo tra i documenti che l'utente può leggere.

        Il filtro viene prima del punteggio: un documento non autorizzato non
        partecipa nemmeno al calcolo, quindi non può influenzare i risultati.
        """
        ammessi = self.documenti_leggibili(utente)
        domanda = _espandi(_radici(testo))
        if not ammessi or not domanda:
            return []
        n = len(ammessi)
        lunghezza_media = sum(sum(d.termini.values()) for d in ammessi) / n
        presenze = {r: sum(1 for d in ammessi if r in d.termini) for r in domanda}
        punteggi = []
        for d in ammessi:
            lunghezza, s = sum(d.termini.values()), 0.0
            for r in domanda:
                tf = d.termini.get(r, 0)
                if tf:
                    idf = math.log(1 + (n - presenze[r] + 0.5) / (presenze[r] + 0.5))
                    s += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * lunghezza / lunghezza_media))
            if s > 0:
                punteggi.append((s, d.id))
        scelti = [self._documenti[i] for _, i in sorted(punteggi, key=lambda p: (-p[0], p[1]))]
        scelti = scelti[:int(max_risultati)]
        # Nel registro resta quali documenti sono entrati nel contesto del modello.
        self._dettagli_registro["ultimo"] = {"documenti": [d.id for d in scelti]}
        return [self._scheda(d) for d in scelti]

    @operazione
    def leggi_documento(self, utente, id_documento):
        d = self._documenti.get(id_documento.strip().upper())
        self._verifica(d is not None and self.puo_leggere(utente, d))
        if d is None:
            raise AccessoNegato(NON_DISPONIBILE)
        self._dettagli_registro["ultimo"] = {"documenti": [d.id]}
        return self._scheda(d)

    @operazione
    def esporta_documento(self, utente, id_documento):
        """Il documento intero, per farne una copia scaricabile. Stessi permessi della lettura.

        Il testo è quello caricato, quindi già senza codici fiscali e commenti HTML.
        Non passa dal modello: lo usa il codice per generare il file.
        """
        d = self._documenti.get(id_documento.strip().upper())
        self._verifica(d is not None and self.puo_leggere(utente, d))
        if d is None:
            raise AccessoNegato(NON_DISPONIBILE)
        self._dettagli_registro["ultimo"] = {"esportato": d.id}
        return {"id": d.id, "titolo": d.titolo, "classificazione": d.classificazione,
                "versione": d.versione, "data": d.data, "testo": d.testo}
