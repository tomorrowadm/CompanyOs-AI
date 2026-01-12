# Policy Configuration

Documentazione per la configurazione delle policy degli employee in ImpresaPilot Appliance.

## Formato Policy

Le policy sono definite in file YAML nella directory `policies/`. Ogni file corrisponde a un employee e definisce:

- `employee_name`: Nome/identificatore dell'employee
- `primary_model`: Modello principale da utilizzare
- `fallback_models`: Lista di modelli di fallback disponibili
- `allowed_tools`: Lista di tool consentiti per l'employee
- `max_context_tokens`: Massimo numero di token nel contesto

### Esempio Policy

```yaml
employee_name: finance
primary_model: gpt-4
fallback_models:
  - gpt-3.5-turbo
  - claude-3-opus
allowed_tools:
  - banking_api
  - financial_calculator
  - report_generator
max_context_tokens: 8192
```

## Tool Usage

### Formato MVP: `requested_tools`

Per richiedere l'uso di tool, includi il campo `requested_tools` nel body della richiesta:

```json
{
  "model": "gpt-4",
  "messages": [
    {"role": "user", "content": "Calculate the interest rate"}
  ],
  "requested_tools": ["banking_api", "financial_calculator"]
}
```

**Formato:**
- `requested_tools`: Array di stringhe con i nomi dei tool richiesti
- Ogni tool deve essere presente in `allowed_tools` della policy dell'employee
- Se un tool non è consentito, la richiesta viene rifiutata con `403 Forbidden`

### Esempio di Richiesta

```bash
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Employee: finance" \
  -d '{
    "model": "gpt-4",
    "messages": [
      {"role": "user", "content": "Generate a financial report"}
    ],
    "requested_tools": ["report_generator"]
  }'
```

### Enforcement

Il sistema verifica che tutti i tool in `requested_tools` siano presenti in `allowed_tools` della policy:

- ✅ **Tutti i tool consentiti**: Richiesta accettata (200 OK)
- ❌ **Almeno un tool non consentito**: Richiesta rifiutata (403 Forbidden)

**Esempio di errore:**

```json
{
  "detail": "Tools not allowed by policy: unauthorized_tool. Allowed tools: banking_api, financial_calculator, report_generator"
}
```

## Policy Disponibili

### Finance (`finance.yaml`)

- **Modello principale**: `gpt-4`
- **Tool consentiti**: `banking_api`, `financial_calculator`, `report_generator`
- **Max context tokens**: 8192

### Legal (`legal.yaml`)

- **Modello principale**: `gpt-4`
- **Tool consentiti**: (definiti nella policy)
- **Max context tokens**: (definito nella policy)

### Commercialista (`commercialista.yaml`)

- **Modello principale**: (definito nella policy)
- **Tool consentiti**: (definiti nella policy)
- **Max context tokens**: (definito nella policy)

### Banking (`banking.yaml`)

- **Modello principale**: (definito nella policy)
- **Tool consentiti**: (definiti nella policy)
- **Max context tokens**: (definito nella policy)

## Validazione

### Header Richiesti

- `X-Employee`: Identificatore dell'employee (obbligatorio)
- `X-Tenant-ID`: Identificatore del tenant (opzionale)

### Validazione Tool

1. Il sistema carica la policy per l'employee specificato in `X-Employee`
2. Se `requested_tools` è presente, verifica che ogni tool sia in `allowed_tools`
3. Se un tool non è consentito, ritorna `403 Forbidden` con dettagli
4. Se tutti i tool sono consentiti, la richiesta procede

### Comportamento

- **Nessun tool richiesto**: Richiesta accettata (anche se policy non permette tool)
- **Lista vuota `[]`**: Richiesta accettata
- **Tool consentiti**: Richiesta accettata
- **Tool non consentiti**: Richiesta rifiutata (403)
- **Mix consentiti/non consentiti**: Richiesta rifiutata (403)

## Best Practices

1. **Definisci tool specifici**: Usa nomi descrittivi e specifici per i tool
2. **Principio del minimo privilegio**: Concedi solo i tool necessari per ogni employee
3. **Documenta i tool**: Mantieni documentazione aggiornata sui tool disponibili
4. **Testa le policy**: Usa `make verify-policy` per verificare l'enforcement

## Verifica Policy

Per verificare che l'enforcement delle policy funzioni correttamente:

```bash
make verify-policy
```

Questo esegue test che verificano:
- Richieste con tool consentiti → 200 OK
- Richieste con tool non consentiti → 403 Forbidden
- Richieste con mix → 403 Forbidden
- Richieste senza tool → 200 OK

## Formato Alternativo (OpenAI)

Il sistema supporta anche il formato OpenAI standard con `tools` e `tool_choice`:

```json
{
  "model": "gpt-4",
  "messages": [...],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "banking_api",
        "description": "..."
      }
    }
  ],
  "tool_choice": "auto"
}
```

Entrambi i formati sono validati contro `allowed_tools` nella policy.

