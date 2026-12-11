-- Two layers:
--   raw.*        exactly what the API returned (never edited, can be replayed)
--   analytics.*  cleaned, flattened tables that dashboards query

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS raw.players (
    puuid          TEXT PRIMARY KEY,
    tier           TEXT,
    league_points  INT,
    wins           INT,
    losses         INT,
    ingested_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.matches (
    match_id     TEXT PRIMARY KEY,
    payload      JSONB NOT NULL,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analytics.participants (
    match_id             TEXT NOT NULL REFERENCES raw.matches(match_id),
    puuid                TEXT NOT NULL,
    champion_name        TEXT NOT NULL,
    team_position        TEXT,
    win                  BOOLEAN NOT NULL,
    kills                INT,
    deaths               INT,
    assists              INT,
    gold_earned          INT,
    damage_to_champions  INT,
    cs                   INT,
    vision_score         INT,
    game_duration_s      INT,
    game_version         TEXT,
    game_start           TIMESTAMPTZ,
    PRIMARY KEY (match_id, puuid)
);

CREATE INDEX IF NOT EXISTS idx_participants_champion ON analytics.participants (champion_name);
CREATE INDEX IF NOT EXISTS idx_participants_version  ON analytics.participants (game_version);

-- Every run is logged: when it ran, whether it failed, how much it fetched.
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id               SERIAL PRIMARY KEY,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at      TIMESTAMPTZ,
    status           TEXT NOT NULL,
    matches_fetched  INT DEFAULT 0,
    error            TEXT
);
