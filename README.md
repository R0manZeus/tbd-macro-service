# tbd-macro-service

Independent TradedByDesign service owning economic data ingestion, macro scoring, macro-score history and publication of `macro.data.updated` events.

## What was extracted

The business logic is taken from the `backend/app/services/macro_service.py` module in `TradedByDesign(20261212-165304).zip`:

- `calculate_macro_score` — preserved scoring thresholds, currency benchmarks and weights.
- `build_macro_driver` — preserved weighted contribution logic.
- FRED, World Bank, OECD and Bank of Canada provider integrations.
- 10-year TIPS real-yield series (`DFII10`), previously fetched by the monolith's Scoring service through an import from `macro_service.py`.
- CAD CPI-trim, CPI-median and CPI-common fields. CPI-common is stored for reference and is excluded from scoring, as in the source model.

The service fixes a real ingestion defect in the monolith: `fetch_world_bank` returns `{value, date}` objects, but the old updater passed those dictionaries directly to the scoring function and `round()`. The extracted updater now unwraps values and retains observation periods in `observation_metadata`.

The OECD helper's CHF lookup is also corrected to use `CHF` as the currency key (the source mapping used `CHE`, so a call with `CHF` could never find it).

## Service boundaries

This repository intentionally does **not** contain:

- `/macro/comparison`: it combines Central Bank, Macro, Events and Scoring data and is an aggregation responsibility, not Macro ownership.
- `/macro/risk-sentiment`: it derives sentiment from composite currency scores and belongs with Scoring.
- Central-bank decision schedules: owned by Events.
- Direct reads of COT, Central Bank, Identity or Scoring tables.
- Supabase clients or Supabase Auth.
- Kustomize manifests. Canonical service deployment bases and environment overlays are managed in the platform repository according to the agreed repository split.

The legacy macro-score read path is retained as `/api/v1/currency/macro-scores/{currency}` so the frontend route can be migrated through Istio without an unnecessary API break. The manual update path remains `/api/v1/admin/update-macro-manual` but is now protected by Keycloak JWT role validation.

## Data ownership and schema

`macro_scores` is now a service-owned PostgreSQL table. Its columns are based on the actual fields read and written by the inspected monolith code. Raw economic observations use `NUMERIC(18,8)` so source precision is not forcibly rounded; calculated score fields retain the source model's two-decimal outputs. A unique `(currency, source_date)` key preserves the monolith's upsert identity.

`observation_metadata` records the individual provider observation periods because World Bank annual, OECD monthly/quarterly and FRED daily/quarterly observations do not share one common release date. For compatibility, non-USD `source_date` remains the ingestion date used by the old updater; provider periods are not fabricated into a daily release date.

**Migration warning:** this is the proposed new service-owned schema, not a verified copy of the live Supabase DDL. Before applying it to a shared/production database or migrating historical rows, compare it against the actual Supabase table definition, indexes, constraints, nullability and data. Do not point Alembic at the old shared database as a first run.

## Persistence and events

A macro row and its `macro.data.updated` event are written in the same PostgreSQL transaction through an outbox table. A separate worker (`python -m app.workers.outbox_relay`) publishes pending events through the Dapr HTTP pub/sub API. Failed publishes remain pending and are retried with bounded exponential backoff (capped at five minutes); no age-based deletion is performed. Consumers must deduplicate by `event_id`.

The event envelope follows the Phase 1 architecture contract: `event_id`, `event_type`, `schema_version`, `producer`, `occurred_at`, `correlation_id`, `causation_id` and `data`. It carries the overall macro score, the inflation/unemployment/growth components, the macro driver and USD 10-year real yield so Scoring does not need to import Macro code or query Macro tables.

## Ingestion execution

The monolith's macro APScheduler job was disabled in the source archive. This repository does not silently re-enable it or start a scheduler in API replicas. Run a one-shot ingestion with:

```bash
python -m app.jobs.update_macro_scores
```

The eventual Kubernetes CronJob belongs in `tbd-platform-infrastructure` and should be enabled only after provider outputs and ingestion cadence have been validated. API replicas do not run ingestion schedules.

## Configuration

Copy `.env.example` to `.env` for local development. Required settings:

- `DATABASE_URL`: service-owned PostgreSQL connection string.
- `FRED_API_KEY`: required for FRED observations; other provider adapters do not use it. It is mandatory in staging/production.
- `OIDC_ISSUER`, `OIDC_JWKS_URL`, `OIDC_AUDIENCE`: Keycloak settings outside development/test.
- `EVENTS_BACKEND`: `dapr` in the cluster; `log` is for local tests only.

`plan` and role claims are issued by the Identity/Keycloak integration. Macro does not maintain user profiles or subscription records. The plan claim must be populated by the agreed Identity protocol mapper; do not independently invent or persist entitlements here.

## Local development

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Health checks:
- `GET /health/live`
- `GET /health/ready`

API:
- `GET /api/v1/currency/macro-scores/{currency}` — latest macro record (Starter+).
- `GET /api/v1/currency/macro-scores/{currency}/history?limit=30` — macro history (Starter+).
- `POST /api/v1/admin/update-macro-manual` — admin manual update.

The same container image supports three process entrypoints (override the Docker command in the platform repository):
- Default: FastAPI API process.
- `python -m app.jobs.update_macro_scores` — one-shot provider ingestion.
- `python -m app.workers.outbox_relay` — outbox-to-Dapr event relay.

## Tests

```bash
pytest -q
ruff check app tests migrations
```

Tests cover monolith scoring golden cases, CAD CPI-common exclusion, CAD trim/median scoring, provider observation unpacking, and atomic macro-row/outbox persistence using SQLite. External provider APIs and a live Dapr/Kafka broker are not contacted by unit tests.
