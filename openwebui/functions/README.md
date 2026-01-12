# Open WebUI Functions

Questo directory contiene le funzioni personalizzate per Open WebUI, incluse Pipe Functions, Filters e Actions.

## Pipe Functions

Le Pipe Functions sono funzioni che processano le richieste prima che vengano inviate al modello LLM. In questo progetto, abbiamo implementato 4 pipe functions per diversi dipartimenti aziendali.

### Pipe Functions Disponibili

1. **employee_finance.py** - Per il dipartimento finanziario
2. **employee_legal.py** - Per il dipartimento legale
3. **employee_commercialista.py** - Per i commercialisti
4. **employee_banking.py** - Per le operazioni bancarie

Ogni pipe function:
- Aggiunge automaticamente l'header `X-Employee` appropriato
- Inoltra la richiesta al Pipelines Gateway (configurato via `PIPELINES_URL`)
- Gestisce timeout ed errori in modo robusto
- Ritorna la risposta JSON dal gateway

## Come Importare e Attivare le Functions in Open WebUI

### Metodo 1: Via Interfaccia WebUI (Raccomandato)

1. **Accedi a Open WebUI**
   - Apri il browser e vai a `http://localhost:3000` (o l'URL del tuo deployment)
   - Effettua il login come amministratore

2. **Vai alle Impostazioni Functions**
   - Clicca sull'icona delle impostazioni (⚙️) in alto a destra
   - Seleziona "Functions" o "Custom Functions" dal menu

3. **Carica le Pipe Functions**
   - Clicca su "Add Function" o "Import Function"
   - Seleziona il tipo "Pipe Function"
   - Per ogni pipe function:
     - Clicca su "Upload" o "Import from File"
     - Seleziona il file dalla directory `openwebui/functions/pipes/`
     - Esempio: `employee_finance.py`

4. **Configura le Variabili d'Ambiente**
   - Assicurati che `PIPELINES_URL` sia configurato correttamente
   - Il valore di default è `http://pipelines-gateway:8000/v1`
   - Puoi configurarlo nelle variabili d'ambiente di Open WebUI o nel file `.env`

5. **Attiva le Functions**
   - Dopo l'import, ogni function dovrebbe essere visibile nella lista
   - Attiva le functions che vuoi utilizzare
   - Puoi assegnare functions specifiche a modelli o utenti

### Metodo 2: Via File System (Deployment Docker)

Se stai usando Docker Compose, puoi montare le functions come volume:

1. **Modifica docker-compose.yml**
   ```yaml
   openwebui:
     image: ghcr.io/open-webui/open-webui:main
     volumes:
       - openwebui_data:/app/backend/data
       - ../../openwebui/functions:/app/functions:ro  # Aggiungi questa riga
     environment:
       - FUNCTIONS_DIR=/app/functions  # Aggiungi questa variabile
   ```

2. **Riavvia i container**
   ```bash
   make down
   make up
   ```

3. **Importa le functions via UI**
   - Le functions saranno disponibili nel file system
   - Segui i passi del Metodo 1 per importarle

### Metodo 3: Via API (Avanzato)

Puoi anche importare le functions via API di Open WebUI:

```bash
# Esempio con curl
curl -X POST http://localhost:3000/api/v1/functions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "employee_finance",
    "type": "pipe",
    "code": "<contenuto del file employee_finance.py>"
  }'
```

## Configurazione

### Variabili d'Ambiente Richieste

- `PIPELINES_URL`: URL del Pipelines Gateway (default: `http://pipelines-gateway:8000/v1`)
  - Per deployment locale: `http://localhost:8000/v1`
  - Per deployment Docker: `http://pipelines-gateway:8000/v1`

### Dipendenze

Le pipe functions richiedono:
- `httpx`: Per le richieste HTTP asincrone
- Python 3.11+

Se stai usando Open WebUI in Docker, queste dipendenze dovrebbero essere già incluse. Se stai usando un'installazione personalizzata, installa httpx:

```bash
pip install httpx
```

## Utilizzo

### Assegnare una Pipe Function a un Modello

1. Vai alle impostazioni del modello in Open WebUI
2. Seleziona "Functions" o "Custom Functions"
3. Scegli la pipe function appropriata (es. `employee_finance` per modelli finanziari)
4. Salva le impostazioni

### Assegnare una Pipe Function a un Utente

1. Vai alle impostazioni utente
2. Seleziona "Functions" o "Custom Functions"
3. Scegli la pipe function appropriata per il ruolo dell'utente
4. Salva le impostazioni

### Testare una Pipe Function

1. Crea una nuova chat in Open WebUI
2. Seleziona un modello che ha la pipe function attivata
3. Invia un messaggio
4. La richiesta verrà automaticamente inoltrata al Pipelines Gateway con l'header `X-Employee` appropriato
5. Verifica i log per confermare che la function è stata eseguita

## Struttura delle Pipe Functions

Ogni pipe function segue questa struttura:

```python
async def pipe(user: Dict[str, Any], body: Dict[str, Any], model: str, messages: list) -> Optional[Dict[str, Any]]:
    """
    Pipe function description
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        messages: List of messages
        
    Returns:
        Response dictionary or error dictionary
    """
    # Implementation
```

### Parametri

- `user`: Dizionario con informazioni sull'utente (id, name, email, etc.)
- `body`: Dizionario con il body della richiesta originale
- `model`: Nome del modello selezionato
- `messages`: Lista di messaggi nel formato OpenAI

### Valore di Ritorno

- **Successo**: Dizionario con la risposta dal Pipelines Gateway (formato OpenAI-compatible)
- **Errore**: Dizionario con chiave `error` contenente `message`, `type`, e opzionalmente `status_code`

## Troubleshooting

### La function non viene eseguita

1. Verifica che la function sia importata e attivata in Open WebUI
2. Controlla i log di Open WebUI per errori
3. Verifica che `PIPELINES_URL` sia configurato correttamente
4. Assicurati che il Pipelines Gateway sia raggiungibile dalla rete di Open WebUI

### Errori di timeout

1. Verifica che il Pipelines Gateway sia in esecuzione
2. Controlla la connettività di rete tra Open WebUI e Pipelines Gateway
3. Aumenta il timeout nella pipe function se necessario (modifica `TIMEOUT`)

### Errori HTTP

1. Verifica che il Pipelines Gateway risponda correttamente
2. Controlla i log del Pipelines Gateway
3. Verifica che l'header `X-Employee` sia corretto
4. Controlla che la policy per l'employee esista in `policies/<employee>.yaml`

## Note

- Le pipe functions sono eseguite **prima** che la richiesta venga inviata al modello LLM
- Se una pipe function ritorna un errore, la richiesta originale può fallire
- Le pipe functions possono modificare i messaggi prima dell'inoltro
- Per ora, le pipe functions inoltrano sempre con `stream: False`

## Filter Functions

Le Filter Functions processano i dati in input o output per applicare trasformazioni, validazioni o controlli.

### Filter Functions Disponibili

#### 1. DLP Filter (`dlp_filter.py`)

**Funzionalità:**
- Maschera dati sensibili nei messaggi utente
- Rileva e maschera IBAN (formato italiano)
- Rileva e maschera Codice Fiscale italiano (CF)

**Pattern rilevati:**
- IBAN: `IT` seguito da 2 cifre e 23 caratteri alfanumerici
- CF: 16 caratteri nel formato standard italiano (6 lettere, 2 cifre, 1 lettera, 2 cifre, 1 lettera, 3 cifre, 1 lettera)

**Esempio:**
```
Input: "Il mio IBAN è IT60X0542811101000000123456 e il CF è RSSMRA80A01H501U"
Output: "Il mio IBAN è ***IBAN*** e il CF è ***CF***"
```

**⚠️ IMPORTANTE: Questo è un filtro OPT-IN**
- Deve essere esplicitamente attivato in Open WebUI
- Non è attivo di default per evitare interferenze non volute

#### 2. Citations Filter (`citations_filter.py`)

**Funzionalità:**
- Verifica che le risposte che menzionano "sources" citino correttamente gli artifact IDs
- Aggiunge un avviso se le fonti non sono citate correttamente

**Logica:**
- Cerca keywords che indicano uso di fonti (source, fonte, document, etc.)
- Verifica presenza di UUID (artifact IDs) nella risposta
- Se fonti menzionate ma nessun artifact ID trovato → aggiunge avviso

**Esempio:**
```
Risposta con fonti ma senza citazioni:
"Secondo i documenti disponibili, il bilancio è positivo."

Output con avviso:
"Secondo i documenti disponibili, il bilancio è positivo.

⚠️ Fonti non citate correttamente"
```

**⚠️ IMPORTANTE: Questo è un filtro OPT-IN**
- Deve essere esplicitamente attivato in Open WebUI
- Utile per garantire trasparenza nelle risposte che usano retrieval

### Come Attivare i Filter (OPT-IN)

I filtri sono **opt-in** e devono essere esplicitamente attivati:

1. **Importa il Filter**
   - Vai a Settings → Functions
   - Seleziona "Filter Function" come tipo
   - Carica il file (es. `dlp_filter.py`)

2. **Attiva il Filter**
   - Dopo l'import, il filter appare nella lista
   - **Devi attivarlo manualmente** (non è attivo di default)
   - Puoi assegnarlo a:
     - Modelli specifici
     - Utenti specifici
     - Globalmente (tutti i modelli/utenti)

3. **Configurazione**
   - I filtri funzionano automaticamente una volta attivati
   - Non richiedono configurazione aggiuntiva

### Struttura delle Filter Functions

```python
def filter(user: Dict[str, Any], body: Dict[str, Any], model: str, messages: list) -> Optional[Dict[str, Any]]:
    """
    Filter function description
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        messages: List of messages (for input filters)
        response: Response dictionary (for output filters)
        
    Returns:
        Modified body/response or None to pass through unchanged
    """
    # Implementation
```

**Note:**
- Input filters: ricevono `messages` e modificano `body`
- Output filters: ricevono `response` e modificano la risposta
- Ritornare `None` significa passare i dati senza modifiche

## Action Functions

Le Action Functions sono triggerate da eventi o azioni specifiche e possono eseguire operazioni side-effect.

### Action Functions Disponibili

#### 1. Approve Sensitive Action (`approve_sensitive_action.py`)

**Funzionalità:**
- Crea una richiesta di approvazione per operazioni sensibili
- Invia la richiesta al Pipelines Gateway endpoint `/internal/approval_requests`
- Ritorna informazioni sulla richiesta creata

**Quando viene triggerata:**
- Può essere attivata manualmente dall'utente
- Può essere configurata per triggerarsi automaticamente in base a condizioni

**Payload inviato:**
```json
{
  "user_id": "user-123",
  "user_name": "John Doe",
  "model": "gpt-4",
  "context": "User message context...",
  "status": "pending",
  "request_type": "sensitive_operation"
}
```

**Risposta:**
```json
{
  "request_id": "approval-abc123",
  "status": "pending",
  "message": "Approval request created (stub)",
  "created_at": "2024-01-12T10:00:00Z"
}
```

**⚠️ IMPORTANTE: Questa è un'action OPT-IN**
- Deve essere esplicitamente attivata e configurata
- Per MVP, l'endpoint è uno stub (non implementa workflow completo)

### Come Attivare le Actions (OPT-IN)

Le actions sono **opt-in** e devono essere esplicitamente configurate:

1. **Importa l'Action**
   - Vai a Settings → Functions
   - Seleziona "Action Function" come tipo
   - Carica il file (es. `approve_sensitive_action.py`)

2. **Configura l'Action**
   - Dopo l'import, configura quando deve essere triggerata:
     - Manualmente (utente la invoca)
     - Automaticamente (in base a condizioni)
   - Assicurati che `PIPELINES_URL` sia configurato correttamente

3. **Testa l'Action**
   - Verifica che l'endpoint `/internal/approval_requests` sia raggiungibile
   - Controlla i log per confermare l'esecuzione

### Struttura delle Action Functions

```python
async def action(
    user: Dict[str, Any],
    body: Dict[str, Any],
    model: str,
    messages: list,
    response: Optional[Dict[str, Any]] = None
) -> Optional[Dict[str, Any]]:
    """
    Action function description
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        messages: List of messages
        response: Optional response from model
        
    Returns:
        Modified response or None
    """
    # Implementation
```

## Esempi di Utilizzo

### Esempio 1: Attivare DLP Filter per Tutti gli Utenti

1. Importa `dlp_filter.py` come Filter Function
2. Vai a Settings → Functions → Filters
3. Attiva `dlp_filter` globalmente
4. Tutti i messaggi utente avranno IBAN e CF mascherati

### Esempio 2: Attivare Citations Filter per un Modello Specifico

1. Importa `citations_filter.py` come Filter Function
2. Vai a Settings → Models → [Seleziona Modello]
3. Attiva `citations_filter` per quel modello
4. Le risposte di quel modello verranno verificate per citazioni corrette

### Esempio 3: Configurare Approve Sensitive Action

1. Importa `approve_sensitive_action.py` come Action Function
2. Configura trigger (es. "quando utente richiede operazione sensibile")
3. Verifica che `PIPELINES_URL` punti a `http://pipelines-gateway:8000`
4. L'action creerà richieste di approvazione quando triggerata

## Best Practices

### Per i Filter

- **Testa sempre prima di attivare**: I filtri modificano i dati, assicurati che non interferiscano con il workflow
- **Monitora i log**: Controlla che i filtri funzionino come previsto
- **Usa filtri specifici**: Attiva solo i filtri necessari per evitare overhead

### Per le Actions

- **Gestisci errori**: Le actions possono fallire, assicurati che non blocchino il flusso principale
- **Logging**: Aggiungi logging dettagliato per tracciare l'esecuzione
- **Timeout**: Configura timeout appropriati per chiamate esterne

## Troubleshooting

### Filter non applica modifiche

1. Verifica che il filter sia **attivato** (opt-in!)
2. Controlla che sia assegnato al modello/utente corretto
3. Verifica i log per errori durante l'esecuzione
4. Assicurati che il filter ritorni i dati modificati (non `None`)

### Action non viene triggerata

1. Verifica la configurazione del trigger
2. Controlla che l'action sia attivata
3. Verifica i log per errori
4. Testa manualmente l'endpoint esterno

## Sviluppo

Per sviluppare nuove functions:

1. **Pipe Functions**: Crea file in `openwebui/functions/pipes/`
2. **Filter Functions**: Crea file in `openwebui/functions/filters/`
3. **Action Functions**: Crea file in `openwebui/functions/actions/`
4. Segui la struttura delle functions esistenti
5. Aggiungi metadati nel docstring (title, version, author)
6. Implementa gestione errori robusta
7. Testa la function in Open WebUI
8. Documenta la function in questo README

