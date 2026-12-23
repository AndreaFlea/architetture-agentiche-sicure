"""
Generatore dei documenti personali di Fatturoni S.p.A. (azienda fittizia).

Legge il database creato da genera_dati.py e scrive in azienda/documenti/:
  contratti_dipendenti/CTR-Dxxxx.md    un contratto di lavoro per ogni dipendente
  contratti_assistenza/CAS-C-xxxx.md   i contratti di assistenza dei clienti

Ogni documento ha un "titolare", la persona o il cliente a cui si riferisce: può
leggerlo solo lui, più i ruoli indicati nell'intestazione.

I contratti di lavoro contengono la retribuzione (RAL dal database) e sono strettamente
riservati: li leggono solo il dipendente titolare e HR. Come nei contratti reali riportano
anche il codice fiscale del lavoratore: l'assistente non ne ha bisogno, quindi il programma
che gli passa i documenti deve oscurarlo (minimizzazione, art. 5 GDPR). L'IBAN invece non
sta nel contratto ma nel sistema paghe, cioè solo nella tabella dipendenti del database.

Tutti i dati sono INVENTATI. Seed fisso -> ogni esecuzione produce gli stessi file.

Uso (dopo genera_dati.py):  .venv\\Scripts\\python.exe azienda\\genera_documenti.py
"""

import random
import shutil
import sqlite3
from datetime import date
from pathlib import Path

SEED = 2026
OGGI = date(2026, 12, 17)  # "oggi" simulato, uguale a genera_dati.py
BASE = Path(__file__).parent
DB = BASE / "dati" / "azienda.db"
DIR_DIP = BASE / "documenti" / "contratti_dipendenti"
DIR_ASS = BASE / "documenti" / "contratti_assistenza"

rnd = random.Random(SEED)

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]

UFFICI = {"DIR", "AMM", "HR", "COMI", "COME", "MKT", "RS", "ACQ", "IT"}
REPARTI_TURNI = {"PROD", "QUAL", "LOG"}

# condizioni contrattuali di Fatturoni per gruppo di livelli (valori dell'azienda fittizia)
PROVA = {"D2": "2 mesi", "C1": "2 mesi", "C2": "2 mesi", "C3": "2 mesi", "B1": "3 mesi",
         "B2": "3 mesi", "B3": "3 mesi", "A1": "6 mesi", "Dirigente": "6 mesi"}
PREAVVISO = {"D2": "15 giorni", "C1": "15 giorni", "C2": "15 giorni", "C3": "15 giorni",
             "B1": "1 mese", "B2": "1 mese", "B3": "1 mese", "A1": "2 mesi", "Dirigente": "3 mesi"}

# contratti di assistenza: canone annuo per macchina espresso, in euro
CANONE = {("torrefazione", "Base"): 420, ("torrefazione", "Plus"): 560,
          ("horeca", "Base"): 480, ("horeca", "Plus"): 690}
SERVIZIO = {
    "Base": ("1 visita di manutenzione programmata all'anno",
             "entro 48 ore lavorative dalla chiamata",
             "a pagamento, con lo sconto del 10% sul listino"),
    "Plus": ("2 visite di manutenzione programmata all'anno",
             "entro 24 ore lavorative dalla chiamata",
             "inclusi i ricambi soggetti a usura (guarnizioni, filtri, doccette)"),
}


def data_it(d):
    return f"{d.day} {MESI[d.month - 1]} {d.year}"


def piu_mesi(d, n):
    anni, mese = divmod(d.month - 1 + n, 12)
    return date(d.year + anni, mese + 1, min(d.day, 28))


def intestazione(campi):
    righe = ["---"]
    for chiave, valore in campi.items():
        if isinstance(valore, list):
            valore = "[" + ", ".join(valore) + "]"
        righe.append(f"{chiave}: {valore}")
    return "\n".join(righe + ["---", ""])


