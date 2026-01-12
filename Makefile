.PHONY: help up down logs ps db minio verify-e2e verify-artifacts verify-indexer verify-retrieve verify-tenant verify-policy verify-dlp verify-approvals verify-perf verify-restart verify

# Default compose file and directory
COMPOSE_DIR := infra/compose
COMPOSE_FILE := $(COMPOSE_DIR)/docker-compose.yml

# Default service name for db and minio commands
DB_SERVICE := postgres
MINIO_SERVICE := minio

help: ## Mostra questo messaggio di aiuto
	@echo "Comandi disponibili:"
	@echo "  make up             - Avvia tutti i servizi"
	@echo "  make down           - Arresta tutti i servizi"
	@echo "  make logs           - Mostra i log di tutti i servizi"
	@echo "  make ps             - Mostra lo stato dei container"
	@echo "  make db             - Accede al database"
	@echo "  make minio          - Accede a MinIO"
	@echo "  make verify-e2e      - Verifica determinismo E2E (3 cicli completi)"
	@echo "  make verify-artifacts - Verifica integrità artifacts (N=20)"
	@echo "  make verify-indexer  - Verifica idempotenza e retry indexer"
	@echo "  make verify-retrieve - Verifica sanity retrieval (N=10 artifacts)"
	@echo "  make verify-tenant   - Verifica isolamento multi-tenant"
	@echo "  make verify-policy   - Verifica enforcement allowed_tools"
	@echo "  make verify-dlp      - Verifica DLP filters (IBAN/CF masking)"
	@echo "  make verify-approvals - Verifica persistenza approval requests"
	@echo "  make verify-perf    - Benchmark baseline performance (200 artifacts, 10 min)"
	@echo "  make verify-restart - Verifica restart/recovery (chaos light)"
	@echo "  make verify        - Master gate: esegue tutte le verifiche in sequenza"

up: ## Avvia tutti i servizi
	@echo "Avvio dei servizi..."
	@if [ ! -f $(COMPOSE_DIR)/.env ]; then \
		echo "File .env non trovato. Copiando da .env.example..."; \
		cp $(COMPOSE_DIR)/.env.example $(COMPOSE_DIR)/.env; \
		echo "ATTENZIONE: Modifica $(COMPOSE_DIR)/.env prima di usare in produzione!"; \
	fi
	@echo "Verificando Docker..."
	@export DOCKER_HOST="unix://$$HOME/.colima/default/docker.sock" 2>/dev/null || true; \
	docker ps > /dev/null 2>&1 || (echo "Docker non è in esecuzione. Avvio Colima..." && colima start && sleep 10); \
	export DOCKER_HOST="unix://$$HOME/.colima/default/docker.sock" 2>/dev/null || true; \
	cd $(COMPOSE_DIR) && (docker compose up -d 2>&1 || docker-compose up -d 2>&1)
	@echo "Servizi avviati. Usa 'make logs' per vedere i log."

down: ## Arresta tutti i servizi
	@echo "Arresto dei servizi..."
	cd $(COMPOSE_DIR) && docker-compose down
	@echo "Servizi arrestati."

logs: ## Mostra i log di tutti i servizi
	cd $(COMPOSE_DIR) && docker-compose logs -f

ps: ## Mostra lo stato dei container
	cd $(COMPOSE_DIR) && docker-compose ps

db: ## Accede al database PostgreSQL
	@echo "Accesso al database PostgreSQL..."
	cd $(COMPOSE_DIR) && docker-compose exec $(DB_SERVICE) psql -U $$(grep POSTGRES_USER .env | cut -d '=' -f2) -d $$(grep POSTGRES_DB .env | cut -d '=' -f2) || \
	docker-compose exec $(DB_SERVICE) /bin/sh || \
	docker-compose exec $(DB_SERVICE) /bin/bash || \
	echo "Servizio database non disponibile o comando non supportato"

minio: ## Accede a MinIO
	@echo "Accesso a MinIO..."
	cd $(COMPOSE_DIR) && docker-compose exec $(MINIO_SERVICE) /bin/sh || \
	docker-compose exec $(MINIO_SERVICE) /bin/bash || \
	echo "Servizio MinIO non disponibile o comando non supportato"

verify-e2e: ## Verifica determinismo E2E (esegue 3 cicli completi)
	@echo "Eseguendo verifica determinismo E2E..."
	@bash scripts/verify_e2e_determinism.sh

verify-artifacts: ## Verifica integrità artifacts (crea N=20 e verifica DB, MinIO, download, SHA256)
	@echo "Eseguendo verifica integrità artifacts..."
	@echo "Assicurandosi che i servizi siano in esecuzione..."
	@make up > /dev/null 2>&1 || true
	@sleep 10
	@cd tests/verification && python3 -m pytest test_artifact_integrity.py -v

verify-indexer: ## Verifica idempotenza e retry indexer
	@echo "Eseguendo verifica idempotenza e retry indexer..."
	@echo "Assicurandosi che i servizi siano in esecuzione..."
	@make up > /dev/null 2>&1 || true
	@sleep 10
	@cd tests/verification && python3 -m pytest test_indexer_idempotency.py test_indexer_retry.py -v

verify-retrieve: ## Verifica sanity retrieval (crea N=10 artifacts, indicizza, verifica retrieval)
	@echo "Eseguendo verifica sanity retrieval..."
	@echo "Assicurandosi che i servizi siano in esecuzione..."
	@make up > /dev/null 2>&1 || true
	@sleep 10
	@cd tests/verification && python3 -m pytest test_retrieval_sanity.py -v

verify-tenant: ## Verifica isolamento multi-tenant (tenantA vs tenantB)
	@echo "Eseguendo verifica isolamento multi-tenant..."
	@echo "Assicurandosi che i servizi siano in esecuzione..."
	@make up > /dev/null 2>&1 || true
	@sleep 10
	@cd tests/verification && python3 -m pytest test_tenant_isolation.py -v

verify-policy: ## Verifica enforcement allowed_tools per tutte le policy
	@echo "Eseguendo verifica enforcement allowed_tools..."
	@echo "Assicurandosi che i servizi siano in esecuzione..."
	@make up > /dev/null 2>&1 || true
	@sleep 10
	@cd tests/verification && python3 -m pytest test_policy_allowed_tools.py -v

verify-dlp: ## Verifica DLP filters (IBAN/CF masking)
	@echo "Eseguendo verifica DLP filters..."
	@cd tests/verification && python3 -m pytest test_dlp_filter.py -v

verify-approvals: ## Verifica persistenza approval requests (crea 10, riavvia, verifica)
	@echo "Eseguendo verifica persistenza approval requests..."
	@echo "Assicurandosi che i servizi siano in esecuzione..."
	@make up > /dev/null 2>&1 || true
	@sleep 10
	@cd tests/verification && python3 -m pytest test_approval_requests.py -v

verify-perf: ## Benchmark baseline performance (200 artifacts, indexing, retrieval latency)
	@echo "Eseguendo benchmark baseline performance..."
	@bash scripts/verify_performance.sh

verify-restart: ## Verifica restart/recovery (chaos light: restart sequenziale servizi)
	@echo "Eseguendo verifica restart/recovery..."
	@bash scripts/verify_restart_recovery.sh

verify: ## Master gate: esegue tutte le verifiche in sequenza e genera manifest
	@bash scripts/verify_gate.sh

report: ## Genera report di verifica
	@python3 scripts/generate_verification_report.py

go-no-go: ## Esegue decisione go/no-go basata su manifest e benchmark
	@python3 scripts/go_no_go.py

