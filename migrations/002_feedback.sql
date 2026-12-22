CREATE TABLE IF NOT EXISTS feedback_reports (
    id TEXT PRIMARY KEY,
    player_id TEXT NOT NULL REFERENCES players(id),
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS feedback_reports_status_idx ON feedback_reports (status);
CREATE INDEX IF NOT EXISTS feedback_reports_player_idx ON feedback_reports (player_id);
