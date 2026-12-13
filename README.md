# Apex Meta Tracker

An end-to-end data project on top of the Riot Games API: a scheduled, incremental ETL pipeline collects ranked League of Legends matches from Turkey's top three tiers into a layered PostgreSQL warehouse, a FastAPI service serves the aggregates, and a custom web frontend shows which champions are actually winning.

![tests](https://github.com/LocalinTheEngineer/riot-data-pipeline/actions/workflows/ci.yml/badge.svg)

**Status:** running daily on my machine since 12 Dec 2026, with 2,500+ ranked matches from 315 Challenger, Grandmaster and Master players collected so far.

![Home page: the current strongest champion's splash art behind the headline](docs/images/home.png)

## What it does

- **Collects** every Challenger and the top Grandmaster/Master players on the TR server, then their recent ranked solo queue matches.
- **Stores** raw API responses untouched, then flattens them into an analytics table with one row per player per match.
- **Serves** champion statistics (pick rate, win rate, KDA, CS, damage), per-role, per-game-length and per-patch breakdowns, patch-over-patch movers, and pipeline health through a JSON API.
- **Shows** it all in a web app: an interactive meta map of every champion, rising and falling champions between patches, a page per champion, and a pipeline health page.

## Screenshots

**Meta map.** Every champion placed by pick rate and win rate. Blue rings win more than they lose, coral rings lose more. Hover for numbers, click to open the champion.

![Meta map of pick rate against win rate with champion portraits](docs/images/meta-map.png)

**Patch movers.** Win rate change between the last two patches. The hollow dot is the previous patch, the filled dot is now, and every row shows the games behind it.

![Rising and falling champions between patch 16.23 and 16.24](docs/images/patch-movers.png)

**Champion page.** Stat line plus role, game length and patch breakdowns, all respecting the filters.

![Champion page for Ezreal](docs/images/champion.png)

## Architecture

```mermaid
flowchart LR
    riot[Riot Games API<br/>league-v4, match-v5] -->|rate-limited client| extract[extract.py]
    subgraph Postgres warehouse
        raw[(raw.players<br/>raw.matches JSONB)]
        analytics[(analytics.participants)]
        runs[(pipeline_runs)]
    end
    extract --> raw
    raw -->|transform.py| analytics
    extract -. every run logged .-> runs
    analytics --> api[FastAPI<br/>/api/*]
    runs --> api
    api --> web[Web frontend<br/>HTML, CSS, D3]
    scheduler[Windows Task Scheduler<br/>run_pipeline.bat] -->|on login| extract
```

## Engineering decisions

| Decision | Why |
|---|---|
| **Raw and analytics layers** | API responses are stored untouched as JSONB, so transformations can change and be replayed without calling the API again. |
| **Incremental loading** | Match IDs already in the warehouse are skipped, so a run only downloads new games. |
| **Per-run download cap** (`--max-new-matches`) | Keeps run time predictable under the 100 requests / 2 min limit; the backlog carries over to the next run. |
| **Rate-limit aware client** | Tracks both Riot rate-limit windows locally, honours `Retry-After` on 429, backs off exponentially on 5xx. |
| **Idempotent writes** | Every insert uses `ON CONFLICT`, and each match is committed on its own, so a crashed or interrupted run can simply be rerun. |
| **Observability** | Each run is logged with status, duration and row counts. Runs left "running" for over 3 hours are flagged as interrupted. |
| **Sample size guards** | Rankings and patch movers apply a minimum game count, and the UI shows the game count behind every number. |
| **Tests that never touch real data** | API tests build a throwaway `riot_test` database and skip themselves when no Postgres is reachable, so CI stays green. |

## Tech stack

Python 3.12 · PostgreSQL 16 (Docker) · psycopg 3 · FastAPI · D3.js · pytest · GitHub Actions

## Project structure

```
src/            ETL pipeline: Riot client, extract, transform, run logging
sql/schema.sql  Warehouse schema (raw, analytics, pipeline_runs)
api/            FastAPI app, SQL queries, filter / Data Dragon / health helpers
web/            Frontend: index.html, styles.css, app.js, metamap.js (D3 vendored)
tests/          Unit tests and database-backed API tests
run_pipeline.bat  Scheduled entry point: starts Docker if needed, runs the pipeline, logs to logs/
```

## Running it locally

You need Python 3.12, Docker Desktop and a Riot API key from [developer.riotgames.com](https://developer.riotgames.com).

```bash
cp .env.example .env              # put your Riot API key in .env
docker compose up -d              # PostgreSQL
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m src.pipeline --players 30 --matches-per-player 5 --max-new-matches 50   # small first run
python -m uvicorn api.main:app --reload
```

Then open <http://localhost:8000> for the web app and <http://localhost:8000/docs> for the interactive API docs.

To collect every day, register `run_pipeline.bat` with Windows Task Scheduler (or cron on Linux).

## API

| Endpoint | Returns |
|---|---|
| `GET /api/summary` | Match, player and champion counts, last successful run |
| `GET /api/meta` | Filter options: patches, roles, tiers |
| `GET /api/champions` | Per-champion games, pick rate, win rate, KDA |
| `GET /api/champions/{id}` | One champion: stat line plus role, game length and patch breakdowns |
| `GET /api/movers` | Biggest win rate changes between the two latest patches |
| `GET /api/pipeline` | Run history, success rate, daily volume |

Champion endpoints accept `patch`, `role` and `tier` filters, for example `/api/champions?role=MIDDLE&tier=Grandmaster`.

## Tests

```bash
pytest -q
```

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md). Next up: sampling every tier from Iron to Diamond to compare low-elo and high-elo metas, then dbt models and Airflow orchestration.

## Legal

Apex Meta Tracker isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
