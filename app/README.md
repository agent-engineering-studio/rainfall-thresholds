# Il banco di taratura

Una pagina per un ente: tarare una soglia di pioggia per le frane sulle frane
del passato, e misurarne il costo in falsi allarmi sui propri dati.

> **Una soglia superata non è un'allerta.** L'allerta ufficiale è il
> bollettino di criticità del Dipartimento della Protezione Civile.

Non è un sistema di allerta e non legge pioggia dal vivo: per quello c'è
[Limen](https://github.com/agent-engineering-studio/limen). La pagina sta
prima (la taratura) e dopo (la verifica), mai nel momento dell'allerta.

## Avviarla

Con Docker, dalla radice del repository:

```bash
TARATURA_ENTE="Comune di Gioia del Colle" TARATURA_REGIONE=Puglia docker compose up taratura
# http://localhost:3001
```

Con [uv](https://docs.astral.sh/uv/) e Node:

```bash
sh app/vendor.sh                                   # Bootstrap Italia in static/vendor
cd app && uv run uvicorn taratura.api:app --reload # http://127.0.0.1:8000
cd app && uv run pytest                            # i test dell'API
```

| Variabile | Che cosa fa | Senza |
|---|---|---|
| `TARATURA_ENTE` | il nome dell'ente in testata | "Banco di taratura" |
| `TARATURA_REGIONE` | la regione selezionata all'apertura, scritta come in e-ITALICA (`Puglia`, `Emilia-Romagna`); un nome sconosciuto è ignorato | nessuna: tutta Italia |
| `TARATURA_PORT` | la porta con Docker | 3001 |
| `ANTHROPIC_API_KEY` | la chiave per la relazione tecnica scritta da Claude | la relazione è spenta |
| `TARATURA_RELAZIONE` | `0` spegne la relazione anche con la chiave; `1` la accende senza la variabile (profilo `ant auth login`) | accesa se c'è la chiave |
| `TARATURA_MODELLO` | il modello di Claude per la relazione | `claude-opus-5-5` |

La porta è aperta solo su `127.0.0.1`: per pubblicarla, mettetela dietro il
proxy del vostro sito.

## Che cosa fa

La pagina ha due livelli, con lo stesso calcolo sotto.

**La mappa** (si apre così), per chi non è del mestiere: l'Italia su
OpenStreetMap, con i confini delle regioni (ISTAT) colorati secondo quanto la
soglia nazionale va bene in ognuna: troppo alta, va bene, più prudente del
necessario, poche frane per dirlo. Un clic su una regione (o la scelta
dall'elenco, per chi usa la tastiera) apre la sua **scheda**:

- quante frane ha nel catalogo e quanta pioggia chiede la soglia nazionale;
- se la soglia nazionale va bene lì: un verdetto in una frase e cento
  puntini, le frane che non avrebbe riconosciuto contro le 5 su 100 attese
  (sotto le 100 frane: «non si può dire», con l'intervallo);
- se conviene una soglia propria: un consiglio, la pioggia in un giorno delle
  due soglie, quante frane ciascuna non avrebbe riconosciuto, i millimetri per
  durata e la prudenza (molto, prudente, meno);
- e poi: falsi allarmi sul proprio pluviometro, relazione, esporta.

**Modalità tecnica** (`#tecnico` nell'indirizzo), per geologi e tecnici:
mappa per affidabilità della T5 nazionale o per numero di frane, più regioni,
stagioni e tipi di frana, le frane dell'ente, α e β, T1/T5/T10, il grafico
intensità–durata log-log.

Sotto, per la soglia mostrata, **i falsi allarmi sul vostro pluviometro**: si
carica il file della pioggia oraria (CSV ora, mm; un'ora mancante resta vuota,
mai 0) e le date delle frane: eventi di pioggia, superamenti, frane colte e
mancate, superamenti per frana colta. Il file si legge nel browser e va solo
al banco.

Solo in modalità tecnica, perché servono a uffici tecnici:

- **Relazione per gli atti**: la bozza da allegare a un piano di protezione
  civile o a una delibera, scritta da Claude (facoltativa, vedi sotto);
- **Esporta**: la soglia in YAML, per Limen o un altro programma.

**Come funziona** (`metodo.html`, link in testata) è una pagina a sé: ogni
sezione comincia con un riquadro «In breve» e prosegue con il dettaglio
tecnico (dati, legge di Caine, taratura passo per passo, T1/T5/T10, soglie
nazionali in tabella, la tabella dell'affidabilità per regione con
l'intervallo di Wilson, falsi allarmi, limiti, glossario, fonti). I numeri
delle tabelle vengono dall'API, quindi restano allineati ai calcoli.

La mappa e i numeri guardano solo il passato: niente pioggia di oggi, niente
pericolo, niente allerte (quelle sono di Limen e della Protezione Civile).

**Rete.** Le tessere della mappa arrivano da `tile.openstreetmap.org`: chi apre
il banco fa richieste a OpenStreetMap, che vede il suo indirizzo IP (vedi la
[politica d'uso delle tessere](https://operations.osmfoundation.org/policies/tiles/)).
Senza rete restano i confini colorati su fondo neutro, e tutto il resto
funziona. Leaflet, i caratteri e i confini sono serviti dalla pagina stessa.

### La relazione con Claude

Una bozza per gli atti dell'ente (facoltativa: serve `ANTHROPIC_API_KEY`). Il
banco ricalcola soglia e costo, ne fa un elenco di fatti con l'unità nel nome,
e Claude scrive dai fatti. Poi ogni numero della bozza è cercato fra i fatti,
con la sua unità (`rainfall_thresholds.check.check_text`, in italiano): un
numero inventato, arrotondato male o in mm/h al posto di mm fa riscrivere la
bozza una volta; se sbaglia ancora, la bozza non si mostra. La regola
sull'allerta e la nota «da rileggere e firmare» le aggiunge il codice, non il
modello.

A Claude vanno solo i numeri riassunti: mai la serie del pluviometro né le
date delle frane. Su un rifiuto la richiesta passa da sola a un altro modello
(`fallbacks`, lato server).

## L'API

| Indirizzo | Che cosa risponde |
|---|---|
| `GET /api/config` | ente, regione, regioni, tipi di frana, `affidabilita` (per regione: frane, quante sotto la T5 nazionale, intervallo al 95 %, posizione, durate coperte), `nazionali` (le soglie T5 per area, in mm per durata), la regola, il link al bollettino |
| `POST /api/taratura` | `{regioni, mesi, tipi, percentile}` oppure `{eventi_ente: [[ore, mm], ...]}` → la soglia, e `sotto_riferimento`: quante delle stesse frane stanno sotto la soglia nazionale |
| `POST /api/costo` | `{alpha, beta, serie: "ora,mm\n...", frane: ["AAAA-MM-GG", ...]}` → il costo |
| `GET /api/esporta?alpha=&beta=` | la soglia in YAML |
| `POST /api/relazione` | `{taratura: <come /api/taratura>, costo: <come /api/costo> \| null}` → `{testo, modello, controllo, fatti}`; 503 senza chiave, 422 se i numeri restano sbagliati, 502 se Claude non risponde |

## Dati

e-ITALICA v4 (Brunetti M.T. et al. 2024, doi:10.5281/zenodo.14204473),
CC BY 4.0, ridotto in `data/italica_v4_eventi.csv`. Bootstrap Italia è
servito dalla pagina stessa, senza CDN.
