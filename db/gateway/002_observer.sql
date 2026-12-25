-- Native test clusters can run without the demo-only login.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ledger_reader') THEN
        GRANT SELECT (id, closed_at) ON worlds TO ledger_reader;
        GRANT SELECT ON payments, gateway_requests, crm_records, mail_acceptances TO ledger_reader;
    END IF;
END $$;
