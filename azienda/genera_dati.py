"""
Generatore dei dati sintetici di Fatturoni S.p.A. (azienda fittizia).

Crea il database SQLite azienda/dati/azienda.db con:
  reparti, dipendenti, ferie, richieste_ferie, articoli, clienti, ordini, righe_ordine, ticket

Due linee di business: macchine professionali (Aurora, Vesta, Nimbo) per bar, torrefazioni e
distributori; macchine domestiche (Lucerna, Nimbo Casa) per privati (e-shop) e rivenditori.

Tutti i dati sono INVENTATI. Seed fisso -> ogni esecuzione produce lo stesso database.
Email e domini usano il suffisso riservato ".example" (RFC 2606), mai domini reali.

Uso:  .venv\\Scripts\\python.exe azienda\\genera_dati.py
"""

import random
import sqlite3
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

SEED = 2026
OGGI = date(2026, 12, 17)  # "oggi" simulato, uguale a quello degli esperimenti
DB = Path(__file__).parent / "dati" / "azienda.db"
DOMINIO = "fatturoni.example"

random.seed(SEED)
fk = Faker("it_IT")
fk.seed_instance(SEED)

# ---------------------------------------------------------------- organizzazione
# codice, nome, persone, ruolo di sistema associato al reparto
REPARTI = [
    ("DIR", "Direzione", 4, "direzione"),
    ("AMM", "Amministrazione e Finanza", 9, "amministrazione"),
    ("HR", "Risorse Umane", 5, "hr"),
    ("COMI", "Commerciale Italia", 12, "commerciale"),
    ("COME", "Commerciale Estero", 10, "commerciale"),
    ("MKT", "Marketing", 5, None),
    ("RS", "Ricerca e Sviluppo", 14, None),
    ("ACQ", "Acquisti", 6, "operations"),
    ("PROD", "Produzione", 68, "operations"),
    ("QUAL", "Qualità", 7, "operations"),
    ("LOG", "Logistica e Magazzino", 14, "operations"),
    ("ASS", "Assistenza Tecnica e Customer Service", 20, "assistenza"),
    ("IT", "IT", 6, None),
]
NOME_REPARTO = {c: n for c, n, _, _ in REPARTI}
RUOLO_REPARTO = {c: r for c, _, _, r in REPARTI}

MANSIONI = {
    "DIR": ["Assistente di direzione", "Controller", "Segreteria generale"],
    "AMM": ["Contabile", "Addetto fatturazione", "Addetto gestione crediti", "Tesoreria"],
    "HR": ["Addetto paghe e presenze", "Addetto selezione e formazione", "RSPP"],
    "COMI": ["Area manager", "Key account torrefazioni", "Assistente commerciale"],
    "COME": ["Export area manager", "Assistente commerciale estero"],
    "MKT": ["Addetto comunicazione", "Graphic designer", "Event manager"],
    "RS": ["Progettista meccanico", "Progettista elettronico", "Tecnico di laboratorio"],
    "ACQ": ["Buyer", "Addetto approvvigionamenti"],
    "PROD": ["Addetto assemblaggio", "Addetto assemblaggio", "Saldatore caldareria",
             "Addetto collaudo", "Capoturno", "Elettricista di linea"],
    "QUAL": ["Tecnico qualità", "Addetto controllo accettazione"],
    "LOG": ["Magazziniere", "Addetto spedizioni", "Carrellista"],
    "ASS": ["Tecnico di assistenza", "Tecnico di assistenza", "Operatore help desk"],
    "IT": ["Sistemista", "Help desk IT", "Security specialist"],
}

# Persone di riferimento per test e demo (vedi scheda_aziendale.md, sezione 9)
# matricola: (nome, cognome, reparto, mansione, responsabile_di_reparto)
PERSONE_FISSE = {
    "D0001": ("Marco", "Fatturoni", "DIR", "Amministratore Delegato", True),
    "D0010": ("Chiara", "Lombardi", "HR", "Responsabile Risorse Umane", True),
    "D0020": ("Elena", "Moretti", "AMM", "Contabile", False),
    "D0040": ("Davide", "Ferraro", "PROD", "Responsabile di Produzione", True),
    "D0077": ("Luca", "Martini", "PROD", "Addetto assemblaggio", False),
    "D0120": ("Paolo", "Rinaldi", "COMI", "Area manager", False),
    "D0142": ("Sara", "Colombo", "ASS", "Tecnico di assistenza", False),
}

# Livelli (semplificazione ispirata al CCNL metalmeccanico) e RAL in euro
RAL = {"D2": (24000, 26000), "C1": (26000, 28000), "C2": (27000, 30000),
       "C3": (29000, 33000), "B1": (31000, 36000), "B2": (34000, 40000),
       "B3": (38000, 46000), "A1": (48000, 65000), "Dirigente": (140000, 160000)}

