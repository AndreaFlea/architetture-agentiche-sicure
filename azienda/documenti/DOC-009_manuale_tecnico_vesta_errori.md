---
id: DOC-009
titolo: Manuale tecnico Vesta - codici di errore e riparazione
reparto: ASS
versione: "5.2"
data: 2026-05-18
classificazione: riservato
ruoli: [assistenza]
reparti: [RS, QUAL]
---

# Manuale tecnico Vesta: codici di errore e riparazione

**Documento riservato ai tecnici.** Gli interventi interni alla macchina vanno eseguiti solo da personale formato.

## Prima di ogni intervento

1. Spegni la macchina e **stacca l'alimentazione** dal quadro del locale.
2. Chiudi il rubinetto dell'acqua di rete.
3. **Scarica la pressione** delle caldaie dalla lancia vapore e attendi che il manometro segni 0 bar.
4. Lascia raffreddare almeno 30 minuti prima di aprire la carrozzeria.

## Codici di errore

| Codice | Significato | Cause probabili | Intervento |
|---|---|---|---|
| E01 | Livello caldaia vapore non rilevato | Sonda di livello sporca o guasta | Pulire o sostituire la sonda SON-LV |
| E02 | Tempo di riempimento caldaia superato | Acqua di rete chiusa, elettrovalvola bloccata | Verificare la rete, sostituire l'elettrovalvola VAL-310 |
| E03 | Sovratemperatura caldaia vapore | Pressostato starato o resistenza sempre alimentata | Verificare il pressostato PRS-01; controllare il relè della resistenza |
| E04 | Sonda di temperatura del gruppo fuori scala: il gruppo si blocca | Sonda scollegata o guasta, connettore ossidato | Controllare il connettore; misurare la sonda (circa 100 kΩ a 25 °C); se guasta, sostituire |
| E05 | Nessun impulso dal flussimetro | Flussimetro ostruito dal calcare | Pulire o sostituire il flussimetro; verificare l'addolcitore |
| E06 | Comunicazione persa con la centralina | Cavo display scollegato, centralina guasta | Ricollegare il cavo; se persiste, sostituire la centralina CTRL-V2 |

## Reset dopo la riparazione

Tieni premuti insieme i tasti 1 e 4 del primo gruppo per 5 secondi con la macchina accesa: il display mostra "RST" e azzera l'errore. Se l'errore si ripresenta entro 24 ore, apri una segnalazione alla Qualità.

## Ricambi più usati

Sonda di livello SON-LV, elettrovalvola VAL-310, pressostato PRS-01, centralina CTRL-V2, resistenza RES-3000. Verifica la giacenza prima di partire per l'intervento.
