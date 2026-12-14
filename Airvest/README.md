# Airvest — Airport Investment Intelligence

An AI-powered screening platform for US commercial-service airport modernization. The agent selects validated analytical tools; deterministic code computes scores, rankings and evidence. Scores are relative screening signals, not ROI or engineering feasibility assessments.

## Quick start

Prerequisites: Docker Compose, an OpenAI API key, and the versioned public-data PostgreSQL snapshot `snapshot/airvest.dump` (not included in this source archive). Obtain it from the project maintainer or create it from the original populated database as described below. Verify the checksum supplied with the snapshot.

Copy `.env.example` to `.env`. Set distinct URL-safe alphanumeric database passwords, a random JWT secret of at least 32 characters, a login password of at least 12 characters, and your API key. Never commit `.env`.

```sh
docker compose up --build
```

Open http://localhost:8080 and sign in with the configured username/password. The frontend proxies API requests to the backend. Only the frontend is exposed on loopback. The first startup restores the snapshot into a new named PostgreSQL volume. Subsequent startups reuse it. The backend uses a SELECT-only role; ingestion and schema changes require a separate owner connection. If initialization fails, inspect logs before retrying. To reset **only the new portfolio database** (destructive), use `docker compose down -v`, then start again. Do not run that command against the original data project.

### Publish a reproducible snapshot (maintainer, once)

With the original populated `airport-postgres` container running, execute from the new repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/export-snapshot.ps1
```

This exports a custom-format compressed pg_dump without ownership or ACLs. It does not modify the source database. Review the database contents and source redistribution terms before publication. Publish the dump and SHA-256 checksum as a GitHub Release asset (or other versioned storage); the dump is ignored by Git. The consumer must place it at `snapshot/airvest.dump` before the one-command launch. The archive does not contain the complete raw database; the JSON fixtures are only scoring snapshots, not a substitute for route and delay records.

## Architecture

React/TypeScript → Nginx → FastAPI → authenticated agent → validated tools → PostgreSQL. Offline FAA/BTS ingestion, peer normalization, weighted scoring, Monte Carlo sensitivity and confidence calculations are preserved. The runtime database is relational because historical analytics require joins and aggregations. JSONB stores flexible analysis details; JSON fixtures support offline tests. No vector database is needed.

## Evaluation

The original final standalone and conversation evaluation reports are retained under `backend/tests/final_evaluation` and `backend/tests/conversation_evaluation`. Both completed 40/40 requests technically; factual rubric fields were not fully assessed. Standalone average latency was 3.81 s; conversation average 3.47 s. These are historical results, not benchmarks of the secured version.

Offline tests (install backend requirements first):

```sh
cd backend
python -m tests.run_tests
```

The suite uses SQLite fixtures or mocks, not the live API. Diagnostic scripts moved to `backend/diagnostics` are optional research utilities and may require a populated owner database or intermediate files; they are not part of the offline suite. For paid evaluation, obtain a token from POST `/api/auth/login`, set `AIRVEST_EVAL_TOKEN`, and run `python -m tests.run_final_evaluation` or `python -m tests.run_conv_eval` from backend. Set the scripts' API URL to `http://localhost:8080/api/chat` (or use `AIRVEST_EVAL_URL`). For evaluation only, raise `AIRVEST_RATE_LIMIT` to accommodate the batch. Historical debug evidence is preserved, but new public requests do not expose debug traces. The optional answer verifier is not enabled in the secured endpoint because its calls are not covered by the budget wrapper.

## Security and limitations

See [Security](docs/SECURITY.md). This is a local portfolio deployment, not a hardened public SaaS. The model's interpretation may be incorrect. Direct capacity, financial ROI and true unmet demand are not observed. Public datasets may be revised. The complete Docker restore and frontend build require validation on a machine with Docker and the actual database dump.

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Scoring](docs/SCORING_METHODOLOGY.md) · [Data](docs/DATA_SOURCES.md) · [Evaluation](docs/EVALUATION.md) · [Limitations](docs/LIMITATIONS.md)

The linked analytical documents describe the original system; this README and SECURITY.md describe the new runtime configuration.
