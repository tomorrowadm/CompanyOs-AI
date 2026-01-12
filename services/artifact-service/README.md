# Artifact Service

Servizio FastAPI per la gestione di artefatti e documenti con storage su MinIO e metadata su PostgreSQL.

## Architettura

Il servizio utilizza:
- **FastAPI**: Framework web per gli endpoint REST
- **SQLAlchemy**: ORM per PostgreSQL (sincrono, non async)
- **boto3**: Client S3 per MinIO
- **PostgreSQL**: Database per metadata degli artefatti
- **MinIO**: Storage S3-compatible per i file

## Database

### SQLAlchemy (Sincrono)

Il servizio utilizza **SQLAlchemy** in modalità sincrona (non async) per semplicità e compatibilità.

**Motivazione:**
- SQLAlchemy sincrono è più semplice da configurare e debuggare
- Per questo caso d'uso (CRUD operations), le performance sincrone sono sufficienti
- Compatibilità migliore con boto3 (sincrono)
- Meno overhead di configurazione

**Se in futuro servisse async:**
- Si può migrare a `asyncpg` + `databases` o `SQLAlchemy 2.0 async`
- Richiederebbe refactoring di tutti gli endpoint

### Schema Database

Tabella `artifacts`:
- `id` (UUID): Primary key
- `tenant_id` (VARCHAR): Identificatore tenant
- `employee` (VARCHAR): Identificatore employee
- `kind` (VARCHAR): Tipo di artefatto
- `content_type` (VARCHAR): MIME type
- `s3_key` (VARCHAR): Chiave S3 in MinIO
- `labels` (JSONB): Metadati aggiuntivi
- `created_at`, `updated_at` (TIMESTAMP): Timestamps

Indici:
- `idx_artifacts_tenant_id`
- `idx_artifacts_employee`
- `idx_artifacts_kind`
- `idx_artifacts_s3_key` (UNIQUE)
- `idx_artifacts_tenant_employee` (composite)

## Endpoint API

### POST /artifacts

Crea un nuovo artefatto.

**Request Body:**
```json
{
  "tenant_id": "tenant-1",
  "employee": "finance",
  "kind": "document",
  "content_type": "text/plain",
  "content_base64": "base64-encoded-content",
  "labels": {
    "category": "report",
    "year": 2024
  }
}
```

**Response (201 Created):**
```json
{
  "artifact_id": "uuid",
  "s3_key": "tenant-1/finance/uuid",
  "created_at": "2024-01-12T10:00:00Z"
}
```

### GET /artifacts/{artifact_id}

Recupera i metadata di un artefatto.

**Response (200 OK):**
```json
{
  "artifact_id": "uuid",
  "tenant_id": "tenant-1",
  "employee": "finance",
  "kind": "document",
  "content_type": "text/plain",
  "s3_key": "tenant-1/finance/uuid",
  "labels": {"category": "report"},
  "created_at": "2024-01-12T10:00:00Z",
  "updated_at": "2024-01-12T10:00:00Z"
}
```

### GET /artifacts/{artifact_id}/download

Genera un presigned URL per il download dell'artefatto.

**Query Parameters:**
- `expires_in` (optional): Tempo di scadenza in secondi (default: 3600)

**Response (200 OK):**
```json
{
  "download_url": "https://minio.example.com/presigned-url",
  "expires_in": 3600
}
```

## Configurazione

### Variabili d'Ambiente

- `DATABASE_URL`: Connection string PostgreSQL (default: `postgresql://postgres:postgres@postgres:5432/impresapilot`)
- `MINIO_ENDPOINT`: Endpoint MinIO (default: `minio:9000`)
- `MINIO_ACCESS_KEY`: Access key MinIO (default: `minioadmin`)
- `MINIO_SECRET_KEY`: Secret key MinIO (default: `minioadmin`)
- `MINIO_BUCKET`: Nome bucket (default: `artifacts`)
- `MINIO_USE_SSL`: Usa SSL per MinIO (default: `false`)

## Storage

### S3 Key Structure

Gli artefatti sono salvati in MinIO con la seguente struttura:
```
{tenant_id}/{employee}/{artifact_id}
```

Esempio: `tenant-1/finance/550e8400-e29b-41d4-a716-446655440000`

### Bucket

Il bucket `artifacts` viene creato automaticamente al primo utilizzo se non esiste.

## Test

### Eseguire i Test

```bash
cd services/artifact-service
pip install -r requirements.txt
pytest
```

### Tipi di Test

1. **Unit Tests**: Usano SQLite in-memory e mock di MinIO
2. **Integration Tests**: Possono usare PostgreSQL reale (set `TEST_DB_URL`)

### Mock MinIO

I test mockano il client MinIO (`boto3`) per evitare dipendenze esterne durante i test unitari.

Per test di integrazione con MinIO reale:
```bash
TEST_DB_URL=postgresql://postgres:postgres@localhost:5432/test_impresapilot pytest
```

## Deployment

Il servizio è configurato per essere deployato via Docker Compose. Vedi `infra/compose/docker-compose.yml`.

### Health Check

Endpoint `/health` disponibile per health checks Docker/Kubernetes.

## Note

- Gli artefatti sono salvati con UUID deterministici generati dal servizio
- Il contenuto è codificato in base64 nella richiesta POST
- I presigned URL scadono dopo 1 ora di default (configurabile)
- In caso di errore durante il salvataggio in database, l'artefatto rimane in MinIO (cleanup manuale necessario)