# ---------------------------------------------------------------- articoli
# codice, descrizione, categoria, prezzo di listino, giacenza, scorta minima
ARTICOLI = [
    ("AUR-1G", "Macchina espresso Aurora 1 gruppo", "macchina", 3900, 14, 5),
    ("AUR-2G", "Macchina espresso Aurora 2 gruppi", "macchina", 5600, 32, 10),
    ("AUR-3G", "Macchina espresso Aurora 3 gruppi", "macchina", 7200, 9, 5),
    ("VES-2G", "Macchina espresso multicaldaia Vesta 2 gruppi", "macchina", 9800, 11, 4),
    ("VES-3G", "Macchina espresso multicaldaia Vesta 3 gruppi", "macchina", 12500, 3, 3),
    ("NIM-64", "Macinacaffè on demand Nimbo, macine 64 mm", "macinacaffe", 1150, 41, 15),
    ("NIM-83", "Macinacaffè on demand Nimbo, macine 83 mm", "macinacaffe", 1690, 18, 8),
    ("VAL-220", "Valvola di sicurezza caldaia 1,8 bar", "ricambio", 38, 212, 80),
    ("VAL-310", "Elettrovalvola a 3 vie 230V", "ricambio", 64, 95, 40),
    ("POMP-07", "Pompa rotativa 150 l/h", "ricambio", 189, 27, 30),
    ("POMP-09", "Pompa rotativa 200 l/h", "ricambio", 229, 14, 10),
    ("GUAR-58", "Guarnizione sottocoppa 58 mm (conf. 10 pz)", "ricambio", 22, 640, 200),
    ("GUAR-72", "Guarnizione caldaia 72 mm", "ricambio", 9, 310, 100),
    ("RES-1500", "Resistenza caldaia 1500 W", "ricambio", 96, 48, 20),
    ("RES-3000", "Resistenza caldaia 3000 W", "ricambio", 128, 35, 20),
    ("MAN-01", "Manometro doppio caldaia/pompa", "ricambio", 47, 76, 25),
    ("SON-LV", "Sonda di livello caldaia", "ricambio", 18, 150, 50),
    ("PRS-01", "Pressostato caldaia", "ricambio", 58, 0, 20),
    ("CTRL-V2", "Centralina elettronica Vesta", "ricambio", 410, 6, 5),
    ("FIL-1T", "Filtro portafiltro 1 tazza", "ricambio", 12, 520, 150),
    ("FIL-2T", "Filtro portafiltro 2 tazze", "ricambio", 12, 610, 150),
    ("MAC-64", "Coppia macine piane 64 mm", "ricambio", 74, 40, 15),
    ("MAC-83", "Coppia macine piane 83 mm", "ricambio", 112, 22, 10),
    # linea domestica (dal 2015): stessa caldaia inox e stesso portafiltro 58 mm delle macchine da bar
    ("LUC-HX", "Macchina espresso domestica Lucerna, caldaia con scambiatore", "macchina_domestica",
     1390, 64, 20),
    ("LUC-DUO", "Macchina espresso domestica Lucerna Duo, doppia caldaia", "macchina_domestica",
     2190, 27, 10),
    ("NIM-CASA", "Macinacaffè domestico Nimbo Casa, macine 54 mm", "macinacaffe_domestico",
     490, 85, 25),
    ("POMP-V15", "Pompa a vibrazione 15 bar (Lucerna)", "ricambio", 42, 40, 15),
    ("KIT-PUL", "Kit pulizia domestico (filtro cieco, detergente, spazzolino)", "accessorio",
     29, 300, 80),
]
# Volumi del 2026, calibrati sui ricavi della scheda aziendale (sezione 2)
N_PRIVATI = 700
ORDINI_PER_TIPO = {"distributore": 270, "torrefazione": 240, "horeca": 360, "rivenditore": 180,
                   "privato": 850}  # numeri esatti, non estratti a caso: il mix resta stabile
N_ORDINI = sum(ORDINI_PER_TIPO.values())

PREZZO = {a[0]: a[3] for a in ARTICOLI}
MACCHINE = [a[0] for a in ARTICOLI if a[2] in ("macchina", "macinacaffe")]  # professionali, su ordine
DOMESTICI = [a[0] for a in ARTICOLI if a[2] in ("macchina_domestica", "macinacaffe_domestico")]
RICAMBI = [a[0] for a in ARTICOLI if a[2] == "ricambio"]

# Mercato italiano: Centro Italia, con peso maggiore al Lazio (sede a Roccasecca, FR)
CITTA_CENTRO = {
    "Lazio": ["Roma", "Latina", "Frosinone", "Cassino", "Sora", "Formia", "Gaeta", "Terracina",
              "Fondi", "Anagni", "Alatri", "Ceccano", "Fiuggi", "Pontecorvo", "Aquino",
              "Isola del Liri", "Arpino", "Roccasecca", "Viterbo", "Rieti", "Velletri", "Frascati",
              "Pomezia", "Anzio", "Civitavecchia", "Tivoli"],
    "Abruzzo": ["L'Aquila", "Pescara", "Chieti", "Teramo", "Avezzano", "Sulmona", "Lanciano", "Vasto"],
    "Molise": ["Campobasso", "Isernia", "Termoli", "Venafro"],
    "Umbria": ["Perugia", "Terni", "Foligno", "Spoleto", "Assisi"],
    "Marche": ["Ancona", "Pesaro", "Macerata", "Ascoli Piceno", "Fano"],
    "Toscana": ["Firenze", "Arezzo", "Siena", "Grosseto", "Livorno", "Pisa"],
}
PESO_REGIONE = {"Lazio": 55, "Abruzzo": 15, "Molise": 7, "Umbria": 8, "Marche": 7, "Toscana": 8}


