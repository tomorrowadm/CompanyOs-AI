# ImpresaPilot Appliance

Soluzione on-prem basata su Open WebUI per la gestione integrata di processi aziendali attraverso connettori modulari.

## Architettura

Il progetto è strutturato in modo modulare con i seguenti componenti principali:

### Servizi Core

- **pipelines-gateway**: Gateway FastAPI per la gestione e orchestrazione delle pipeline di elaborazione dati
- **artifact-service**: Servizio FastAPI per la gestione di artefatti e documenti
- **indexer-worker**: Worker Python asincrono per l'indicizzazione di contenuti

### Connettori

Servizi FastAPI modulari per l'integrazione con sistemi esterni:

- **banking**: Connettore per sistemi bancari
- **legal-dms**: Connettore per sistemi di Document Management legali
- **accounting**: Connettore per sistemi contabili

### Open WebUI Integration

Estensioni e funzionalità personalizzate per Open WebUI:

- **functions/pipes**: Pipeline di elaborazione personalizzate
- **functions/filters**: Filtri per la gestione dei dati
- **functions/actions**: Azioni personalizzate

### Infrastruttura

- **infra/compose**: Configurazioni Docker Compose per l'orchestrazione dei servizi
  - `docker-compose.yml`: Configurazione principale con tutti i servizi
  - `.env.example`: Template per le variabili d'ambiente
  - `initdb/`: Script SQL per inizializzazione database (pgvector, tabelle)
- **policies**: Definizioni di policy e configurazioni di sicurezza
- **docs**: Documentazione del progetto
- **scripts**: Script di utilità per deployment e manutenzione

### Stack Tecnologico

- **Open WebUI**: Interfaccia utente principale (immagine ufficiale)
- **PostgreSQL + pgvector**: Database con supporto per embeddings vettoriali
- **Redis**: Cache e message broker
- **MinIO**: Storage S3-compatible per artefatti
- **FastAPI**: Framework per i servizi backend (Python 3.11)

## Requisiti

- Python 3.11+
- Docker e Docker Compose
- Make (opzionale, per utilizzare i comandi del Makefile)

## Avvio in Locale

### Prerequisiti

1. Assicurati di avere Docker e Docker Compose installati
2. Clona il repository (se non già fatto)

### Setup Iniziale

1. **Configura le variabili d'ambiente**:
   ```bash
   cd infra/compose
   cp .env.example .env
   ```
   
   Modifica il file `.env` secondo le tue esigenze. **Importante**: Cambia almeno `WEBUI_SECRET_KEY` con un valore sicuro per produzione.

2. **Torna alla root del progetto**:
   ```bash
   cd ../..
   ```

### Avvio con Make

Il modo più semplice per avviare tutti i servizi:

```bash
make up
```

Questo comando:
- Avvia tutti i servizi in background (PostgreSQL, Redis, MinIO, Open WebUI, e i servizi applicativi)
- Configura automaticamente le reti e i volumi persistenti
- Attende che i servizi siano pronti prima di avviare le dipendenze

### Comandi Make Disponibili

**Gestione Servizi:**
- `make up`: Avvia tutti i servizi
- `make down`: Arresta tutti i servizi e rimuove i container
- `make logs`: Mostra i log di tutti i servizi in tempo reale
- `make ps`: Mostra lo stato dei container
- `make db`: Accede al database PostgreSQL
- `make minio`: Accede al container MinIO

**Verifiche:**
- `make verify`: Master gate - esegue tutte le verifiche e genera manifest
- `make report`: Genera report di verifica (`docs/verification_report.md`)
- `make go-no-go`: Decisione go/no-go basata su manifest e benchmark
- `make verify-*`: Verifiche individuali (vedi `make help`)

**Workflow Consigliato:**
```bash
# 1. Esegui tutte le verifiche
make verify

# 2. Genera report
make report

# 3. Decisione go/no-go
make go-no-go

# 4. (Opzionale) Baseline release
bash scripts/release_baseline.sh
```

### Avvio Manuale

