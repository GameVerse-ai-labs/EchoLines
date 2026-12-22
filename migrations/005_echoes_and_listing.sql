ALTER TABLE players
    ADD COLUMN IF NOT EXISTS echoes INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS echo_color TEXT NOT NULL DEFAULT 'world',
    ADD COLUMN IF NOT EXISTS echo_shape TEXT NOT NULL DEFAULT 'circle',
    ADD COLUMN IF NOT EXISTS listed BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE players
SET listed = FALSE
WHERE name_key IN ('browser check', 'deploy check');

CREATE TABLE IF NOT EXISTS player_cosmetics (
    player_id TEXT NOT NULL REFERENCES players(id),
    item_id TEXT NOT NULL,
    bought_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (player_id, item_id)
);

CREATE TABLE IF NOT EXISTS echo_awards (
    player_id TEXT NOT NULL REFERENCES players(id),
    kind TEXT NOT NULL,
    source_key TEXT NOT NULL,
    stars INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    PRIMARY KEY (player_id, kind, source_key)
);
