# Roadmap

## Phase 1: Working pipeline (skeleton, done)
- [x] Rate-limited Riot API client
- [x] Raw layer in PostgreSQL (JSONB)
- [x] Incremental match loading
- [x] Flatten to `analytics.participants`
- [x] Run logging
- [x] Streamlit dashboard
- [x] Unit tests + GitHub Actions CI

## Phase 2: Scale & schedule
- [x] Collect more players (Grandmaster + Master leagues)
- [x] Per-run download cap (`--max-new-matches`) for predictable run time
- [x] Personal API key (no 24h expiry)
- [ ] Run daily on a schedule (`run_pipeline.bat` + Windows Task Scheduler, later Airflow)
- [ ] Collect 10k+ matches, note the numbers in the README

## Phase 3: Real data-engineering tooling
- [ ] Replace `transform.py` with **dbt** models (staging → marts) + dbt tests
- [ ] Orchestrate with **Airflow** or **Prefect** (extract → transform → tests DAG)
- [ ] Data quality checks (no null champion names, 10 players per match, etc.)

## Phase 4: Analytics & polish
- [ ] Tables: champion stats per patch, item builds, matchup win rates
- [ ] Patch-over-patch win rate change chart
- [ ] Deploy the dashboard (Streamlit Community Cloud + hosted Postgres e.g. Neon/Supabase)
- [ ] Architecture diagram + demo GIF in README
