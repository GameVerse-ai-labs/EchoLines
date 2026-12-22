CREATE TABLE IF NOT EXISTS weekly_scores (
    player_id TEXT NOT NULL REFERENCES players(id),
    week TEXT NOT NULL,
    stars INTEGER NOT NULL,
    pings_used INTEGER,
    time_seconds DOUBLE PRECISION,
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (player_id, week)
);