Se preferisci usare Docker Compose direttamente:

```bash
# Vai nella directory compose
cd infra/compose

# Assicurati che il file .env esista
cp .env.example .env

# Avvia i servizi
docker-compose up -d

# Visualizza i log
docker-compose logs -f

# Arresta i servizi
docker-compose down
```

## Demo in 5 Minuti

Vuoi vedere tutto il sistema in azione? Esegui la demo end-to-end che verifica l'intero flusso: **artifact → index → retrieve → chat**.

### Demo Script (Bash)

```bash
# Esegui la demo completa
./scripts/demo_smoke.sh
```

Lo script:
1. ✅ Avvia tutti i servizi (`make up`)
2. ✅ Crea un artifact di testo via artifact-service
3. ✅ Enqueua un job di indicizzazione
4. ✅ Attende che l'indicizzazione completi
5. ✅ Testa il retrieval (`/internal/retrieve`) e verifica che ritorni chunks
6. ✅ Testa chat completions con pipe Finance e verifica che includa "I found"

**Tempo stimato**: 2-3 minuti (include attesa per indicizzazione)

### Demo Test (Pytest)

Per eseguire i test end-to-end con pytest:

```bash
# Assicurati che i servizi siano in esecuzione
make up

# Attendi che i servizi siano pronti (circa 30 secondi)
sleep 30

# Esegui i test e2e
cd tests/e2e
pytest test_smoke.py -v

# Oppure dalla root del progetto
pytest tests/e2e/test_smoke.py -v -m e2e
```

I test verificano lo stesso flusso dello script bash ma con maggiore dettaglio e reporting.

### Cosa Verifica la Demo

La demo verifica l'intero flusso:

1. **Artifact Creation** → Crea un documento di testo
2. **Indexing** → Il worker indicizza il documento in chunks con embeddings
3. **Retrieval** → Cerca chunks rilevanti usando similarity search
4. **Chat Completions** → Usa il retrieval automatico nella risposta

**Output atteso:**
- Artifact creato con successo
- Job di indicizzazione enqueued
- Chunks recuperati via similarity search
- Risposta chat che include "I found N sources"

### Troubleshooting Demo

**Servizi non pronti:**
```bash
# Verifica lo stato
make ps

# Controlla i log
make logs
```

**Indexing non completa:**
- Il worker potrebbe aver bisogno di più tempo
- Controlla i log del worker: `docker-compose -f infra/compose/docker-compose.yml logs indexer-worker`

**Nessun chunk trovato:**
- Verifica che il worker abbia processato il job
- Controlla il database: `make db` poi `SELECT * FROM artifact_chunks;`

## Verifica Determinismo E2E

La suite di verifica determinismo E2E esegue il flusso completo **3 volte da zero** per garantire che il sistema sia deterministico e riproducibile.

### Eseguire la Verifica

```bash
# Usa il target Makefile (raccomandato)
make verify-e2e

# Oppure esegui direttamente lo script
./scripts/verify_e2e_determinism.sh
```

### Cosa Fa la Verifica

Per ogni ciclo (3 totali):

1. **Clean Shutdown**: `docker compose down -v` (rimuove volumi)
2. **Fresh Start**: `docker compose up -d --build` (rebuild e avvio)
3. **E2E Test**: Esegue `scripts/demo_smoke.sh` completo
4. **Logging**: Salva output e exit code in `artifacts/verification_logs/run_<n>.log`

### Criteri PASS/FAIL

#### ✅ PASS (Successo)

La verifica **PASSA** se:
- ✅ Tutti e 3 i cicli completano con successo
- ✅ Ogni ciclo esegue correttamente:
  - Clean shutdown e rimozione volumi
  - Build e avvio servizi
  - Demo smoke test completo
- ✅ Exit code = 0 per tutti i cicli
- ✅ Nessun errore critico nei log

**Output atteso:**
```
Verification Summary
Total runs: 3
Passed: 3
Failed: 0

✓ All 3 runs passed - E2E determinism verified
```

#### ❌ FAIL (Fallimento)