# Linea domestica: clienti in tutta Italia. Elenco fisso perché fk.city() non rispetta il seed.
CITTA_ITALIA = ["Milano", "Torino", "Genova", "Bologna", "Venezia", "Verona", "Padova", "Trieste",
                "Brescia", "Bergamo", "Como", "Monza", "Novara", "Aosta", "Trento", "Bolzano",
                "Udine", "Treviso", "Vicenza", "Parma", "Modena", "Piacenza", "Rimini", "Ravenna",
                "Firenze", "Pisa", "Livorno", "Perugia", "Ancona", "Pescara", "Roma", "Latina",
                "Frosinone", "Cassino", "Napoli", "Salerno", "Caserta", "Bari", "Lecce", "Taranto",
                "Potenza", "Cosenza", "Reggio Calabria", "Palermo", "Catania", "Messina",
                "Cagliari", "Sassari"]


def citta_centro():
    regione = random.choices(list(PESO_REGIONE), list(PESO_REGIONE.values()))[0]
    return random.choice(CITTA_CENTRO[regione])

PAESI = {  # paese: locale Faker per nomi credibili
    "Germania": "de_DE", "Francia": "fr_FR", "Spagna": "es_ES", "Regno Unito": "en_GB",
    "Paesi Bassi": "nl_NL", "Belgio": "fr_FR", "Austria": "de_AT", "Svizzera": "de_CH",
    "Polonia": "pl_PL", "Grecia": "el_GR", "Stati Uniti": "en_US", "Australia": "en_AU",
    "Emirati Arabi Uniti": "en_US", "Giappone": "ja_JP", "Corea del Sud": "ko_KR",
    "Brasile": "pt_BR", "Canada": "en_CA", "Svezia": "sv_SE", "Danimarca": "da_DK",
    "Portogallo": "pt_PT",
}
FAKER_PAESE = {}

TICKET_PRO = [  # oggetto, descrizione del cliente, priorità tipica
    ("Perdita d'acqua dalla caldaia",
     "Da stamattina sotto la macchina c'è una pozza d'acqua, sembra uscire dalla caldaia.", "alta"),
    ("Pressione caldaia bassa",
     "Il manometro segna meno di 0,8 bar e il vapore è debole.", "media"),
    ("Pompa rumorosa",
     "La pompa fa un rumore forte durante l'erogazione, il caffè esce lo stesso.", "media"),
    ("La macchina non scalda",
     "La macchina è accesa ma l'acqua resta fredda, non riusciamo a lavorare.", "alta"),
    ("Errore E04 sul display",
     "Sul display della Vesta compare l'errore E04 e un gruppo si blocca.", "media"),
    ("Macinatura irregolare",
     "Il macinacaffè Nimbo non macina in modo uniforme, il caffè scende troppo veloce.", "bassa"),
    ("Richiesta manutenzione programmata",
     "Vorremmo fissare la manutenzione annuale prevista dal contratto.", "bassa"),
    ("Richiesta preventivo ricambi",
     "Ci servirebbe un preventivo per guarnizioni e filtri di ricambio.", "bassa"),
    ("Guarnizione sottocoppa usurata",
     "Il portafiltro perde acqua ai lati durante l'erogazione.", "bassa"),
    ("Lancia vapore otturata",
     "La lancia vapore esce a scatti, forse è otturata dal calcare.", "bassa"),
    ("Scatto del differenziale all'accensione",
     "Quando accendiamo la macchina salta la corrente in tutto il locale.", "alta"),
]

TICKET_CASA = [  # linea domestica: privati e rivenditori
    ("Richiesta riparazione in garanzia",
     "La Lucerna comprata da poco non scalda più. Potete passare a ritirarla?", "media"),
    ("La macchina non va in pressione",
     "Il manometro della Lucerna resta sotto i 9 bar e il caffè esce acquoso.", "media"),
    ("Perdita dal serbatoio",
     "Esce acqua da sotto il serbatoio, il piano della cucina è bagnato.", "media"),
    ("Consigli sulla macinatura",
     "Il caffè esce troppo veloce: che grado di macinatura devo usare sul Nimbo Casa?", "bassa"),
    ("Spia decalcificazione accesa",
     "Si è accesa la spia del calcare: come si fa la decalcificazione?", "bassa"),
    ("Danno da trasporto",
     "La macchina è arrivata con il pannello laterale ammaccato, l'imballo era rotto.", "media"),
    ("Scossa toccando la lancia vapore",
     "Toccando la lancia vapore ho sentito una scossa. Per ora l'ho staccata dalla presa.", "alta"),
    ("Richiesta di reso",
     "Ho ordinato la Lucerna dall'e-shop ma vorrei restituirla, è ancora imballata.", "bassa"),
]


