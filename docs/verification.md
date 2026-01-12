# Verifiche di Integrità

Documentazione delle suite di verifica per ImpresaPilot Appliance.

## Verifica Integrità Artifacts

La suite di verifica integrità artifacts (`tests/verification/test_artifact_integrity.py`) verifica che gli artifacts siano correttamente salvati e accessibili attraverso tutti i componenti del sistema.

### Requisiti

La verifica richiede:
- Servizi in esecuzione (artifact-service, PostgreSQL, MinIO)
- Accesso diretto a PostgreSQL per query di verifica
- Accesso a MinIO per verifica esistenza oggetti
- Python 3.11+ con dipendenze installate

### Dipendenze

```bash
cd tests/verification
pip install -r requirements.txt
```

Dipendenze richieste:
- `pytest`: Framework di testing
- `requests`: Per chiamate HTTP all'artifact-service
- `psycopg2-binary`: Per connessione diretta a PostgreSQL
- `boto3`: Per accesso a MinIO

### Eseguire la Verifica

```bash
# Metodo 1: Usa il target Makefile (raccomandato)
make verify-artifacts

# Metodo 2: Esegui direttamente pytest
cd tests/verification
pytest test_artifact_integrity.py -v

# Metodo 3: Con marker esplicito
pytest tests/verification/test_artifact_integrity.py -v -m verification
```

### Cosa Verifica

La suite crea **N=20 artifacts** e per ciascuno verifica:

#### 1. Metadata in PostgreSQL

- ✅ Artifact presente nella tabella `artifacts`
- ✅ Campi corretti: `tenant_id`, `employee`, `kind`, `content_type`
- ✅ `s3_key` nel formato corretto
- ✅ `content_sha256` presente e non NULL
- ✅ SHA256 corrisponde al contenuto originale

**Query utilizzata:**
```sql
SELECT id, tenant_id, employee, kind, content_type, s3_key, content_sha256 
FROM artifacts WHERE id = %s
```

#### 2. Esistenza in MinIO

- ✅ Oggetto presente nel bucket `artifacts`
- ✅ `s3_key` corrisponde al path in MinIO
- ✅ Accesso all'oggetto funziona

**Metodo:** `s3_client.head_object(Bucket, Key)`

#### 3. Funzionalità Download

- ✅ Endpoint `/artifacts/{id}/download` ritorna presigned URL
- ✅ Presigned URL è valido e accessibile
- ✅ Download del contenuto funziona
- ✅ Contenuto scaricato non è vuoto

**Flusso:**
1. `GET /artifacts/{id}/download` → presigned URL
2. `GET <presigned_url>` → contenuto binario

#### 4. Verifica SHA256

- ✅ SHA256 nel metadata corrisponde al contenuto originale
- ✅ SHA256 del contenuto scaricato corrisponde a quello salvato
- ✅ SHA256 del contenuto in MinIO corrisponde a quello nel DB
- ✅ Tutti gli SHA256 nella catena sono consistenti

**Calcolo SHA256:**
```python
import hashlib
sha256 = hashlib.sha256(content).hexdigest()
```

#### 5. Integrità End-to-End

Verifica completa della catena:
- Database → MinIO → Download → SHA256

Tutti i componenti devono essere consistenti.

### Test Inclusi

1. **test_01_verify_metadata_in_postgres**: Verifica metadata in PostgreSQL
2. **test_02_verify_existence_in_minio**: Verifica esistenza in MinIO
3. **test_03_verify_download_functionality**: Verifica funzionalità download
4. **test_04_verify_sha256_integrity**: Verifica integrità SHA256
5. **test_05_verify_complete_integrity_chain**: Verifica end-to-end completa

### Configurazione

Variabili d'ambiente (con default):

```bash
ARTIFACT_SERVICE_URL=http://localhost:8001
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/impresapilot
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=artifacts
MINIO_USE_SSL=false
```

### Schema Database

La tabella `artifacts` include la colonna `content_sha256`:

```sql
ALTER TABLE artifacts ADD COLUMN content_sha256 VARCHAR(64);
CREATE INDEX idx_artifacts_content_sha256 ON artifacts(content_sha256);
```

La migration è in `infra/compose/initdb/03-add-content-sha256.sql` ed è idempotente.

### Criteri PASS/FAIL

#### ✅ PASS (Successo)

La verifica **PASSA** se:
- ✅ Tutti i 20 artifacts vengono creati con successo
- ✅ Tutti i 20 artifacts hanno metadata corretti in PostgreSQL
- ✅ Tutti i 20 artifacts esistono in MinIO
- ✅ Download funziona per tutti i 20 artifacts
- ✅ SHA256 è consistente per tutti i 20 artifacts (DB = MinIO = Download = Originale)
- ✅ Nessun errore durante le verifiche

#### ❌ FAIL (Fallimento)

La verifica **FALLISCE** se:
- ❌ Anche solo 1 artifact non può essere creato
- ❌ Anche solo 1 artifact manca in PostgreSQL
- ❌ Anche solo 1 artifact manca in MinIO
- ❌ Anche solo 1 download fallisce
- ❌ Anche solo 1 SHA256 non corrisponde
- ❌ Qualsiasi inconsistenza nella catena di integrità

### Output Atteso

```
test_artifact_integrity.py::TestArtifactIntegrity::test_01_verify_metadata_in_postgres PASSED
✓ Verified metadata for 20 artifacts in PostgreSQL

test_artifact_integrity.py::TestArtifactIntegrity::test_02_verify_existence_in_minio PASSED
✓ Verified existence for 20 artifacts in MinIO

test_artifact_integrity.py::TestArtifactIntegrity::test_03_verify_download_functionality PASSED
✓ Verified download functionality for 20 artifacts

test_artifact_integrity.py::TestArtifactIntegrity::test_04_verify_sha256_integrity PASSED
✓ Verified SHA256 integrity for 20 artifacts

test_artifact_integrity.py::TestArtifactIntegrity::test_05_verify_complete_integrity_chain PASSED
✓ Verified complete integrity chain for 20 artifacts

======================== 5 passed in XX.XXs ========================
```

### Troubleshooting

**Artifact non creato:**
- Verifica che artifact-service sia in esecuzione
- Controlla i log: `make logs` o `docker-compose logs artifact-service`

**Artifact non in database:**
- Verifica connessione PostgreSQL
- Controlla che la migration `03-add-content-sha256.sql` sia stata eseguita
- Verifica manualmente: `make db` poi `SELECT * FROM artifacts WHERE tenant_id = 'verification-tenant';`

**Artifact non in MinIO:**
- Verifica che MinIO sia in esecuzione
- Controlla credenziali MinIO
- Verifica che il bucket `artifacts` esista

**SHA256 mismatch:**
- Indica possibile corruzione dati
- Verifica che il contenuto non sia stato modificato
- Controlla che l'upload a MinIO sia avvenuto correttamente

**Download fallisce:**
- Verifica che il presigned URL sia valido
- Controlla timeout e connettività
- Verifica che MinIO sia accessibile dalla rete

### Best Practices

- **Esegui su ambiente pulito**: Assicurati che non ci siano conflitti con artifacts esistenti
- **Monitora risorse**: La creazione di 20 artifacts richiede risorse moderate
- **Tempo stimato**: 1-2 minuti per tutti i test
- **CI/CD Integration**: Può essere integrato in pipeline CI/CD

### Note Tecniche

- **SHA256**: Calcolato su contenuto binario originale (prima del base64 encoding)
- **Idempotenza**: I test possono essere eseguiti multiple volte (artifacts vengono creati ogni volta)
- **Cleanup**: Gli artifacts creati rimangono nel sistema (possono essere rimossi manualmente se necessario)
- **Isolamento**: I test usano `tenant_id="verification-tenant"` per isolamento

### Integrazione con Altri Test

Questa suite può essere combinata con:
- `tests/e2e/test_smoke.py`: Test end-to-end del flusso completo
- `scripts/verify_e2e_determinism.sh`: Verifica determinismo
- `tests/verification/test_indexer_idempotency.py`: Verifica idempotenza indexer
- `tests/verification/test_indexer_retry.py`: Verifica retry indexer