La verifica **FALLISCE** se:
- ❌ Anche solo 1 dei 3 cicli fallisce
- ❌ Errori durante clean shutdown
- ❌ Errori durante build/avvio servizi
- ❌ Demo smoke test fallisce in qualsiasi ciclo
- ❌ Exit code ≠ 0 per qualsiasi ciclo

**Output atteso:**
```
Verification Summary
Total runs: 3
Passed: 2
Failed: 1

✗ 1 run(s) failed - E2E determinism check FAILED
Check logs in artifacts/verification_logs/ for details
```

### Log Files

Ogni ciclo genera un log file dettagliato:

```
artifacts/verification_logs/
├── run_1.log  # Primo ciclo completo
├── run_2.log  # Secondo ciclo completo
└── run_3.log  # Terzo ciclo completo
```

Ogni log contiene:
- Timestamp per ogni operazione
- Output completo di tutti i comandi
- Exit code finale del ciclo
- Eventuali errori o warning

### Interpretazione dei Risultati

**Tutti i 3 cicli passano:**
- ✅ Sistema deterministico e riproducibile
- ✅ Nessun problema di race condition o timing
- ✅ Build e deployment consistenti

**Uno o più cicli falliscono:**
- ⚠️ Possibile problema di determinismo
- ⚠️ Race condition o timing issues
- ⚠️ Problemi di build o deployment
- ⚠️ Check i log per identificare il problema

### Troubleshooting

**Ciclo fallisce durante clean shutdown:**
- Normalmente non critico (può essere expected se nulla era in esecuzione)
- Verifica che non ci siano container orfani

**Ciclo fallisce durante build:**
- Verifica che Docker abbia risorse sufficienti
- Controlla i log per errori di build specifici
- Verifica che tutte le dipendenze siano disponibili

**Ciclo fallisce durante demo smoke test:**
- Verifica i log del ciclo specifico: `cat artifacts/verification_logs/run_<n>.log`
- Controlla che i servizi siano completamente pronti prima del test
- Verifica timeout e polling intervals

**Tutti i cicli falliscono allo stesso punto:**
- Indica un problema sistemico, non di determinismo
- Risolvi il problema prima di ri-eseguire la verifica

### Best Practices

- **Esegui su ambiente pulito**: Assicurati che non ci siano container o volumi residui
- **Risorse sufficienti**: La verifica richiede risorse significative (3 build completi)
- **Tempo stimato**: 15-20 minuti per tutti e 3 i cicli
- **CI/CD Integration**: Può essere integrato in pipeline CI/CD come gate check

### Servizi Disponibili

Dopo l'avvio, i seguenti servizi saranno accessibili:

- **Open WebUI**: http://localhost:3000
- **Pipelines Gateway**: http://localhost:8000
- **Artifact Service**: http://localhost:8001
- **MinIO Console**: http://localhost:9001 (credenziali di default: minioadmin/minioadmin)
- **PostgreSQL**: localhost:5432
- **Redis**: localhost:6379

## Pipelines Gateway API

Il servizio **Pipelines Gateway** espone un'API OpenAI-compatible per le chat completions.

### Endpoint: POST /v1/chat/completions

Endpoint principale per le richieste di completamento chat.

#### Headers Richiesti

- `X-Employee`: Identificatore dell'employee (es. `finance`, `legal`, `commercialista`, `banking`)
- `X-Correlation-ID`: (Opzionale) ID di correlazione per il tracciamento delle richieste
- `Content-Type`: `application/json`

#### Body della Richiesta

```json
{
  "model": "gpt-4",
  "messages": [
    {
      "role": "user",
      "content": "What is the balance?"
    }
  ],
  "stream": false
}
```

**Parametri:**
- `model` (string, richiesto): Modello da utilizzare
- `messages` (array, richiesto): Array di messaggi con `role` e `content`
- `stream` (boolean, opzionale): Attualmente non supportato, sempre restituisce risposta non-streaming

#### Esempio di Chiamata con cURL