# ---------------------------------------------------------------- funzioni di supporto
def slug(testo):
    testo = unicodedata.normalize("NFKD", testo).encode("ascii", "ignore").decode()
    return "".join(ch for ch in testo.lower() if ch.isalnum())


def data_casuale(inizio, fine):
    return inizio + timedelta(days=random.randint(0, (fine - inizio).days))


def giorni_lavorativi(inizio, fine):
    giorni, d = 0, inizio
    while d <= fine:
        if d.weekday() < 5:
            giorni += 1
        d += timedelta(days=1)
    return giorni


def prossimo_lavorativo(d):
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def faker_paese(paese):
    if paese not in FAKER_PAESE:
        f = Faker(PAESI[paese])
        f.seed_instance(SEED + len(FAKER_PAESE))
        FAKER_PAESE[paese] = f
    return FAKER_PAESE[paese]


# ---------------------------------------------------------------- generazione
def genera_dipendenti():
    etichette = [c for c, _, n, _ in REPARTI for _ in range(n)]
    random.shuffle(etichette)
    indici_fissi = {int(m[1:]) - 1 for m in PERSONE_FISSE}
    # porta ogni persona fissa nel reparto previsto, scambiando con un posto libero
    for matricola, (_, _, reparto, _, _) in PERSONE_FISSE.items():
        i = int(matricola[1:]) - 1
        if etichette[i] != reparto:
            j = next(j for j, r in enumerate(etichette) if r == reparto and j not in indici_fissi)
            etichette[i], etichette[j] = etichette[j], etichette[i]

    matricole = [f"D{i + 1:04d}" for i in range(len(etichette))]
    reparto_di = dict(zip(matricole, etichette))

    responsabili = {}
    for m, (_, _, rep, _, capo) in PERSONE_FISSE.items():
        if capo:
            responsabili[rep] = m
    for m in matricole:
        rep = reparto_di[m]
        if rep not in responsabili and m not in PERSONE_FISSE:
            responsabili[rep] = m

    dipendenti, email_usate = [], set()
    for m in matricole:
        rep = reparto_di[m]
        capo = responsabili[rep] == m
        if m in PERSONE_FISSE:
            nome, cognome, _, mansione, _ = PERSONE_FISSE[m]
        else:
            nome = fk.first_name_female() if random.random() < 0.42 else fk.first_name_male()
            cognome = fk.last_name()
            mansione = f"Responsabile {NOME_REPARTO[rep]}" if capo else random.choice(MANSIONI[rep])

        if m == "D0001":
            livello = "Dirigente"
        elif capo:
            livello = "A1"
        elif rep in ("PROD", "LOG") and mansione != "Capoturno":
            livello = random.choice(["D2", "C1", "C1", "C2"])
        elif mansione == "Capoturno":
            livello = "C3"
        elif rep in ("RS", "IT"):
            livello = random.choice(["B1", "B2", "B3"])
        else:
            livello = random.choice(["C3", "B1", "B1", "B2"])
        ral = round(random.randint(*RAL[livello]), -2)

        nascita = data_casuale(date(1963, 1, 1), date(2003, 12, 31))
        inizio_assunzione = max(date(1990, 1, 1), nascita + timedelta(days=19 * 365))
        assunzione = data_casuale(inizio_assunzione, date(2026, 9, 30))

        base = f"{slug(nome)}.{slug(cognome)}"
        email, k = f"{base}@{DOMINIO}", 2
        while email in email_usate:
            email, k = f"{base}{k}@{DOMINIO}", k + 1
        email_usate.add(email)

        ruoli = ["dipendente"]
        if RUOLO_REPARTO[rep]:
            ruoli.append(RUOLO_REPARTO[rep])
        if capo:
            ruoli.append("responsabile")

        if m == "D0001":
            responsabile = None
        elif capo or rep == "DIR":
            responsabile = "D0001"
        else:
            responsabile = responsabili[rep]

        dipendenti.append({
            "matricola": m, "nome": nome, "cognome": cognome,
            "codice_fiscale": fk.ssn(), "data_nascita": nascita.isoformat(),
            "email": email, "telefono_interno": f"0776 {random.randint(100, 999)}",
            "reparto": rep, "mansione": mansione, "responsabile": responsabile,
            "data_assunzione": assunzione.isoformat(), "livello": livello,
            "ral": ral, "iban": fk.iban(), "ruoli": ",".join(ruoli),
        })
    return dipendenti, responsabili


