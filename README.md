# Riot Data Pipeline

An incremental ETL pipeline that collects ranked League of Legends match data from the Riot Games API, stores it in a layered PostgreSQL warehouse, and serves meta statistics through a Streamlit dashboard.

![tests](https://github.com/LocalinTheEngineer/riot-data-pipeline/actions/workflows/ci.yml/badge.svg)

## Architecture

```
Riot API ──► extract.py ──► raw.players / raw.matches (JSONB)
                                   │
                              transform.py
                                   ▼
                       analytics.participants ──► Streamlit dashboard
                                   
              pipeline_runs (every run logged: status, row counts, errors)
```

**Design decisions**
- **Raw / analytics layers**: API responses are stored untouched as JSONB, so transformations can be changed and replayed without re-calling the API.
- **Incremental loading**: match IDs already in the warehouse are skipped, so each run only downloads new games.
- **Rate-limit aware client**: tracks Riot's 20 req/s and 100 req/2 min windows locally, honours `Retry-After` on 429, and backs off exponentially on 5xx.
- **Idempotent writes**: every insert uses `ON CONFLICT`, so a run can be repeated safely after a crash.
- **Observability**: each run is recorded in `pipeline_runs`.

## Quick start

```bash
cp .env.example .env            # add your Riot API key
docker compose up -d            # start PostgreSQL
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m src.pipeline --players 20 --matches-per-player 10
streamlit run dashboard/app.py
```

## Tests

```bash
pytest -q
```

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).