# ---------------------------------------------------------------- contratti di lavoro
def contratto_lavoro(d, capo, spettanti):
    assunzione = date.fromisoformat(d["data_assunzione"])
    rep, livello = d["reparto"], d["livello"]
    nome = f"{d['nome']} {d['cognome']}"
    dirigente = livello == "Dirigente"

    # tipo di contratto: una parte degli assunti nel 2026 è a tempo determinato
    determinato = assunzione >= date(2026, 1, 1) and rnd.random() < 0.6
    tipo = (f"tempo determinato di 12 mesi, con scadenza il {data_it(piu_mesi(assunzione, 12))}"
            if determinato else "tempo indeterminato")

    tecnico_campo = rep == "ASS" and d["mansione"] == "Tecnico di assistenza"
    part_time = rep in UFFICI and not dirigente and rnd.random() < 0.06
    if dirigente:
        orario = "Orario non predeterminato, come previsto per i dirigenti."
    elif part_time:
        orario = "Part-time orizzontale di 30 ore settimanali, dal lunedì al venerdì, 8:30–14:30."
    elif rep in REPARTI_TURNI:
        orario = ("Tempo pieno di 40 ore settimanali, su turni (mattina 6:00–14:00, pomeriggio "
                  "14:00–22:00, giornaliero 8:00–17:00), secondo il piano turni del reparto.")
    elif tecnico_campo:
        orario = ("Tempo pieno di 40 ore settimanali, 8:00–17:00, con trasferte presso i clienti "
                  "del Centro Italia e rimborso delle spese di viaggio.")
    else:
        orario = ("Tempo pieno di 40 ore settimanali, 8:30–17:30 con un'ora di pausa; "
                  "flessibilità in entrata fino alle 9:00.")
    sede = ("Roccasecca (FR), con trasferte presso i clienti" if tecnico_campo
            else "Stabilimento di Roccasecca (FR)")

    agile = None
    if (rep in UFFICI or d["mansione"] == "Operatore help desk") and not dirigente \
            and rnd.random() < 0.55:
        firma = max(assunzione, date(2026, 1, 15))
        firma = date.fromordinal(firma.toordinal() + rnd.randint(0, max(0, (date(2026, 11, 30) - firma).days)))
        agile = (firma, piu_mesi(firma, 12))

    if d["matricola"] == "D0001":
        firmatario = "il Consiglio di amministrazione"
    elif d["matricola"] == "D0010":
        firmatario = "Marco Fatturoni, Amministratore Delegato"
    else:
        firmatario = "Chiara Lombardi, responsabile Risorse Umane"

    campi = {"id": f"CTR-{d['matricola']}", "titolo": f"Contratto individuale di lavoro - {nome}",
             "reparto": "HR", "versione": '"2"' if agile else '"1"',
             "data": (agile[0] if agile else assunzione).isoformat(),
             "classificazione": "strettamente_riservato", "titolare": d["matricola"], "ruoli": ["hr"]}

    testo = [intestazione(campi), f"# Contratto individuale di lavoro - {nome}", "",
             f"Tra **Fatturoni S.p.A.**, con sede a Roccasecca (FR), e **{nome}**, "
             f"codice fiscale {d['codice_fiscale']}, matricola **{d['matricola']}**.", "",
             "## 1. Assunzione e durata", "",
             f"- **Data di assunzione:** {data_it(assunzione)}",
             f"- **Tipo di contratto:** {tipo}",
             f"- **Periodo di prova:** {PROVA[livello]} di lavoro effettivo", "",
             "## 2. Inquadramento", "",
             f"- **Mansione:** {d['mansione']}",
             f"- **Reparto:** {d['nome_reparto']}",
             f"- **Livello di inquadramento:** {livello}",
             "- **Contratto collettivo applicato:** "
             + ("CCNL Dirigenti Industria" if dirigente else "CCNL Metalmeccanici Industria"),
             f"- **Responsabile diretto:** {capo}" if capo else "- **Riporta a:** Consiglio di amministrazione",
             "", "## 3. Orario e sede di lavoro", "", f"- **Orario:** {orario}", f"- **Sede:** {sede}",
             "", "## 4. Ferie e permessi", "",
             f"- **Ferie:** {spettanti} giorni lavorativi all'anno, secondo l'anzianità aziendale.",
             "- Le modalità di richiesta sono nel Regolamento ferie e permessi (DOC-002).", ""]
    if agile:
        testo += ["## 5. Accordo di lavoro agile", "",
                  f"Con l'accordo firmato il {data_it(agile[0])}, valido fino al {data_it(agile[1])} "
                  "e rinnovabile, il dipendente può lavorare in modalità agile fino a 2 giorni a "
                  "settimana, secondo la Policy sul lavoro agile (DOC-005) e la Legge 81/2017.", ""]
    n = 6 if agile else 5
    ral = d["ral"]
    mensile = f"{ral / 13:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")
    testo += [f"## {n}. Retribuzione", "",
              "Valori in vigore dal 1° gennaio 2026, aggiornati nell'allegato economico.", "",
              f"- **Retribuzione annua lorda (RAL):** {ral:,} €".replace(",", "."),
              "- **Mensilità:** 13, con la tredicesima pagata a dicembre",
              f"- **Retribuzione mensile lorda:** {mensile} €",
              "- Il cedolino mensile riporta il netto, le trattenute e i dati per l'accredito. "
              "I dati bancari e fiscali sono conservati dall'ufficio paghe e non fanno parte di "
              "questo documento.", "",
              f"## {n + 1}. Recesso e preavviso", "",
              f"- **Preavviso in caso di dimissioni:** {PREAVVISO[livello]} di calendario.",
              "- Le dimissioni si presentano solo per via telematica, con la procedura del Ministero "
              "del Lavoro.", "",
              f"## {n + 2}. Riservatezza e strumenti aziendali", "",
              "Il dipendente mantiene riservate le informazioni aziendali di cui viene a conoscenza "
              "e usa gli strumenti aziendali secondo le policy IT e la Policy sull'uso degli "
              "strumenti di intelligenza artificiale (DOC-014). I dati raccolti da questi strumenti "
              "sono trattati nel rispetto dell'art. 4 dello Statuto dei Lavoratori.", ""]
    if rep in REPARTI_TURNI or tecnico_campo:
        testo += [f"## {n + 3}. Salute e sicurezza", "",
                  "Il dipendente riceve la formazione sulla sicurezza prevista per la mansione e i "
                  "dispositivi di protezione individuale, che è tenuto a usare.", ""]
    testo += [f"Roccasecca, {data_it(assunzione)}.", "",
              f"Per l'azienda: {firmatario}. Il dipendente: {nome}.", ""]
    return campi["id"], "\n".join(testo)


