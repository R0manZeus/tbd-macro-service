# Implementation and verification notes

## Source baseline

Extracted from `TradedByDesign(20261212-165304).zip`, specifically:

- `backend/app/services/macro_service.py`
- `backend/app/api/routes/macro.py`
- `backend/app/api/routes/currency.py` (macro-score read contract)
- `backend/app/api/routes/admin.py` (manual macro update contract)
- `backend/app/core/auth.py` (authorization behavior to migrate to Keycloak)
- `backend/app/core/database.py` (Supabase persistence boundary being replaced)

The Phase 1 architecture pack was used for ownership, Keycloak, PostgreSQL, Dapr/Kafka, outbox/event-envelope, and platform-repository boundaries.

## Preserved business behavior

- Macro score weights and thresholds are copied from the monolith scoring functions.
- All eight supported currencies and the operational unemployment benchmark values are retained.
- CAD CPI-trim and CPI-median contribute to core inflation scoring; CPI-common is stored but does not affect scoring.
- `build_macro_driver` keeps the original weighted-contribution wording and direction logic.
- Raw economic observations are stored at higher precision; calculated scores retain the original two-decimal result.

A direct comparison was run against the functions parsed from the monolith source: four representative USD, CAD, JPY and missing-data scoring cases matched exactly.

## Deliberate corrections and boundary changes

1. World Bank observations are dictionaries containing both `value` and `date`. The monolith updater passed those dictionaries directly into calculations and rounding. The new ingestion service extracts numeric values before scoring and records provider periods separately.
2. The OECD lookup uses `CHF` as the currency key, matching the function input; `CHE` remains the OECD reference-area code.
3. Existing OECD core-CPI and Bank of Canada core-CPI helpers are now connected to the non-USD ingestion path. These helpers existed in the monolith but were not called by its `update_macro_scores` function. This is an intentional completion of the provider path and should be validated against live provider responses before enabling production ingestion.
4. Missing observations do not erase previously stored indicator values. The last known value and its observation period are retained when a provider omits a value.
5. Macro persistence and the `macro.data.updated` event are committed through one transactional outbox. A separate relay publishes through Dapr; retries retain the same event ID and use bounded exponential backoff.
6. Macro ingestion is a one-shot job, not an in-process API scheduler. The source monolith had its macro scheduler disabled; this repository does not silently re-enable it. A platform CronJob can be added after provider and cadence validation.
7. Cross-domain comparison, risk-sentiment and central-bank schedule endpoints were not copied into Macro. Their data ownership belongs to Scoring and Events respectively.

## Schema decision

The ZIP did not contain the actual Supabase DDL or migrations. The included PostgreSQL migration is therefore an explicitly proposed service-owned schema based on the observed application read/write contract, not a verified copy of the live database. It must be compared with the actual Supabase table definition before production rollout or historical data migration. The migration has only been rendered to SQL offline; it has not been applied to a database.

## Verification performed in this build environment

- Scoring parity against monolith source: 4/4 representative cases matched.
- Unit/contract tests: 12 passed, 1 skipped.
- The skipped test exercises SQLAlchemy persistence/outbox using `aiosqlite`; that package is declared in `requirements-dev.txt` but was unavailable in this isolated build runtime.
- Python compilation: passed.
- Alembic PostgreSQL migration generation (`alembic upgrade head --sql`): passed.
- Ruff and Docker build: not run because those executables/packages were unavailable in this build runtime. CI installs Ruff and builds the Docker image.
- Live FRED, World Bank, OECD, Bank of Canada, Keycloak and Dapr/Kafka integration: not exercised.

## Before production

- Compare the proposed `macro_scores` schema with the actual Supabase schema and decide the historical migration mapping.
- Validate live provider endpoint responses and data periods, especially OECD and Bank of Canada.
- Configure Keycloak issuer, JWKS URL, audience, admin role and Identity-issued `plan` claim.
- Configure Dapr pub/sub component and verify the topic name with the platform repository.
- Run the full CI pipeline and an integration test against PostgreSQL and Dapr before enabling the CronJob and outbox worker in the cluster.
