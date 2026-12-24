# Makefile tanya-pasal
#
# Semua perintah proyek masuk ke sini (lihat AGENTS.md bagian "Perintah").
#
# Resep sengaja ditulis satu perintah per baris, tanpa builtin shell
# (if, pipe, glob, substitusi), supaya hasilnya sama baik ketika GNU Make
# memakai cmd.exe di Windows maupun /bin/sh di WSL, Linux, dan macOS.
# Pengecekan keberadaan file dilakukan dengan $(wildcard ...) milik Make,
# bukan dengan test/if milik shell, karena alasan yang sama.

.DEFAULT_GOAL := help

COMPOSE ?= docker compose
UV ?= uv
POSTGRES_USER ?= tanyapasal
POSTGRES_DB ?= tanyapasal
GOLANGCI_LINT_VERSION ?= v2.16.0

.PHONY: help up down logs ps psql migrate migrate-down migrate-version \
	    fetch-data ingest test test-go test-py lint lint-go lint-py \
	    lint-frontend eval-cepat eval-penuh dev-backend dev-frontend \
	    install-frontend

help:
	@echo tanya-pasal - daftar target:
	@echo up: nyalakan postgres dan qdrant di latar belakang
	@echo down: matikan stack, volume data tetap ada
	@echo logs: ikuti log semua service
	@echo ps: status container
	@echo psql: buka shell psql ke database lokal
	@echo migrate: jalankan semua migrasi di db/migrations
	@echo migrate-down: mundur satu migrasi
	@echo migrate-version: tampilkan versi skema saat ini
	@echo fetch-data: unduh PDF korpus dari data/manifest.csv ke data/raw
	@echo ingest: jalankan pipeline ingest untuk semua PDF di data/raw
	@echo test: go test dan pytest
	@echo lint: golangci-lint, ruff, dan typecheck frontend
	@echo lint-frontend: tsc --noEmit untuk frontend
	@echo eval-cepat: 4 metrik deterministik lewat /api/retrieve, tanpa LLM
	@echo eval-penuh: eval-cepat plus 4 metrik berbasis jawaban lewat /api/chat
	@echo install-frontend: pasang dependency frontend dari package-lock.json
	@echo dev-backend: jalankan backend Go di port 8000
	@echo dev-frontend: jalankan next dev

# --- stack lokal -----------------------------------------------------------

up:
	$(COMPOSE) up -d postgres qdrant

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

ps:
	$(COMPOSE) ps

psql:
	$(COMPOSE) exec postgres psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

# --- migrasi ---------------------------------------------------------------
#
# Dijalankan lewat service "migrate" di docker-compose.yml, bukan "docker run"
# langsung. Alasannya: path container dan nama jaringan sudah tertulis di YAML,
# jadi tidak ada argumen berbentuk /path di baris perintah yang akan dirusak
# oleh konversi path MSYS di Git Bash.

migrate:
	$(COMPOSE) --profile tools run --rm migrate up

migrate-down:
	$(COMPOSE) --profile tools run --rm migrate down 1

migrate-version:
	$(COMPOSE) --profile tools run --rm migrate version

# --- data ------------------------------------------------------------------

fetch-data:
	$(UV) run --no-project --python 3.12 scripts/fetch_data.py

ifeq ($(wildcard ingest/pipeline.py),)
ingest:
	@echo GAGAL: ingest/pipeline.py belum ada. Target ini aktif setelah pipeline ingest dibuat.
	@exit 2
else
ingest:
	$(UV) run python -m ingest.pipeline
endif

# --- test ------------------------------------------------------------------

test: test-go test-py

ifeq ($(wildcard backend/go.mod),)
test-go:
	@echo GAGAL: backend/go.mod belum ada. Target ini aktif setelah backend Go dibuat.
	@exit 2
else
test-go:
	go test -C backend ./...
endif

ifeq ($(wildcard pyproject.toml),)
test-py:
	@echo GAGAL: pyproject.toml belum ada. Target ini aktif setelah proyek Python dibuat.
	@exit 2
else
test-py:
	$(UV) run pytest
endif

# --- lint ------------------------------------------------------------------

lint: lint-go lint-py lint-frontend

ifeq ($(wildcard backend/go.mod),)
lint-go:
	@echo GAGAL: backend/go.mod belum ada. Target ini aktif setelah backend Go dibuat.
	@exit 2
else
lint-go:
	go run -C backend github.com/golangci/golangci-lint/v2/cmd/golangci-lint@$(GOLANGCI_LINT_VERSION) run ./...
endif

ifeq ($(wildcard pyproject.toml),)
lint-py:
	@echo GAGAL: pyproject.toml belum ada. Target ini aktif setelah proyek Python dibuat.
	@exit 2
else
lint-py:
	$(UV) run ruff check .
	$(UV) run ruff format --check .
endif

ifeq ($(wildcard frontend/package.json),)
lint-frontend:
	@echo GAGAL: frontend/package.json belum ada. Target ini aktif setelah frontend dibuat.
	@exit 2
else
lint-frontend:
	npm --prefix frontend run typecheck
endif

# --- evaluasi --------------------------------------------------------------

ifeq ($(wildcard eval/run_eval.py),)
eval-cepat:
	@echo GAGAL: eval/run_eval.py belum ada. Target ini aktif setelah harness evaluasi dibuat.
	@exit 2
eval-penuh:
	@echo GAGAL: eval/run_eval.py belum ada. Target ini aktif setelah harness evaluasi dibuat.
	@exit 2
else
eval-cepat:
	$(UV) run python eval/run_eval.py --mode cepat
eval-penuh:
	$(UV) run python eval/run_eval.py --mode penuh
endif

# --- backend & frontend ----------------------------------------------------

ifeq ($(wildcard backend/go.mod),)
dev-backend:
	@echo GAGAL: backend/go.mod belum ada. Target ini aktif setelah backend Go dibuat.
	@exit 2
else
dev-backend:
	go run -C backend ./cmd/server
endif

ifeq ($(wildcard frontend/package.json),)
install-frontend:
	@echo GAGAL: frontend/package.json belum ada. Target ini aktif setelah frontend dibuat.
	@exit 2
dev-frontend:
	@echo GAGAL: frontend/package.json belum ada. Target ini aktif setelah frontend dibuat.
	@exit 2
else
install-frontend:
	npm --prefix frontend ci
dev-frontend:
	npm --prefix frontend run dev
endif