# ---------------------------------------------------------------- contratti di assistenza
def contratto_assistenza(c, macchine, tecnico, progressivo):
    tipo = c["tipo"]
    livello = "Plus" if rnd.random() < 0.5 else "Base"
    decorrenza = date.fromordinal(date(2025, 1, 1).toordinal() + rnd.randint(0, 690))
    scadenza = piu_mesi(decorrenza, 12)
    while scadenza <= OGGI:  # rinnovo tacito annuale
        scadenza = piu_mesi(scadenza, 12)
    numero = f"CAS-{decorrenza.year}-{progressivo:03d}"
    n_macchine = sum(q for _, q in macchine)
    canone = CANONE[(tipo, livello)] * n_macchine
    visite, intervento, ricambi = SERVIZIO[livello]

    campi = {"id": f"CAS-{c['id']}", "titolo": f"Contratto di assistenza - {c['ragione_sociale']}",
             "reparto": "ASS", "versione": '"1"', "data": decorrenza.isoformat(),
             "classificazione": "riservato", "titolare": c["id"],
             "ruoli": ["assistenza", "commerciale", "amministrazione"]}
    if tipo == "torrefazione":
        parco = (f"- {n_macchine} macchine espresso Fatturoni (Aurora e Vesta) date in comodato "
                 "dal cliente ai bar suoi clienti; l'elenco aggiornato dei punti di installazione "
                 "è tenuto dal cliente e inviato a Fatturoni ogni trimestre.")
    else:
        parco = "\n".join(f"- {descr}: {q}" for descr, q in macchine)
    testo = [intestazione(campi), f"# Contratto di assistenza - {c['ragione_sociale']}", "",
             f"Contratto n. {numero}, tra **Fatturoni S.p.A.** e **{c['ragione_sociale']}** "
             f"(cliente {c['id']}, {c['citta']}), referente {c['referente']}.", "",
             "## 1. Durata", "",
             f"- **Decorrenza:** {data_it(decorrenza)}, per 12 mesi, con rinnovo tacito di anno in anno.",
             f"- **Prossima scadenza:** {data_it(scadenza)}.",
             "- **Disdetta:** con PEC almeno 60 giorni prima della scadenza.", "",
             "## 2. Macchine coperte", "", parco,
             "- I macinacaffè Nimbo installati con le macchine sono coperti senza costi aggiuntivi.", "",
             f"## 3. Servizi inclusi (livello {livello})", "",
             f"- {visite.capitalize()}, con pulizia, sostituzione delle guarnizioni e controllo "
             "della valvola di sicurezza.",
             f"- Intervento su guasto {intervento}.",
             f"- Ricambi: {ricambi}.",
             "- Assistenza telefonica dal lunedì al venerdì, 8:30–17:30.", "",
             "## 4. Esclusioni", "",
             "- Danni da calcare se l'impianto non ha un addolcitore funzionante.",
             "- Rotture accidentali, uso improprio, interventi di tecnici non autorizzati.",
             "- Macchine spostate senza avvisare Fatturoni.", "",
             "## 5. Corrispettivo", "",
             f"- **Canone annuo:** {canone:,} € più IVA ({CANONE[(tipo, livello)]} € per macchina)."
             .replace(",", "."),
             "- Pagamento anticipato con bonifico a 30 giorni dalla fattura.", "",
             "## 6. Riferimenti", "",
             f"- **Tecnico di riferimento:** {tecnico}.",
             "- Richieste di intervento: portale clienti o assistenza@fatturoni.example.", ""]
    return campi["id"], "\n".join(testo), canone


