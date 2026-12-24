CREATE TABLE access_keys (
    id uuid PRIMARY KEY,
    key_hash text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL DEFAULT clock_timestamp() + interval '30 days',
    revoked_at timestamptz,
    daily_limit integer NOT NULL CHECK (daily_limit BETWEEN 1 AND 10000)
);
ALTER TABLE sessions ADD COLUMN key_id uuid REFERENCES access_keys(id);
ALTER TABLE sessions ADD COLUMN touched_at timestamptz NOT NULL DEFAULT clock_timestamp();
ALTER TABLE sessions ADD COLUMN quota_window timestamptz NOT NULL DEFAULT clock_timestamp();
ALTER TABLE sessions ADD COLUMN commands_in_window integer NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX one_active_job ON runs(session_id)
    WHERE status IN ('draft','deciding','waiting_approval','approved','ready');
CREATE TABLE faults (
    run_id uuid PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('kill','freeze','drop_after')),
    status text NOT NULL DEFAULT 'queued',
    target_fence bigint,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE request_limits (
    source_hash text NOT NULL,
    bucket timestamptz NOT NULL,
    attempts integer NOT NULL DEFAULT 0,
    PRIMARY KEY (source_hash,bucket)
);
CREATE TABLE provider_calls (
    diagnostic_id uuid PRIMARY KEY,
    run_id uuid UNIQUE REFERENCES runs(id) ON DELETE SET NULL,
    key_id uuid NOT NULL REFERENCES access_keys(id),
    day date NOT NULL DEFAULT (clock_timestamp() AT TIME ZONE 'utc')::date,
    held_micro bigint NOT NULL CHECK (held_micro > 0),
    charged_micro bigint CHECK (charged_micro >= 0),
    status text NOT NULL DEFAULT 'requested',
    prompt_tokens integer,
    completion_tokens integer,
    elapsed_ms integer,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX daily_usage ON provider_calls(day, key_id);
