CREATE TABLE worlds (
    id uuid PRIMARY KEY,
    mode text NOT NULL CHECK (mode IN ('A', 'B', 'C')),
    worker_token_hash text NOT NULL,
    visibility_ms integer NOT NULL CHECK (visibility_ms BETWEEN 0 AND 60000),
    expires_at timestamptz NOT NULL,
    closed_at timestamptz
);

CREATE TABLE payments (
    receipt_id uuid PRIMARY KEY,
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    world_id uuid NOT NULL REFERENCES worlds(id) ON DELETE CASCADE,
    idempotency_key text,
    merchant_ref text NOT NULL,
    payload jsonb NOT NULL,
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    visible_at timestamptz NOT NULL
);
CREATE UNIQUE INDEX payment_keys ON payments(world_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;
CREATE INDEX payment_lookup ON payments(world_id, merchant_ref, visible_at);
CREATE INDEX payments_by_world ON payments(world_id, seq);

CREATE TABLE gateway_requests (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    world_id uuid NOT NULL REFERENCES worlds(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('refund', 'lookup', 'crm', 'mail')),
    outcome text NOT NULL,
    receipt_id uuid,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX requests_by_world ON gateway_requests(world_id, seq);

CREATE TABLE crm_records (
    world_id uuid NOT NULL REFERENCES worlds(id) ON DELETE CASCADE,
    effect_id uuid NOT NULL,
    payload jsonb NOT NULL,
    PRIMARY KEY (world_id, effect_id)
);

CREATE TABLE mail_acceptances (
    receipt_id uuid PRIMARY KEY,
    world_id uuid NOT NULL REFERENCES worlds(id) ON DELETE CASCADE,
    payload jsonb NOT NULL,
    accepted_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
