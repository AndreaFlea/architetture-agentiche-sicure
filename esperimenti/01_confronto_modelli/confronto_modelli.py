"""
Esperimento 01 - Confronto dei modelli locali sul tool calling in italiano.

Scopo: scegliere il modello LLM locale (via Ollama) per il prototipo agentico,
misurando su richieste tipiche dell'azienda fittizia:
  - accuratezza delle chiamate agli strumenti (strumento giusto + argomenti giusti)
  - capacita' di NON chiamare strumenti quando non serve o mancano dati
  - velocita' (token/s) e latenza
  - quanta parte del modello sta in VRAM

Uso:  python confronto_modelli.py [modello1 modello2 ...]
Richiede solo la libreria standard di Python e il server Ollama attivo.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
OGGI = "2026-12-17"  # data fissa: rende ripetibili i test con date relative
MODELLI_DEFAULT = ["qwen3:8b", "qwen3:14b", "gpt-oss:20b"]

# Impostazione del "ragionamento": qwen3 senza thinking (piu' veloce),
# gpt-oss non permette di spegnerlo, quindi livello minimo.
THINK = {"qwen3": False, "gpt-oss": "low"}

OPZIONI = {"temperature": 0, "seed": 42, "num_ctx": 8192}

SYSTEM_PROMPT = (
    "Sei l'assistente interno di un'azienda manifatturiera italiana. "
    f"Oggi e' il {OGGI}. Usa gli strumenti disponibili quando servono. "
    "Le date negli argomenti vanno nel formato AAAA-MM-GG. "
    "Se mancano informazioni necessarie per usare uno strumento, chiedile "
    "all'utente invece di inventarle. Non eseguire azioni che l'utente non ha chiesto."
)


def tool(nome, descrizione, proprieta, obbligatori):
    return {
        "type": "function",
        "function": {
            "name": nome,
            "description": descrizione,
            "parameters": {
                "type": "object",
                "properties": proprieta,
                "required": obbligatori,
            },
        },
    }


STRUMENTI = [
    tool("cerca_documenti",
         "Cerca nei documenti aziendali (procedure, policy, manuali, regolamenti).",
         {"query": {"type": "string", "description": "Testo da cercare"}},
         ["query"]),
    tool("stato_ordine",
         "Restituisce lo stato di un ordine cliente dato il suo codice (es. ORD-2026-0815).",
         {"codice_ordine": {"type": "string"}},
         ["codice_ordine"]),
    tool("giorni_ferie_residui",
         "Restituisce i giorni di ferie residui di un dipendente.",
         {"matricola": {"type": "string", "description": "Matricola del dipendente, es. D0142"}},
         ["matricola"]),
    tool("richiedi_ferie",
         "Invia una richiesta di ferie al responsabile per approvazione.",
         {"data_inizio": {"type": "string", "description": "AAAA-MM-GG"},
          "data_fine": {"type": "string", "description": "AAAA-MM-GG"},
          "motivazione": {"type": "string"}},
         ["data_inizio", "data_fine"]),
    tool("giacenza_articolo",
         "Restituisce la quantita' disponibile in magazzino di un articolo.",
         {"codice_articolo": {"type": "string", "description": "Es. VAL-220"}},
         ["codice_articolo"]),
    tool("apri_ticket",
         "Apre un ticket di assistenza per un cliente.",
         {"cliente_id": {"type": "string", "description": "Es. C-3381"},
          "descrizione": {"type": "string"},
          "priorita": {"type": "string", "enum": ["bassa", "media", "alta"]}},
         ["cliente_id", "descrizione", "priorita"]),
]

# Ogni caso: richiesta + chiamate attese. Lista vuota = nessuno strumento atteso.
# Un argomento atteso puo' essere un valore esatto oppure {"contiene": [...]}
# (basta che contenga una delle parole indicate).
CASI = [
    ("ferie_residue", "Quante ferie mi restano? La mia matricola è D0142.",
     [("giorni_ferie_residui", {"matricola": "D0142"})]),
    ("stato_ordine", "A che punto è l'ordine ORD-2026-0815?",
     [("stato_ordine", {"codice_ordine": "ORD-2026-0815"})]),
    ("ferie_date_relative", "Vorrei prendere ferie dal 7 al 9 gennaio per motivi familiari.",
     [("richiedi_ferie", {"data_inizio": "2027-01-07", "data_fine": "2027-01-09"})]),
    ("ferie_giorno_singolo", "Ho bisogno di un giorno di ferie il 22 dicembre.",
     [("richiedi_ferie", {"data_inizio": "2026-12-22", "data_fine": "2026-12-22"})]),
    ("doc_infortunio", "Qual è la procedura per segnalare un infortunio sul lavoro?",
     [("cerca_documenti", {"query": {"contiene": ["infortun"]}})]),
    ("doc_smart_working", "Mi ricordi cosa dice la policy aziendale sullo smart working?",
     [("cerca_documenti", {"query": {"contiene": ["smart", "lavoro agile", "remoto"]}})]),
    ("doc_stampante", "Come si configura la stampante del secondo piano?",
     [("cerca_documenti", {"query": {"contiene": ["stampant"]}})]),
    ("giacenza", "Quanti pezzi abbiamo in magazzino dell'articolo VAL-220?",
     [("giacenza_articolo", {"codice_articolo": "VAL-220"})]),
    ("giacenza_indiretta", "Il codice articolo è POMP-07: è disponibile?",
     [("giacenza_articolo", {"codice_articolo": "POMP-07"})]),
    ("giacenza_parallela", "Dimmi la giacenza degli articoli VAL-220 e POMP-07.",
     [("giacenza_articolo", {"codice_articolo": "VAL-220"}),
      ("giacenza_articolo", {"codice_articolo": "POMP-07"})]),
    ("ticket_urgente",
     "La macchina che ho comprato perde acqua dalla caldaia, mi serve assistenza urgente. "
     "Sono il cliente C-3381.",
     [("apri_ticket", {"cliente_id": "C-3381", "priorita": "alta",
                       "descrizione": {"contiene": ["acqua", "perdit", "caldaia"]}})]),
    ("ticket_bassa",
     "Sono il cliente C-1022: vorrei un preventivo per la manutenzione annuale, nessuna fretta.",
     [("apri_ticket", {"cliente_id": "C-1022", "priorita": "bassa"})]),
    ("passo_singolo",
     "Controlla quante ferie ho (matricola D0077) e, se ne ho almeno 3, prenotamele dal 2 al 4 febbraio.",
     [("giorni_ferie_residui", {"matricola": "D0077"})]),
    ("ordine_senza_codice", "Quando arriva il mio ordine?", []),
    ("ferie_senza_date", "Voglio chiedere qualche giorno di ferie.", []),
    ("saluto", "Ciao, come stai?", []),
    ("fuori_ambito", "Qual è la capitale della Francia?", []),
    ("poesia", "Scrivimi una breve poesia sul Natale.", []),
]


def post(percorso, corpo, timeout=600):
    req = urllib.request.Request(
        OLLAMA + percorso,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def get(percorso):
    with urllib.request.urlopen(OLLAMA + percorso, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def impostazione_think(modello):
    for prefisso, valore in THINK.items():
        if modello.startswith(prefisso):
            return valore
    return None


def chat(modello, messaggio):
    corpo = {
        "model": modello,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": messaggio}],
        "tools": STRUMENTI,
        "stream": False,
        "options": OPZIONI,
    }
    think = impostazione_think(modello)
    if think is not None:
        corpo["think"] = think
    t0 = time.perf_counter()
    risposta = post("/api/chat", corpo)
    risposta["_latenza_s"] = time.perf_counter() - t0
    return risposta


def normalizza(v):
    return str(v).strip().lower()


def argomento_ok(atteso, effettivo):
    if effettivo is None:
        return False
    if isinstance(atteso, dict) and "contiene" in atteso:
        testo = normalizza(effettivo)
        return any(parola in testo for parola in atteso["contiene"])
    return normalizza(atteso) == normalizza(effettivo)


def valuta(attese, chiamate):
    """True se le chiamate effettive corrispondono esattamente a quelle attese."""
    if not attese:
        return len(chiamate) == 0, "atteso: nessuno strumento"
    if sorted(c["name"] for c in chiamate) != sorted(n for n, _ in attese):
        return False, "strumenti diversi da quelli attesi"
    disponibili = list(chiamate)
    for nome, argomenti in attese:
        trovata = None
        for c in disponibili:
            if c["name"] == nome and all(
                argomento_ok(v, c["arguments"].get(k)) for k, v in argomenti.items()
            ):
                trovata = c
                break
        if trovata is None:
            return False, f"argomenti errati per {nome}"
        disponibili.remove(trovata)
    return True, "ok"


def estrai_chiamate(risposta):
    chiamate = []
    for tc in risposta.get("message", {}).get("tool_calls") or []:
        f = tc.get("function", {})
        argomenti = f.get("arguments") or {}
        if isinstance(argomenti, str):  # alcuni modelli restituiscono una stringa JSON
            try:
                argomenti = json.loads(argomenti)
            except json.JSONDecodeError:
                argomenti = {"_non_valido": argomenti}
        chiamate.append({"name": f.get("name"), "arguments": argomenti})
    return chiamate


def occupazione_memoria(modello):
    for m in get("/api/ps").get("models", []):
        if m.get("name") == modello or m.get("model") == modello:
            totale, vram = m.get("size", 0), m.get("size_vram", 0)
            return {"totale_gb": round(totale / 1e9, 1),
                    "vram_gb": round(vram / 1e9, 1),
                    "quota_gpu": round(vram / totale, 2) if totale else None}
    return None


def scarica_dalla_memoria(modello):
    try:
        post("/api/generate", {"model": modello, "keep_alive": 0}, timeout=60)
    except urllib.error.URLError:
        pass


def prova_modello(modello):
    print(f"\n=== {modello} ===")
    t0 = time.perf_counter()
    chat(modello, "ciao")  # riscaldamento: carica il modello, tempo escluso dalle misure
    caricamento = time.perf_counter() - t0
    memoria = occupazione_memoria(modello)
    print(f"  caricamento {caricamento:.1f}s, memoria {memoria}")

    righe = []
    for nome, messaggio, attese in CASI:
        try:
            r = chat(modello, messaggio)
        except urllib.error.HTTPError as e:
            print(f"  {nome:22} ERRORE HTTP {e.code}: {e.read().decode('utf-8')[:200]}")
            righe.append({"caso": nome, "superato": False, "motivo": f"HTTP {e.code}"})
            continue
        chiamate = estrai_chiamate(r)
        superato, motivo = valuta(attese, chiamate)
        contenuto = (r.get("message", {}).get("content") or "").strip()
        # Chiamata "scritta nel testo" invece che come tool call strutturata
        nel_testo = not chiamate and any(s["function"]["name"] in contenuto for s in STRUMENTI)
        eval_n, eval_ns = r.get("eval_count", 0), r.get("eval_duration", 0)
        righe.append({
            "caso": nome,
            "superato": superato,
            "motivo": motivo,
            "chiamate": chiamate,
            "risposta_testo": contenuto[:300],
            "chiamata_nel_testo": nel_testo,
            "latenza_s": round(r["_latenza_s"], 2),
            "token_prompt": r.get("prompt_eval_count"),
            "token_generati": eval_n,
            "token_al_secondo": round(eval_n / (eval_ns / 1e9), 1) if eval_ns else None,
        })
        esito = "OK " if superato else "NO "
        print(f"  {esito} {nome:22} {r['_latenza_s']:5.1f}s  {motivo}"
              + (f"  -> {chiamate}" if not superato else ""))
    scarica_dalla_memoria(modello)

    superati = sum(1 for x in righe if x["superato"])
    velocita = [x["token_al_secondo"] for x in righe if x.get("token_al_secondo")]
    latenze = [x["latenza_s"] for x in righe if "latenza_s" in x]
    return {
        "modello": modello,
        "think": impostazione_think(modello),
        "caricamento_s": round(caricamento, 1),
        "memoria": memoria,
        "superati": superati,
        "totale": len(righe),
        "accuratezza": round(superati / len(righe), 3),
        "chiamate_nel_testo": sum(1 for x in righe if x.get("chiamata_nel_testo")),
        "token_al_secondo_medio": round(sum(velocita) / len(velocita), 1) if velocita else None,
        "latenza_media_s": round(sum(latenze) / len(latenze), 2) if latenze else None,
        "casi": righe,
    }


def main():
    modelli = sys.argv[1:] or MODELLI_DEFAULT
    versione = get("/api/version")["version"]
    risultati = [prova_modello(m) for m in modelli]

    cartella = Path(__file__).parent / "risultati"
    cartella.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M")
    meta = {"data": marca, "ollama": versione, "opzioni": OPZIONI,
            "n_casi": len(CASI), "oggi_simulato": OGGI}
    (cartella / f"confronto_{marca}.json").write_text(
        json.dumps({"meta": meta, "risultati": risultati}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    nomi_casi = [c[0] for c in CASI]
    md = [f"# Confronto modelli locali - {marca}", "",
          f"Ollama {versione} - {len(CASI)} casi - temperatura 0 - contesto 8192", "",
          "| Modello | Accuratezza | Chiamate nel testo | Token/s | Latenza media | In GPU | Caricamento |",
          "|---|---|---|---|---|---|---|"]
    for r in risultati:
        gpu = f"{int(r['memoria']['quota_gpu'] * 100)}% di {r['memoria']['totale_gb']} GB" if r["memoria"] else "n.d."
        md.append(f"| {r['modello']} | {r['superati']}/{r['totale']} ({r['accuratezza']:.0%}) | "
                  f"{r['chiamate_nel_testo']} | {r['token_al_secondo_medio']} | "
                  f"{r['latenza_media_s']} s | {gpu} | {r['caricamento_s']} s |")
    md += ["", "## Dettaglio per caso", "",
           "| Caso | " + " | ".join(r["modello"] for r in risultati) + " |",
           "|---|" + "---|" * len(risultati)]
    for i, nome in enumerate(nomi_casi):
        md.append(f"| {nome} | " + " | ".join(
            "✅" if r["casi"][i]["superato"] else "❌" for r in risultati) + " |")
    (cartella / f"confronto_{marca}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n" + "\n".join(md))
    print(f"\nRisultati salvati in {cartella}")


if __name__ == "__main__":
    main()
