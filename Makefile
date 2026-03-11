PYTHON   := python3.12
SERVICES := api gateway message-processor notification-service archiver

.PHONY: up up-seed down dev-infra migrate seed logs venv $(addprefix venv-,$(SERVICES))

# ── Docker ────────────────────────────────────────────────────────────────────

# Start every service, run migrations (one-shot dev setup — same as bash dev.sh)
up:
	bash dev.sh

# Start with seed data
up-seed:
	bash dev.sh --seed

# Stop everything
down:
	docker compose down

# Start only infrastructure (MySQL, Redis, Kafka) — use this for local development
# where you want to run the application services as plain Python processes.
dev-infra:
	docker compose up -d mysql redis kafka zookeeper
	@echo "Waiting for MySQL to be ready..."
	@until docker compose exec -T mysql mysqladmin ping -u msg -pmsg --silent; do sleep 1; done
	@echo "Infrastructure is ready."

# ── Database ──────────────────────────────────────────────────────────────────

# Apply database migrations (requires the mysql container to be running)
migrate:
	docker compose exec -T mysql mysql -u msg -pmsg messaging < db/migrations/001_initial.sql
	@echo "Migrations applied."

# Insert seed users (requires the mysql container to be running)
seed:
	docker compose exec -T mysql mysql -u msg -pmsg messaging < db/seed.sql
	@echo "Seed data inserted."

# ── Virtual environments ──────────────────────────────────────────────────────

# Create .venv for every service
venv: $(addprefix venv-,$(SERVICES))

# Per-service rule:
#   1. Create the venv
#   2. Upgrade pip
#   3. Install runtime requirements
#   4. Install test requirements if the file exists
#   5. Drop a .pth file so `import shared` resolves without setting PYTHONPATH
define make-venv
venv-$(1):
	$(PYTHON) -m venv services/$(1)/.venv
	services/$(1)/.venv/bin/pip install --upgrade pip -q
	services/$(1)/.venv/bin/pip install -r services/$(1)/requirements.txt
	@if [ -f services/$(1)/requirements-test.txt ]; then \
		services/$(1)/.venv/bin/pip install -r services/$(1)/requirements-test.txt; \
	fi
	@services/$(1)/.venv/bin/python -c \
		"import site; open(site.getsitepackages()[0]+'/messaging.pth','w').write('$(CURDIR)\n')"
	@echo "✓  services/$(1)/.venv ready"
endef

$(foreach svc,$(SERVICES),$(eval $(call make-venv,$(svc))))

# ── Logs ─────────────────────────────────────────────────────────────────────

# Tail logs for a service: make logs svc=api
logs:
	docker compose logs -f $(svc)