```bash
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Employee: finance" \
  -d '{
    "model": "gpt-4",
    "messages": [
      {
        "role": "user",
        "content": "What is the current balance?"
      }
    ]
  }'
```

#### Esempio di Chiamata con Python

```python
import requests

url = "http://localhost:8000/v1/chat/completions"
headers = {
    "Content-Type": "application/json",
    "X-Employee": "finance"
}
data = {
    "model": "gpt-4",
    "messages": [
        {"role": "user", "content": "What is the current balance?"}
    ]
}

response = requests.post(url, json=data, headers=headers)
print(response.json())
```

#### Risposta

La risposta segue il formato OpenAI-compatible:

```json
{
  "id": "chatcmpl-abc123",
  "object": "chat.completion",
  "created": 1677652288,
  "model": "gpt-4",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "Stub response from finance using gpt-4"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 10,
    "completion_tokens": 5,
    "total_tokens": 15
  }
}
```

#### Policy per Employee

Ogni employee ha una policy definita in `policies/<employee>.yaml` che specifica:

- `primary_model`: Modello principale da utilizzare
- `fallback_models`: Modelli di fallback disponibili
- `allowed_tools`: Strumenti consentiti per l'employee
- `max_context_tokens`: Massimo numero di token nel contesto

**Employee disponibili:**
- `finance`: Policy per dipartimento finanziario
- `legal`: Policy per dipartimento legale
- `commercialista`: Policy per commercialisti
- `banking`: Policy per operazioni bancarie

#### Gestione Errori

- **400 Bad Request**: Header `X-Employee` mancante
- **404 Not Found**: Policy non trovata per l'employee specificato
- **422 Unprocessable Entity**: Body della richiesta non valido

### Altri Endpoint

- `GET /health`: Health check del servizio
- `GET /v1/models`: Lista dei modelli disponibili (OpenAI-compatible)

### Verifica dello Stato

Per verificare che tutti i servizi siano in esecuzione:

```bash
make ps
```

O direttamente:

```bash
docker-compose -f infra/compose/docker-compose.yml ps
```

Tutti i servizi dovrebbero mostrare lo stato "Up" e "healthy" (dopo alcuni secondi per i healthcheck).

## Struttura del Progetto

```
impresapilot-appliance/
├── infra/
│   └── compose/          # Configurazioni Docker Compose
├── services/
│   ├── pipelines-gateway/    # Gateway per pipeline
│   ├── connectors/
│   │   ├── banking/          # Connettore bancario
│   │   ├── legal-dms/        # Connettore DMS legale
│   │   └── accounting/       # Connettore contabile
│   ├── artifact-service/     # Servizio artefatti
│   └── indexer-worker/       # Worker indicizzazione
├── openwebui/
│   └── functions/
│       ├── pipes/            # Pipeline personalizzate
│       ├── filters/          # Filtri
│       └── actions/          # Azioni
├── policies/                 # Policy e configurazioni
├── docs/                     # Documentazione
├── scripts/                  # Script di utilità
├── Makefile                  # Comandi di gestione
└── README.md                 # Questo file
```

## Sviluppo

### Setup Ambiente di Sviluppo

1. Crea un ambiente virtuale Python:
```bash
python3.11 -m venv venv
source venv/bin/activate  # Su Windows: venv\Scripts\activate
```

2. Installa le dipendenze:
```bash
# Per pipelines-gateway
cd services/pipelines-gateway
pip install -r requirements.txt
```

### Test

Per eseguire i test del Pipelines Gateway:

```bash
cd services/pipelines-gateway
pytest
```

I test verificano:
- Validazione degli header richiesti
- Caricamento delle policy
- Formato delle risposte OpenAI-compatible
- Gestione dei correlation ID

### Aggiunta di Nuovi Servizi

1. Crea una nuova directory in `services/`
2. Aggiungi un file `main.py` con l'applicazione FastAPI
3. Aggiorna `infra/compose/docker-compose.yml` con il nuovo servizio
4. Aggiorna questo README con la documentazione del servizio

## Licenza

[Da definire]

## Contributi

[Da definire]

