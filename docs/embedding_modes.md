# Embedding Modes

Documentazione sulle modalità di embedding supportate e come passare da una modalità all'altra.

## Modalità Supportate

### Fake Mode (Default)

Modalità deterministica basata su hash SHA256. Utilizzata per MVP e testing.

**Caratteristiche:**
- Deterministico: stesso testo = stesso embedding
- Nessuna dipendenza esterna
- Veloce e leggero
- Versione default: `fake-v1`

**Configurazione:**
```bash
EMBEDDING_MODE=fake
ACTIVE_EMBEDDING_VERSION=fake-v1
```

### HTTP Mode (Future)

Modalità che chiama un servizio esterno per generare embeddings.

**Caratteristiche:**
- Richiede servizio embedding esterno
- Embeddings reali (non deterministici)
- Versione configurabile

**Configurazione:**
```bash
EMBEDDING_MODE=http
EMBEDDING_HTTP_URL=http://embedding-service:8000
ACTIVE_EMBEDDING_VERSION=http-v1
```

## Versioning

Il sistema supporta versioning degli embeddings per permettere:
- Migrazione graduale tra versioni
- Reindex controllato
- Coesistenza di multiple versioni

### Versioni Attive

La versione attiva è controllata da `ACTIVE_EMBEDDING_VERSION`:
- Solo i chunk con `embedding_version == ACTIVE_EMBEDDING_VERSION` vengono utilizzati per retrieval
- Permette di avere multiple versioni nel database contemporaneamente

### Colonne Database

- `artifact_chunks.embedding_version`: Versione dell'algoritmo di embedding
- `artifact_chunks.chunking_version`: Versione dell'algoritmo di chunking
- `artifacts.policy_version`: Versione della policy applicata

## Migrazione da Fake a HTTP

### Step 1: Preparazione

1. Assicurati che il servizio embedding sia disponibile
2. Configura le variabili d'ambiente:
   ```bash
   EMBEDDING_MODE=http
   EMBEDDING_HTTP_URL=http://embedding-service:8000
   ACTIVE_EMBEDDING_VERSION=http-v1
   ```

### Step 2: Reindex

Esegui reindex di tutti gli artifacts con la nuova versione:

```bash
REINDEX_EMBEDDING_VERSION=http-v1 \
REINDEX_CHUNKING_VERSION=chunk-v1 \
python3 scripts/reindex_all.py
```

### Step 3: Verifica

1. Verifica che i nuovi chunk siano stati creati:
   ```sql
   SELECT embedding_version, COUNT(*) 
   FROM artifact_chunks 
   GROUP BY embedding_version;
   ```

2. Testa retrieval con la nuova versione:
   ```bash
   ACTIVE_EMBEDDING_VERSION=http-v1 make verify-retrieve
   ```

### Step 4: Switch

Una volta verificato che tutto funziona:
1. Aggiorna `ACTIVE_EMBEDDING_VERSION` in produzione
2. Monitora retrieval per eventuali problemi
3. (Opzionale) Rimuovi vecchi chunk dopo periodo di grazia

## Reindex Controllato

Lo script `scripts/reindex_all.py` permette di reindicizzare tutti gli artifacts con versioni specifiche.

**Uso:**
```bash
REINDEX_EMBEDDING_VERSION=fake-v2 \
REINDEX_CHUNKING_VERSION=chunk-v2 \
python3 scripts/reindex_all.py
```

**Parametri:**
- `REINDEX_EMBEDDING_VERSION`: Versione embedding target (default: `fake-v1`)
- `REINDEX_CHUNKING_VERSION`: Versione chunking target (default: `chunk-v1`)
- `REINDEX_THROTTLE_DELAY`: Delay tra jobs (default: `0.1s`)

**Output:**
- Enqueua job Redis per ogni artifact
- Job contengono `embedding_version` e `chunking_version`
- Indexer worker processa con le versioni specificate

## Implicazioni

### Storage

- Multiple versioni aumentano lo storage necessario
- Considera cleanup periodico di versioni obsolete

### Performance

- Retrieval filtra per `ACTIVE_EMBEDDING_VERSION`
- Index con `embedding_version` per performance ottimali

### Compatibilità

- Vecchi chunk con versioni obsolete non vengono utilizzati
- Permette migrazione graduale senza downtime

## Best Practices

1. **Test in ambiente non-prod**: Testa sempre nuove versioni in ambiente di test
2. **Versionamento semantico**: Usa versioni chiare (es. `fake-v1`, `http-v1`)
3. **Monitoraggio**: Monitora retrieval accuracy dopo cambio versione
4. **Rollback plan**: Mantieni vecchie versioni per periodo di grazia
5. **Documentazione**: Documenta cambiamenti tra versioni

