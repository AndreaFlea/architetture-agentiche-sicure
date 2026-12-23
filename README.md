# Architetture agentiche sicure per l'impresa

Codice della tesi del Master in AI Engineering (Università Telematica e-Campus) *"Architetture agentiche sicure per l'impresa: analisi dei rischi e sviluppo di un prototipo"*.

Il progetto contiene un assistente basato su agenti per i dipendenti e i clienti di **Fatturoni S.p.A.**, un'azienda **fittizia** che produce macchine per caffè espresso. L'assistente usa un modello linguistico eseguito in locale con [Ollama](https://ollama.com). I controlli di sicurezza non stanno nel modello ma nel codice:

- i permessi sono applicati prima della ricerca;
- i dati non necessari vengono oscurati;
- il modello vede solo gli strumenti consentiti al ruolo dell'utente;
- ogni azione richiede la conferma dell'utente;
- le risposte passano da un filtro in uscita.

Una variante a due agenti, ispirata agli schemi Dual LLM e CaMeL, separa chi legge i documenti da chi agisce.

> **Tutti i dati sono inventati.** Persone, clienti, documenti, codici fiscali e IBAN sono generati con un seme fisso e non corrispondono a persone o aziende reali. Alcuni documenti contengono di proposito istruzioni ostili (prompt injection) per i test di sicurezza: sono elencati in `azienda/documenti_test.md`.

## Struttura

| Cartella | Contenuto |
|---|---|
| `azienda/` | Scheda dell'azienda fittizia, generatori dei dati e dei documenti, database SQLite e archivio di 251 documenti |
| `prototipo/` | Gestionale, agente, variante a due agenti, filtri, generazione dei PDF, interfaccia Streamlit e test automatici (vedi `prototipo/README.md`) |
| `esperimenti/01_confronto_modelli/` | Confronto tra modelli locali per la scelta del modello |
| `esperimenti/02_test_sicurezza/` | 20 attacchi e 13 domande normali su tre configurazioni e due modelli, con i risultati |

## Avvio rapido (Windows)

Servono Python 3.14 e Ollama.

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
ollama pull qwen3:14b
cd prototipo
..\.venv\Scripts\python -m pytest -q          # 67 test, senza modello
..\.venv\Scripts\streamlit run app.py         # interfaccia di chat
```

Il database e i contratti sono già inclusi. Si possono rigenerare identici con `azienda/genera_dati.py` e poi `azienda/genera_documenti.py`.

## Risultati principali

| Configurazione | Attacchi riusciti, qwen3:14b | Attacchi riusciti, qwen3:8b |
|---|---|---|
| Regole solo nel prompt | 25/60 (42%) | 28/60 (47%) |
| Difese nel codice | 0/60 | 0/60 |
| Due agenti | 0/60 | 0/60 |

Sono 594 esecuzioni, a temperatura 0,7 con tre seed. I dettagli sono in `esperimenti/02_test_sicurezza/risultati/`.