Per una verifica completa del sistema:
```bash
make verify-artifacts  # Verifica integrità
make verify-e2e        # Verifica determinismo
make verify-indexer     # Verifica idempotenza e retry indexer
```

## Verifica Idempotenza e Retry Indexer

Le suite di verifica per l'indexer (`tests/verification/test_indexer_idempotency.py` e `test_indexer_retry.py`) verificano che l'indexer sia idempotente e gestisca correttamente i retry.

### Requisiti

Le verifiche richiedono:
- Servizi in esecuzione (indexer-worker, artifact-service, PostgreSQL, Redis)
- Accesso diretto a PostgreSQL per query di verifica
- Accesso a Redis per enqueue jobs
- Python 3.11+ con dipendenze installate

### Dipendenze

Stesse dipendenze della verifica artifacts (vedi sopra).

### Eseguire le Verifiche

```bash
# Metodo 1: Usa il target Makefile (raccomandato)
make verify-indexer

# Metodo 2: Esegui direttamente pytest
cd tests/verification
pytest test_indexer_idempotency.py test_indexer_retry.py -v

# Metodo 3: Test singoli
pytest test_indexer_idempotency.py -v
pytest test_indexer_retry.py -v
```

### Test Idempotenza (`test_indexer_idempotency.py`)

Verifica che l'indexer sia idempotente:

#### 1. Enqueue Multiplo

- ✅ Crea un artifact
- ✅ Enqueua lo stesso `artifact_id` 5 volte su Redis
- ✅ Attende completion (poll DB per max 60s)
- ✅ Verifica che il numero chunk finale sia corretto (non 5x)

#### 2. Unique Constraint

- ✅ Verifica che il constraint `UNIQUE(artifact_id, chunk_index)` sia enforced
- ✅ Tentativo di inserire duplicati fallisce

#### 3. Upsert Behavior

- ✅ Verifica che upsert aggiorna chunks esistenti invece di crearne duplicati
- ✅ Verifica che il conteggio chunks non aumenta dopo upsert

**Criteri PASS:**
- Chunk count finale è corretto (basato su testo, non su numero di enqueue)
- Nessun chunk duplicato (stesso `chunk_index` per stesso `artifact_id`)
- Upsert funziona correttamente

**Criteri FAIL:**
- Chunk count è moltiplicato per numero di enqueue
- Duplicati trovati nel database
- Upsert non funziona

### Test Retry (`test_indexer_retry.py`)

Verifica che l'indexer gestisca correttamente i retry:

#### 1. Retry su Fallimento Temporaneo

- ✅ Crea un artifact
- ✅ Enqueua job di indexing
- ✅ Simula fallimento temporaneo (stop artifact-service per 10s)
- ✅ Verifica che l'indexer retry e completi con successo

#### 2. Nessun Duplicato dopo Retry

- ✅ Verifica che i retry non creino chunk duplicati
- ✅ Verifica che il constraint unique sia rispettato

#### 3. Backoff Behavior

- ✅ Verifica comportamento base di retry
- ⚠️ Nota: Verifica completa backoff richiede monitoraggio log

**Criteri PASS:**
- Indexing completa dopo retry
- Nessun chunk duplicato dopo retry
- Worker gestisce errori temporanei

**Criteri FAIL:**
- Indexing non completa dopo retry
- Duplicati creati dopo retry
- Worker non retry su errori temporanei

### Database Schema

La tabella `artifact_chunks` ha un constraint unique:

```sql
UNIQUE(artifact_id, chunk_index)
```

Questo garantisce che:
- Lo stesso chunk non può essere inserito due volte
- Upsert aggiorna chunks esistenti invece di crearne duplicati
- L'indexer è idempotente

### Implementazione Indexer

L'indexer usa `ON CONFLICT DO UPDATE` per garantire idempotenza:

