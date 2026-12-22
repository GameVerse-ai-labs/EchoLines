CREATE TABLE IF NOT EXISTS players (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS campaign_scores (
    player_id TEXT NOT NULL REFERENCES players(id),
    level INTEGER NOT NULL,
    stars INTEGER NOT NULL,
    pings_used INTEGER,
    time_seconds DOUBLE PRECISION,
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (player_id, level)
);

CREATE TABLE IF NOT EXISTS daily_scores (
    player_id TEXT NOT NULL REFERENCES players(id),
    day TEXT NOT NULL,
    stars INTEGER NOT NULL,
    pings_used INTEGER,
    time_seconds DOUBLE PRECISION,
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (player_id, day)
);
