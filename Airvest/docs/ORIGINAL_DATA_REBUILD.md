# Airvest — Airport Investment Intelligence

A local research prototype for screening US commercial-service airports for terminal expansion, airfield pressure and air service development. A conversational interface invokes deterministic analytics and explains evidence, rather than asking an LLM to calculate investment scores. Scores are relative screening signals, not financial returns or engineering feasibility assessments.

## Run locally

Prerequisites: Python 3.13 (development environment), Docker Compose, Node.js compatible with the supplied Vite version, an OpenAI API key, and access to public aviation datasets. Keep the original frontend package-lock.json in version control.

From the repository root:

```powershell
docker compose up -d
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set OPENAI_API_KEY in backend/.env; select an accessible model. Export agent flags before starting Python (the current API reads them before lazy dotenv initialization):

```powershell
$env:AIRVEST_VERIFY='false'
$env:AIRVEST_ALLOW_DEBUG='false'
python -m app.data.providers.bts_downloader --start-year 2023 --end-year 2026 --segment all
python -m app.data.providers.bts_ontime_downloader --start-year 2023 --start-month 1 --end-year 2026 --end-month 9
```

Obtain the FAA 2025 TAF archive separately and place it at `backend/data/raw/faa/taf/APO100_TAF_Final_2025.zip`. NPIAS is fetched by the FAA ingestion provider. Then:

```powershell
python -m app.data.ingestion all --require-complete
python -m app.pipelines.scoring_pipeline compute --iterations 1000
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check http://127.0.0.1:8000/health and /docs. In a second terminal, from the repository root:

```powershell
cd frontend
npm ci
npm run build
npm run lint
npm run dev
```

Open the URL printed by Vite. The frontend defaults to `/api`; configure the Vite development proxy to forward `/api` to `http://127.0.0.1:8000` if not already present. The Vite configuration and lockfile were not included in the reviewed archive. Do not place API keys in frontend variables. These are reconstruction instructions, not a verified clean installation. Fresh downloads may contain later months or revised records; preserve the original raw files separately for exact data reproducibility.

## Example questions

- Which airports in New England are the best candidates for terminal expansion?
- Why does BGR score higher than BOS for terminal expansion?
- How many passengers departed from SFO in 2026?
- What is the five-year passenger forecast for SFO?
- Can we calculate runway utilization at LAX?

## Documentation

[Architecture](docs/ARCHITECTURE.md) · [Scoring](docs/SCORING_METHODOLOGY.md) · [Data](docs/DATA_SOURCES.md) · [Evaluation](docs/EVALUATION.md) · [Limitations](docs/LIMITATIONS.md)
