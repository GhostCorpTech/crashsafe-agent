CREATE TABLE effects (
    id uuid UNIQUE NOT NULL,
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    step text NOT NULL CHECK (step IN ('refund', 'crm', 'mail')),
    plan_version integer NOT NULL,
    payload jsonb NOT NULL,
    state text NOT NULL DEFAULT 'planned'
        CHECK (state IN ('planned','approved','sent','confirmed','failed','unknown','reconciled','needs_human')),
    idempotency_key text,
    posts integer NOT NULL DEFAULT 0,
    probes integer NOT NULL DEFAULT 0,
    unknown_at timestamptz,
    reconcile_by timestamptz,
    next_probe_at timestamptz,
    last_observation text,
    receipt jsonb,
    PRIMARY KEY (run_id, step),
    FOREIGN KEY (run_id, plan_version) REFERENCES plans(run_id, version)
);

CREATE TABLE attempts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id uuid NOT NULL,
    step text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('send', 'replay', 'lookup')),
    fence bigint NOT NULL,
    admitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    outcome text,
    reason text,
    receipt_id uuid,
    FOREIGN KEY (run_id, step) REFERENCES effects(run_id, step) ON DELETE CASCADE
);

CREATE TABLE reviews (
    run_id uuid NOT NULL,
    step text NOT NULL,
    reason text NOT NULL,
    opened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (run_id, step),
    FOREIGN KEY (run_id, step) REFERENCES effects(run_id, step) ON DELETE CASCADE
);
