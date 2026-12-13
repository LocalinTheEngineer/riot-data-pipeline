# Roadmap

## Phase 1: Working pipeline (done)
- [x] Rate-limited Riot API client
- [x] Raw layer in PostgreSQL (JSONB)
- [x] Incremental match loading
- [x] Flatten to `analytics.participants`
- [x] Run logging
- [x] Unit tests + GitHub Actions CI

## Phase 2: Scale & schedule (done)
- [x] Collect Grandmaster and Master leagues, not just Challenger
- [x] Per-run download cap (`--max-new-matches`) for predictable run time
- [x] Personal API key (no 24h expiry)
- [x] Run automatically on login (`run_pipeline.bat` + Windows Task Scheduler)

## Phase 2.5: Serving & frontend (done)
- [x] FastAPI service with filterable champion, movers and pipeline endpoints
- [x] Database-backed API tests in an isolated test database
- [x] Web frontend: meta map, patch movers, champion pages, pipeline health
- [x] Retired the first Streamlit prototype

## Phase 3: All tiers
- [ ] Stratified sample of players from Iron to Diamond
- [ ] Record which tier each match was sampled from
- [ ] Compare low-elo and high-elo metas in the frontend

## Phase 4: Data engineering tooling
- [ ] Replace `transform.py` with **dbt** models (staging → marts) and dbt tests
- [ ] Orchestrate with **Airflow** or **Prefect** (extract → transform → tests)
- [ ] Data quality checks (10 participants per match, no null champions, etc.)
- [ ] Postgres service in CI so database tests also run on GitHub

## Phase 5: Polish
- [ ] Champion matchup win rates
- [ ] Deploy (hosted Postgres + API) within Riot's personal key policy
- [ ] Demo GIF in the README