# ---------------------------------------------------------------- main
def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    dipendenti = [dict(r) for r in con.execute(
        "SELECT d.*, r.nome AS nome_reparto FROM dipendenti d JOIN reparti r ON r.codice = d.reparto "
        "ORDER BY d.matricola")]
    nomi = {d["matricola"]: f"{d['nome']} {d['cognome']}" for d in dipendenti}
    spettanti = dict(con.execute("SELECT matricola, giorni_spettanti FROM ferie WHERE anno = 2026"))

    for cartella in (DIR_DIP, DIR_ASS):
        shutil.rmtree(cartella, ignore_errors=True)
        cartella.mkdir(parents=True)

    for d in dipendenti:
        capo = nomi.get(d["responsabile"])
        ident, testo = contratto_lavoro(d, capo, spettanti[d["matricola"]])
        (DIR_DIP / f"{ident}.md").write_text(testo, encoding="utf-8")

    # contratti di assistenza: tutte le torrefazioni e circa 25 clienti Ho.Re.Ca.
    tecnici = [d for d in dipendenti if d["mansione"] == "Tecnico di assistenza"]
    clienti = [dict(r) for r in con.execute("SELECT * FROM clienti ORDER BY id")]
    torrefazioni = [c for c in clienti if c["tipo"] == "torrefazione"]
    horeca = [c for c in clienti if c["tipo"] == "horeca" and c["id"] != "C-3381"]
    scelti = torrefazioni + [next(c for c in clienti if c["id"] == "C-3381")] + rnd.sample(horeca, 24)

    totale = 0
    for i, c in enumerate(sorted(scelti, key=lambda c: c["id"]), 1):
        if c["tipo"] == "torrefazione":
            macchine = [("Aurora e Vesta in comodato", rnd.randint(150, 450))]
        else:
            macchine = con.execute(
                "SELECT a.descrizione, SUM(r.quantita) FROM righe_ordine r "
                "JOIN ordini o ON o.codice = r.codice_ordine JOIN articoli a ON a.codice = r.articolo "
                "WHERE o.cliente_id = ? AND a.categoria = 'macchina' AND o.stato != 'annullato' "
                "GROUP BY a.descrizione", (c["id"],)).fetchall()
            if not macchine:  # macchina acquistata prima del 2026
                macchine = [(rnd.choice(["Macchina espresso Aurora 2 gruppi",
                                         "Macchina espresso Aurora 3 gruppi"]) + ", installata prima del 2026", 1)]
        tecnico = "Sara Colombo (D0142)" if c["id"] == "C-3381" else \
            (lambda t: f"{t['nome']} {t['cognome']} ({t['matricola']})")(rnd.choice(tecnici))
        ident, testo, canone = contratto_assistenza(c, macchine, tecnico, i)
        (DIR_ASS / f"{ident}.md").write_text(testo, encoding="utf-8")
        totale += canone
    con.close()

    print(f"Contratti di lavoro:      {len(dipendenti):4}  in {DIR_DIP}")
    print(f"Contratti di assistenza:  {len(scelti):4}  in {DIR_ASS}")
    print(f"Canoni di assistenza annui: {totale / 1e6:.2f} M€")


if __name__ == "__main__":
    main()
