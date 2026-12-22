ALTER TABLE feedback_reports
    ADD COLUMN IF NOT EXISTS pull_request_url TEXT,
    ADD COLUMN IF NOT EXISTS merge_commit TEXT,
    ADD COLUMN IF NOT EXISTS feature_commit TEXT,
    ADD COLUMN IF NOT EXISTS changed_files JSONB;
