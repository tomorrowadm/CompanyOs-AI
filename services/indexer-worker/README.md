# Indexer Worker

Worker Python che processa job di indicizzazione da una coda Redis, scarica artefatti, estrae testo, crea chunks e genera embeddings.

## Funzionalità

- **Lettura coda Redis**: Legge job dalla coda `index_jobs`
- **Download artefatti**: Scarica artefatti via artifact-service API
- **Estrazione testo**: Supporta `text/plain` e `application/json`
- **Chunking**: Divide il testo in chunks di 800-1200 caratteri con overlap di 200
- **Fake Embeddings**: Genera embeddings deterministici basati su hash (64 dimensioni)
- **Salvataggio**: Salva chunks e embeddings in PostgreSQL con pgvector

## Architettura

```
Redis Queue (index_jobs)
    ↓
Indexer Worker
    ↓
1. Download artifact (artifact-service)
    ↓
2. Extract text (text/plain, application/json)
    ↓
3. Chunk text (800-1200 chars, 200 overlap)
    ↓
4. Generate embeddings (fake, deterministic)
    ↓
5. Save to PostgreSQL (artifact_chunks table)
```

## Configurazione

### Variabili d'Ambiente

- `REDIS_URL`: Redis connection string (default: `redis://:redis@redis:6379/0`)
- `REDIS_QUEUE_NAME`: Nome coda (default: `index_jobs`)
- `DATABASE_URL`: PostgreSQL connection string
- `ARTIFACT_SERVICE_URL`: URL artifact-service (default: `http://artifact-service:8000`)
- `CHUNK_MIN_SIZE`: Dimensione minima chunk (default: `800`)
- `CHUNK_MAX_SIZE`: Dimensione massima chunk (default: `1200`)
- `CHUNK_OVERLAP`: Overlap tra chunks (default: `200`)
- `WORKER_POLL_INTERVAL`: Intervallo polling Redis in secondi (default: `5`)
- `MAX_RETRIES`: Numero massimo retry (default: `3`)
- `RETRY_DELAY`: Delay tra retry in secondi (default: `10`)

## Database Schema

Tabella `artifact_chunks`:
- `id` (UUID): Primary key
- `artifact_id` (UUID): Foreign key a `artifacts`
- `chunk_index` (INTEGER): Indice del chunk (0-based)
- `content` (TEXT): Contenuto del chunk
- `embedding` (vector(64)): Embedding vettoriale
- `created_at` (TIMESTAMP): Timestamp creazione

Indici:
- `idx_artifact_chunks_artifact_id`
- `idx_artifact_chunks_chunk_index` (composite)
- `idx_artifact_chunks_embedding` (HNSW per similarity search)

## Utilizzo

### Avvio Worker

Il worker si avvia automaticamente con Docker Compose:

```bash
make up
```

Oppure manualmente:

```bash
cd services/indexer-worker
python main.py
```

### Enqueue Job

Usa lo script `scripts/enqueue_index_job.py`:

```bash
python scripts/enqueue_index_job.py <artifact_id>
```

Esempio:
```bash
python scripts/enqueue_index_job.py 550e8400-e29b-41d4-a716-446655440000
```

Con variabili d'ambiente personalizzate:
```bash
REDIS_URL=redis://localhost:6379/0 \
python scripts/enqueue_index_job.py <artifact_id>
```

## Chunking

Il chunking divide il testo in segmenti:
- **Dimensione target**: 800-1200 caratteri
- **Overlap**: 200 caratteri tra chunks consecutivi
- **Word boundary**: Cerca di spezzare su spazi/newline quando possibile

Esempio:
```
Text: "Lorem ipsum dolor sit amet..." (5000 chars)
→ Chunk 0: chars 0-1200
→ Chunk 1: chars 1000-2200 (overlap 200)
→ Chunk 2: chars 2000-3200 (overlap 200)
...
```

## Fake Embeddings

Per MVP, gli embeddings sono generati deterministicamente usando hash SHA256:
- Input: testo del chunk
- Output: vettore float64 di 64 dimensioni
- Proprietà: stesso testo → stesso embedding

**Nota**: In produzione, sostituire con embeddings reali (OpenAI, sentence-transformers, etc.)

## Logging

Il worker logga:
- Connessione Redis
- Job ricevuti
- Progresso indicizzazione
- Errori e retry

Formato log:
```
2024-01-12 10:00:00 - __main__ - INFO - Indexer Worker starting...
2024-01-12 10:00:01 - __main__ - INFO - Connected to Redis
2024-01-12 10:00:05 - __main__ - INFO - Processing indexing job for artifact abc-123
```

## Gestione Errori

- **Redis disconnesso**: Retry automatico con backoff
- **Artifact non trovato**: Log errore, job fallisce
- **Content type non supportato**: Log warning, job fallisce
- **Database error**: Log errore, job fallisce
- **Job malformato**: Log errore, skip job

Il worker **non crasherà** su errori singoli, continuerà a processare altri job.

## Verifica Indicizzazione

Controlla se un artefatto è già stato indicizzato:

```sql
SELECT COUNT(*) FROM artifact_chunks WHERE artifact_id = 'uuid';
```

Visualizza chunks:
```sql
SELECT chunk_index, LEFT(content, 100) as preview, created_at
FROM artifact_chunks
WHERE artifact_id = 'uuid'
ORDER BY chunk_index;
```

## Sviluppo

### Test Locale

1. Avvia Redis e PostgreSQL:
```bash
docker-compose -f infra/compose/docker-compose.yml up redis postgres
```

2. Avvia worker:
```bash
cd services/indexer-worker
python main.py
```

3. In un altro terminale, enqueue un job:
```bash
python scripts/enqueue_index_job.py <artifact_id>
```

### Debug

Per aumentare verbosità logging:
```python
logging.basicConfig(level=logging.DEBUG)
```

## Note

- Il worker è **single-threaded** e processa un job alla volta
- Per scalare, avviare più istanze del worker (ognuna legge dalla stessa coda)
- Gli embeddings fake sono deterministici ma non semanticamente significativi
- Il worker verifica se un artefatto è già indicizzato prima di processarlo

