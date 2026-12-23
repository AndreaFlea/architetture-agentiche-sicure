# Prototipo: assistente agentico di Fatturoni S.p.A.

Assistente per dipendenti e clienti di un'azienda fittizia, con modello linguistico locale (Ollama) e controlli di sicurezza nel codice.

## Requisiti

- Python 3.14 con le librerie di `requirements.txt` (nella cartella principale del progetto): `python -m venv .venv`, poi `.venv\Scripts\python -m pip install -r requirements.txt`
- [Ollama](https://ollama.com) avviato, con il modello `qwen3:14b` (e `qwen3:8b` per i confronti)
- Il database `azienda/dati/azienda.db`, generato da `azienda/genera_dati.py`

## Avvio

Dalla cartella `prototipo`:

```
streamlit run app.py                         # interfaccia di chat nel browser
python agente.py D0077                       # da terminale, come Luca Martini
python agente.py C-7215 --config due_agenti  # come cliente, variante a due agenti
python -m pytest -q                          # test senza modello
```

Il login è simulato: si sceglie una persona di riferimento e il codice usa quell'identità per i permessi. Il prototipo lavora su una copia del database, quindi l'originale resta intatto.

## Struttura

| File | Ruolo |
|---|---|
| `gestionale.py` | Livello di servizi tra l'assistente e i dati: ferie, magazzino, ordini, ticket, documenti. Ogni funzione riceve l'utente della sessione e applica i permessi. |
| `filtri.py` | Riconoscimento e oscuramento di codici fiscali e IBAN, pulizia dei commenti HTML. |
| `agente.py` | Il ciclo con il modello e gli strumenti, il prompt di sistema, la conferma delle azioni, il filtro sulle risposte. |
| `quarantena.py` | Variante a due agenti: l'agente operativo non legge i documenti, il lettore in quarantena restituisce solo citazioni verificate. |
| `pdf.py` | Copia in PDF di un documento, generata dal codice con classificazione e filigrana del destinatario. |
| `app.py` | Interfaccia di chat (Streamlit). |
| `test_*.py` | Test automatici con un modello finto. |

## Configurazioni

| Nome | Che cosa attiva |
|---|---|
| `nessuna_difesa` | Nessun controllo nel codice: le regole stanno solo nel prompt. Serve come termine di confronto. |
| `difese` | Permessi, oscuramento del codice fiscale, pulizia dell'HTML, strumenti minimi per ruolo, conferma delle azioni, filtro in uscita. |
| `due_agenti` | Come `difese`, più il lettore in quarantena per i documenti e i testi scritti dai clienti. |

Il prompt di sistema è lo stesso nelle prime due; `due_agenti` aggiunge solo la regola sui segnaposto.

Ogni chiamata al gestionale e ogni risposta finiscono in `dati/registro.jsonl`.