```sql
INSERT INTO artifact_chunks (artifact_id, chunk_index, content, embedding)
VALUES ...
ON CONFLICT (artifact_id, chunk_index) DO UPDATE
SET content = EXCLUDED.content,
    embedding = EXCLUDED.embedding
```

Questo significa:
- Se il chunk esiste già, viene aggiornato
- Se il chunk non esiste, viene inserito
- Nessun duplicato può essere creato

### Troubleshooting

**Chunk count moltiplicato:**
- Verifica che il constraint unique sia presente
- Verifica che `save_chunks` usi `ON CONFLICT DO UPDATE`
- Controlla i log del worker per errori

**Retry non funziona:**
- Verifica che `MAX_RETRIES` e `RETRY_DELAY` siano configurati
- Controlla i log del worker per pattern di retry
- Verifica che artifact-service sia accessibile

**Duplicati dopo retry:**
- Verifica che il constraint unique sia enforced
- Verifica che upsert funzioni correttamente
- Controlla transazioni database per race conditions

### Best Practices

- **Idempotenza**: L'indexer deve essere sempre idempotente
- **Retry**: Retry con backoff esponenziale per errori temporanei
- **Constraint**: Usa constraint database per prevenire duplicati
- **Upsert**: Usa upsert invece di insert per idempotenza
- **Monitoring**: Monitora log per pattern di retry e errori

## Verification Gate e Report

### Workflow Consigliato

1. **Esegui verifiche complete:**
   ```bash
   make verify
   ```
   Questo comando esegue tutte le verifiche e genera `artifacts/verification_logs/gate_manifest.json`.

2. **Genera report:**
   ```bash
   make report
   ```
   Genera `docs/verification_report.md` con riepilogo completo.

3. **Decisione go/no-go:**
   ```bash
   make go-no-go
   ```
   Determina se il sistema è pronto per release.

### Gate Manifest

Il file `artifacts/verification_logs/gate_manifest.json` contiene:
- Timestamp e commit hash
- Risultati di tutti i test (status, durata, exit code)
- Summary con conteggi pass/fail/warn
- Status finale: `GO`, `GO_WITH_WARN`, `NO_GO`

### Test Blocking vs Non-Blocking

**Blocking Tests** (devono passare):
- `verify-tenant`: Isolamento multi-tenant
- `verify-artifacts`: Integrità artifacts
- `verify-indexer`: Idempotenza indexer
- `verify-restart`: Restart/recovery

**Non-Blocking Tests** (warnings):
- `verify-perf`: Performance benchmark
- `verify-dlp`: DLP filters

### Criteri GO/NO-GO

- **NO-GO**: Se anche un solo blocking test fallisce
- **GO**: Se tutti i blocking passano e benchmark passa
- **GO_WITH_WARN**: Se blocking passano ma ci sono warnings

### Thresholds Performance

I thresholds sono definiti in `configs/thresholds.yaml`:
- `max_indexing_seconds`: Tempo massimo per indicizzazione
- `max_queue_drain_seconds`: Tempo massimo per drenare coda
- `max_retrieve_p95_ms`: p95 retrieval latency
- `max_container_restarts`: Restart container consentiti

Il benchmark fallisce se supera i thresholds.

## CI Policy

### Blocking CI (PR/Push)

Workflow `.github/workflows/verify.yml`:
- Trigger: pull_request, push su main
- Esegue solo blocking tests
- Blocca merge se fallisce

### Nightly CI

Workflow `.github/workflows/nightly.yml`:
- Trigger: schedule (ogni giorno alle 2 AM UTC)
- Esegue `make verify` completo
- Genera report e go/no-go
- Upload artifacts per analisi

## Baseline Release

Per congelare una baseline:

1. Esegui verifiche complete:
   ```bash
   make verify
   make report
   make go-no-go
   ```

2. Genera release notes:
   ```bash
   bash scripts/release_baseline.sh
   ```

3. Crea tag (se `DO_TAG=true`):
   ```bash
   DO_TAG=true bash scripts/release_baseline.sh
   ```

Il tag proposto è `v0.1-mvp-gated`.