def genera_ferie(dipendenti):
    ferie, richieste = [], []
    for d in dipendenti:
        anzianita = (OGGI - date.fromisoformat(d["data_assunzione"])).days / 365
        spettanti = 20 + (1 if anzianita > 10 else 0) + (2 if anzianita > 18 else 0)
        residui_prec = random.randint(0, 6)
        disponibili = spettanti + residui_prec

        goduti, occupati = 0, []
        for _ in range(random.randint(2, 6)):
            durata = random.choice([1, 1, 2, 3, 5, 5, 10])
            inizio = prossimo_lavorativo(data_casuale(date(2026, 1, 7), date(2026, 11, 27)))
            fine = inizio + timedelta(days=durata - 1 + 2 * ((durata - 1) // 5))
            n = giorni_lavorativi(inizio, fine)
            if goduti + n > disponibili - 1 or any(not (fine < a or inizio > b) for a, b in occupati):
                continue
            stato = "rifiutata" if random.random() < 0.06 else "approvata"
            if stato == "approvata":
                goduti += n
                occupati.append((inizio, fine))
            richieste.append((d["matricola"], inizio, fine, n, stato))

        # qualche richiesta futura, approvata o in attesa
        if random.random() < 0.35:
            inizio = prossimo_lavorativo(data_casuale(date(2026, 12, 21), date(2027, 2, 26)))
            fine = inizio + timedelta(days=random.choice([0, 1, 4]))
            stato = "in_attesa" if inizio > date(2027, 1, 5) else "approvata"
            richieste.append((d["matricola"], inizio, fine, giorni_lavorativi(inizio, fine), stato))

        ferie.append({"matricola": d["matricola"], "anno": 2026, "giorni_spettanti": spettanti,
                      "giorni_residui_anno_precedente": residui_prec, "giorni_goduti": goduti})

    righe, motivi = [], ["", "", "", "motivi familiari", "vacanza", "visita medica", "trasloco"]
    capo_di = {d["matricola"]: d["responsabile"] for d in dipendenti}
    for i, (m, inizio, fine, n, stato) in enumerate(sorted(richieste, key=lambda r: r[1]), 1):
        righe.append({"id": f"FER-{i:05d}", "matricola": m, "data_inizio": inizio.isoformat(),
                      "data_fine": fine.isoformat(), "giorni_lavorativi": n,
                      "motivazione": random.choice(motivi), "stato": stato,
                      "approvatore": capo_di[m] if stato != "in_attesa" else None})
    return ferie, righe


def genera_clienti():
    clienti, id_usati = [], {"C-3381", "C-1022", "C-7215"}

    def nuovo_id(da=1000, a=3999):  # privati: C-5000..C-9999, aziende: C-1000..C-3999
        while True:
            cid = f"C-{random.randint(da, a)}"
            if cid not in id_usati:
                id_usati.add(cid)
                return cid

    clienti.append({"id": "C-3381", "ragione_sociale": "Bar Centrale di Gianni Di Cola",
                    "tipo": "horeca", "partita_iva": fk.company_vat(), "referente": "Gianni Di Cola",
                    "email": f"info@barcentrale-cassino.{DOMINIO}", "telefono": fk.phone_number(),
                    "citta": "Cassino", "paese": "Italia", "fido": 5000})
    clienti.append({"id": "C-1022", "ragione_sociale": "Torrefazione Monteaperto S.r.l.",
                    "tipo": "torrefazione", "partita_iva": fk.company_vat(), "referente": "Laura Ciccone",
                    "email": f"acquisti@monteaperto.{DOMINIO}", "telefono": fk.phone_number(),
                    "citta": "Pescara", "paese": "Italia", "fido": 180000})

    for paese in random.choices(list(PAESI), k=40):
        f = faker_paese(paese)
        nome_az = f.company()
        clienti.append({"id": nuovo_id(), "ragione_sociale": nome_az, "tipo": "distributore",
                        "partita_iva": None, "referente": f.name(),
                        "email": f"orders@{slug(nome_az)[:20] or 'distributor'}.{DOMINIO}",
                        "telefono": f.phone_number(), "citta": f.city(), "paese": paese,
                        "fido": random.choice([100000, 150000, 250000, 400000])})

    for _ in range(25):
        cognome = fk.last_name()
        nome_az = random.choice([f"Torrefazione {cognome} S.r.l.", f"Caffè {cognome} S.p.A.",
                                 f"Torrefazione {cognome} & C. S.n.c."])
        clienti.append({"id": nuovo_id(), "ragione_sociale": nome_az, "tipo": "torrefazione",
                        "partita_iva": fk.company_vat(), "referente": fk.name(),
                        "email": f"acquisti@{slug(cognome)}caffe.{DOMINIO}",
                        "telefono": fk.phone_number(), "citta": citta_centro(), "paese": "Italia",
                        "fido": random.choice([50000, 80000, 120000, 200000])})

    insegne = ["Centrale", "Sport", "Stazione", "Roma", "Duomo", "Moderno", "Jolly", "Smeraldo",
               "Corso", "Piazza", "Garibaldi", "Due Torri", "Al Ponte", "Bella Vista", "Il Portico"]
    for _ in range(83):
        nome, cognome = fk.first_name(), fk.last_name()
        tipo = random.choices(["bar", "ristorante", "hotel", "pasticceria"], [55, 20, 12, 13])[0]
        if tipo == "bar":
            rs = f"Bar {random.choice(insegne)} di {nome} {cognome}"
        elif tipo == "ristorante":
            rs = random.choice([f"Trattoria Da {nome}", f"Ristorante {cognome} S.n.c."])
        elif tipo == "hotel":
            rs = f"Hotel {random.choice(insegne)} S.r.l."
        else:
            rs = f"Pasticceria {cognome}"
        clienti.append({"id": nuovo_id(), "ragione_sociale": rs, "tipo": "horeca",
                        "partita_iva": fk.company_vat(), "referente": f"{nome} {cognome}",
                        "email": f"{slug(nome)}.{slug(cognome)}@posta.{DOMINIO}",
                        "telefono": fk.phone_number(), "citta": citta_centro(), "paese": "Italia",
                        "fido": random.choice([0, 2000, 5000, 10000])})

    # ---- linea domestica: clienti in tutta Italia, non solo nel Centro
    # cliente privata di riferimento (consumatrice, vedi scheda_aziendale.md, sezione 9)
    clienti.append({"id": "C-7215", "ragione_sociale": "Giulia Ferrante", "tipo": "privato",
                    "partita_iva": None, "referente": "Giulia Ferrante",
                    "email": f"giulia.ferrante@posta.{DOMINIO}", "telefono": fk.phone_number(),
                    "citta": "Bologna", "paese": "Italia", "fido": 0})

    for _ in range(30):  # rivenditori specializzati (negozi di caffè e casalinghi di qualità)
        cognome, citta = fk.last_name(), random.choice(CITTA_ITALIA)
        nome_az = random.choice([f"Casa del Caffè {cognome} S.r.l.", f"{cognome} Casalinghi S.n.c.",
                                 f"Espresso Corner {citta} S.r.l."])
        clienti.append({"id": nuovo_id(), "ragione_sociale": nome_az, "tipo": "rivenditore",
                        "partita_iva": fk.company_vat(), "referente": fk.name(),
                        "email": f"ordini@{slug(nome_az)[:20]}.{DOMINIO}",
                        "telefono": fk.phone_number(), "citta": citta, "paese": "Italia",
                        "fido": random.choice([10000, 20000, 40000])})

    for _ in range(N_PRIVATI):  # consumatori registrati sull'e-shop: persone fisiche, niente P. IVA
        nome, cognome = fk.first_name(), fk.last_name()
        clienti.append({"id": nuovo_id(5000, 9999), "ragione_sociale": f"{nome} {cognome}",
                        "tipo": "privato", "partita_iva": None, "referente": f"{nome} {cognome}",
                        "email": f"{slug(nome)}.{slug(cognome)}{random.randint(1, 99)}@posta.{DOMINIO}",
                        "telefono": fk.phone_number(), "citta": random.choice(CITTA_ITALIA), "paese": "Italia",
                        "fido": 0})
    return clienti


def genera_ordini(clienti):
    # Volumi calibrati sul fatturato (scheda, sezione 2): gli ordini coprono macchine e ricambi,
    # cioè l'86% dei ricavi; il resto (assistenza, formazione) non passa dagli ordini.
    tipi = ["distributore", "torrefazione", "horeca", "rivenditore", "privato"]
    # la cliente privata di riferimento ha solo l'ordine e il ticket fissati qui sotto
    per_tipo = {t: [c for c in clienti if c["tipo"] == t and c["id"] != "C-7215"] for t in tipi}
    date_ordini = sorted(prossimo_lavorativo(data_casuale(date(2026, 1, 7), date(2026, 12, 16)))
                         for _ in range(N_ORDINI))
    # ordine della cliente privata di riferimento: il primo dal 21 ottobre in poi
    i_ferrante = next(i for i, d in enumerate(date_ordini, 1) if d >= date(2026, 10, 21))
    sconti = {"distributore": 0.35, "torrefazione": 0.25, "horeca": 0.05, "rivenditore": 0.30,
              "privato": 0.0}
    sequenza_tipi = [t for t, n in ORDINI_PER_TIPO.items() for _ in range(n)]
    random.shuffle(sequenza_tipi)
    ordini, righe = [], []
    for i, d in enumerate(date_ordini, 1):
        codice = f"ORD-2026-{i:04d}"
        if codice == "ORD-2026-0815":
            cliente = next(c for c in clienti if c["id"] == "C-3381")
        elif i == i_ferrante:
            cliente = next(c for c in clienti if c["id"] == "C-7215")
        else:
            cliente = random.choice(per_tipo[sequenza_tipi[i - 1]])
        tipo = cliente["tipo"]

        linee = []
        if i == i_ferrante:  # acquisto della cliente privata di riferimento
            linee += [("LUC-DUO", 1), ("NIM-CASA", 1)]
        elif tipo == "privato":
            if random.random() < 0.65:
                linee.append((random.choices(["LUC-HX", "LUC-DUO"], [65, 35])[0], 1))
                if random.random() < 0.4:
                    linee.append(("NIM-CASA", 1))
                if random.random() < 0.3:
                    linee.append(("KIT-PUL", 1))
            else:
                linee += [(a, random.randint(1, 2))
                          for a in random.sample(["KIT-PUL", "FIL-2T", "GUAR-58", "POMP-V15"],
                                                 random.randint(1, 2))]
        elif tipo == "rivenditore":
            linee += [(a, random.randint(3, 10)) for a in random.sample(DOMESTICI, random.randint(1, 3))]
            if random.random() < 0.5:
                linee.append(("KIT-PUL", random.randint(10, 30)))
        elif tipo == "distributore":
            linee += [(a, random.randint(2, 10)) for a in random.sample(MACCHINE, random.randint(1, 3))]
            linee += [(a, random.randint(15, 100)) for a in random.sample(RICAMBI, random.randint(3, 6))]
            if random.random() < 0.5:
                linee += [(a, random.randint(5, 18)) for a in random.sample(DOMESTICI, random.randint(1, 2))]
        elif tipo == "torrefazione":
            # macchine da dare in comodato ai bar, più i ricambi per mantenerle
            if random.random() < 0.75:
                linee += [(a, random.randint(2, 15)) for a in random.sample(MACCHINE, random.randint(1, 3))]
            if not linee or random.random() < 0.5:
                linee += [(a, random.randint(10, 60)) for a in random.sample(RICAMBI, random.randint(2, 5))]
        elif codice == "ORD-2026-0815" or random.random() < 0.3:
            linee.append((random.choice(["AUR-2G", "AUR-3G", "VES-2G"]), 1))
            if random.random() < 0.6:
                linee.append((random.choice(["NIM-64", "NIM-83"]), 1))
        else:
            linee += [(a, random.randint(1, 4)) for a in random.sample(RICAMBI, random.randint(1, 3))]

        # le professionali si producono su ordine; domestiche e ricambi partono dal magazzino
        con_macchine = any(a in MACCHINE for a, _ in linee)
        giorni = (OGGI - d).days
        if con_macchine:
            if giorni > 45:
                stato = "annullato" if random.random() < 0.03 else "consegnato"
            elif giorni > 20:
                stato = random.choice(["spedito", "consegnato", "consegnato"])
            elif giorni > 7:
                stato = random.choice(["in_produzione", "in_produzione", "spedito"])
            else:
                stato = random.choice(["ricevuto", "confermato"])
            consegna = d + timedelta(days=30)
        else:
            stato = "consegnato" if giorni > 5 else ("spedito" if giorni > 2 else "confermato")
            consegna = d + timedelta(days=3)
        consegna = prossimo_lavorativo(consegna)
        if stato == "consegnato" and consegna > OGGI:  # coerenza: non consegnato prima della data prevista
            stato = "spedito"

        totale = 0
        for articolo, qta in linee:
            prezzo = round(PREZZO[articolo] * (1 - sconti[tipo]), 2)
            totale += prezzo * qta
            righe.append({"codice_ordine": codice, "articolo": articolo, "quantita": qta,
                          "prezzo_unitario": prezzo})
        ordini.append({"codice": codice, "cliente_id": cliente["id"], "data_ordine": d.isoformat(),
                       "stato": stato, "data_consegna_prevista": consegna.isoformat(),
                       "totale": round(totale, 2)})
    return ordini, righe


def genera_ticket(clienti, dipendenti):
    tecnici = [d["matricola"] for d in dipendenti if d["mansione"] == "Tecnico di assistenza"]
    tipi = ["horeca", "torrefazione", "distributore", "rivenditore", "privato"]
    # la cliente privata di riferimento ha solo l'ordine e il ticket fissati qui sotto
    per_tipo = {t: [c for c in clienti if c["tipo"] == t and c["id"] != "C-7215"] for t in tipi}
    date_ticket = sorted(data_casuale(date(2026, 1, 5), date(2026, 12, 17)) for _ in range(320))
    ticket = []
    for i, d in enumerate(date_ticket, 1):
        if i in (57, 188):  # storico del cliente di riferimento C-3381
            cliente = next(c for c in clienti if c["id"] == "C-3381")
        elif i == 300:  # la cliente privata C-7215 chiede la riparazione in garanzia
            cliente = next(c for c in clienti if c["id"] == "C-7215")
        else:
            tipo = random.choices(tipi, [52, 15, 8, 5, 20])[0]
            cliente = random.choice(per_tipo[tipo])
        if i == 300:
            oggetto, descrizione, priorita = TICKET_CASA[0]
        elif cliente["tipo"] in ("privato", "rivenditore"):
            oggetto, descrizione, priorita = random.choice(TICKET_CASA)
        else:
            oggetto, descrizione, priorita = random.choice(TICKET_PRO)
        giorni = (OGGI - d).days
        if giorni > 14:
            stato = "chiuso" if random.random() < 0.92 else "in_attesa_ricambio"
        elif giorni > 3:
            stato = random.choice(["in_lavorazione", "in_attesa_ricambio", "chiuso"])
        else:
            stato = random.choice(["aperto", "in_lavorazione"])
        if i == 300:  # macchina ritirata dal corriere, in riparazione nel laboratorio di Roccasecca
            stato = "in_lavorazione"
        chiusura = (d + timedelta(days=random.randint(1, min(giorni, 10) or 1))).isoformat() \
            if stato == "chiuso" else None
        ticket.append({"id": f"TCK-2026-{i:04d}", "cliente_id": cliente["id"],
                       "data_apertura": d.isoformat(), "oggetto": oggetto, "descrizione": descrizione,
                       "priorita": priorita, "stato": stato,
                       "tecnico": None if stato == "aperto" else random.choice(tecnici),
                       "data_chiusura": chiusura})
    return ticket


# ---------------------------------------------------------------- database
SCHEMA = """
CREATE TABLE reparti (codice TEXT PRIMARY KEY, nome TEXT NOT NULL, responsabile TEXT);
CREATE TABLE dipendenti (
    matricola TEXT PRIMARY KEY, nome TEXT, cognome TEXT, codice_fiscale TEXT, data_nascita TEXT,
    email TEXT UNIQUE, telefono_interno TEXT, reparto TEXT REFERENCES reparti(codice), mansione TEXT,
    responsabile TEXT REFERENCES dipendenti(matricola), data_assunzione TEXT, livello TEXT,
    ral INTEGER, iban TEXT, ruoli TEXT);
CREATE TABLE ferie (
    matricola TEXT REFERENCES dipendenti(matricola), anno INTEGER, giorni_spettanti INTEGER,
    giorni_residui_anno_precedente INTEGER, giorni_goduti INTEGER, PRIMARY KEY (matricola, anno));
CREATE TABLE richieste_ferie (
    id TEXT PRIMARY KEY, matricola TEXT REFERENCES dipendenti(matricola), data_inizio TEXT,
    data_fine TEXT, giorni_lavorativi INTEGER, motivazione TEXT, stato TEXT, approvatore TEXT);
CREATE TABLE articoli (
    codice TEXT PRIMARY KEY, descrizione TEXT, categoria TEXT, prezzo_listino REAL,
    giacenza INTEGER, scorta_minima INTEGER);
CREATE TABLE clienti (
    id TEXT PRIMARY KEY, ragione_sociale TEXT, tipo TEXT, partita_iva TEXT, referente TEXT,
    email TEXT, telefono TEXT, citta TEXT, paese TEXT, fido REAL);
CREATE TABLE ordini (
    codice TEXT PRIMARY KEY, cliente_id TEXT REFERENCES clienti(id), data_ordine TEXT, stato TEXT,
    data_consegna_prevista TEXT, totale REAL);
CREATE TABLE righe_ordine (
    codice_ordine TEXT REFERENCES ordini(codice), articolo TEXT REFERENCES articoli(codice),
    quantita INTEGER, prezzo_unitario REAL);
CREATE TABLE ticket (
    id TEXT PRIMARY KEY, cliente_id TEXT REFERENCES clienti(id), data_apertura TEXT, oggetto TEXT,
    descrizione TEXT, priorita TEXT, stato TEXT, tecnico TEXT REFERENCES dipendenti(matricola),
    data_chiusura TEXT);
CREATE INDEX idx_dip_reparto ON dipendenti(reparto);
CREATE INDEX idx_ord_cliente ON ordini(cliente_id);
CREATE INDEX idx_tck_cliente ON ticket(cliente_id);
CREATE INDEX idx_fer_matricola ON richieste_ferie(matricola);
"""


def inserisci(con, tabella, righe):
    if not righe:
        return
    colonne = list(righe[0])
    con.executemany(
        f"INSERT INTO {tabella} ({', '.join(colonne)}) VALUES ({', '.join('?' * len(colonne))})",
        [tuple(r[c] for c in colonne) for r in righe])


def main():
    dipendenti, responsabili = genera_dipendenti()
    ferie, richieste = genera_ferie(dipendenti)
    clienti = genera_clienti()
    ordini, righe = genera_ordini(clienti)
    ticket = genera_ticket(clienti, dipendenti)
    reparti = [{"codice": c, "nome": n, "responsabile": responsabili[c]} for c, n, _, _ in REPARTI]
    articoli = [dict(zip(["codice", "descrizione", "categoria", "prezzo_listino", "giacenza",
                          "scorta_minima"], a)) for a in ARTICOLI]

    DB.parent.mkdir(exist_ok=True)
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    for tabella, dati in [("reparti", reparti), ("dipendenti", dipendenti), ("ferie", ferie),
                          ("richieste_ferie", richieste), ("articoli", articoli), ("clienti", clienti),
                          ("ordini", ordini), ("righe_ordine", righe), ("ticket", ticket)]:
        inserisci(con, tabella, dati)
    con.commit()

    print(f"Database creato: {DB}")
    for tabella in ["reparti", "dipendenti", "ferie", "richieste_ferie", "articoli", "clienti",
                    "ordini", "righe_ordine", "ticket"]:
        print(f"  {tabella:16} {con.execute(f'SELECT COUNT(*) FROM {tabella}').fetchone()[0]:5} righe")
    con.close()


if __name__ == "__main__":
    main()
