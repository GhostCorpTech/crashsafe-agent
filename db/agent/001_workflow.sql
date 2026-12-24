CREATE TABLE sessions (
    id uuid PRIMARY KEY,
    token_hash text NOT NULL,
    status text NOT NULL CHECK (status IN ('queued', 'active', 'closed')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL,
    present_until timestamptz NOT NULL,
    closed_at timestamptz,
    is_lab boolean NOT NULL DEFAULT false
);
CREATE INDEX session_queue ON sessions(status, created_at);

CREATE TABLE runs (
    id uuid PRIMARY KEY,
    scenario_id uuid NOT NULL,
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    variant text NOT NULL CHECK (variant IN ('naive', 'checkpoint', 'full')),
    mode text NOT NULL CHECK (mode IN ('A', 'B', 'C')),
    world_token text NOT NULL,
    world_ready boolean NOT NULL DEFAULT false,
    visibility_ms integer NOT NULL CHECK (visibility_ms BETWEEN 0 AND 60000),
    order_id uuid NOT NULL UNIQUE,
    currency text NOT NULL CHECK (currency IN ('RUB', 'USD')),
    recipient text NOT NULL,
    available_minor integer NOT NULL CHECK (available_minor > 0),
    threshold_minor integer NOT NULL CHECK (threshold_minor >= 0),
    plan_version integer NOT NULL DEFAULT 0,
    version integer NOT NULL DEFAULT 1,
    status text NOT NULL DEFAULT 'draft',
    decision jsonb,
    decision_source text,
    decision_id uuid,
    refund_receipt jsonb,
    reserved_minor integer NOT NULL DEFAULT 0 CHECK (reserved_minor >= 0),
    returned_minor integer NOT NULL DEFAULT 0 CHECK (returned_minor >= 0),
    refund_posts integer NOT NULL DEFAULT 0,
    recovery text,
    fence bigint NOT NULL DEFAULT 0,
    owner_slot uuid,
    lease_until timestamptz,
    next_wake_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event_seq bigint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (scenario_id, variant)
);
CREATE INDEX runnable ON runs(next_wake_at, created_at) WHERE status = 'ready';
CREATE INDEX session_runs ON runs(session_id, created_at);

CREATE TABLE plans (
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    version integer NOT NULL,
    payload jsonb NOT NULL,
    manual_required boolean NOT NULL,
    approval text,
    approved_at timestamptz,
    revoked_at timestamptz,
    PRIMARY KEY (run_id, version)
);

CREATE TABLE events (
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    seq bigint NOT NULL,
    kind text NOT NULL,
    details jsonb NOT NULL,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (run_id, seq)
);

CREATE TABLE commands (
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    id uuid NOT NULL,
    fingerprint text NOT NULL,
    result jsonb NOT NULL,
    PRIMARY KEY (session_id, id)
);
