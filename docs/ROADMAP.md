# Release status

| Item | Current state | Acceptance evidence |
|---|---|---|
| Key-free lab | Exercised on Windows with local PostgreSQL | [Desktop and mobile capture](../web/tools/capture.cjs), [comparison](images/comparison.png), [demo tests](../tests/test_demo.py) |
| Recovery matrix | Native pass and independent smoke recorded | [Native receipts](../eval/data/native/), [smoke receipts](../eval/data/smoke/) |
| Final Linux evaluation | Waiting for a Linux Docker host | [Manual workflow](../.github/workflows/matrix.yml), 9,000 primary trials and 28 controls, inspected observer receipts and validated controls |
| Live claims | Pilot collected synthetic responses including format errors and timeouts | [Decision evidence](PILOT.md). Reassess latency and missing usage before opening live access |
| Public site | Deferred by the owner | Choose a server port and daily cap, verify private staging, TLS, WAF, event streaming, expiry, provider limits and restoration |
| Release | Candidate in local Git | Clean upstream CI, approved evaluation, reviewed release assets and owner-issued tag |

## Next engineering checks

- Reconcile each usage gap against the provider account. Keep unknown reservations visible until billing can resolve them.
- Capture a second process-level native run with server-style credentials. Recheck the send barrier when using virtual environments on other Windows builds.
- Exercise bounded review queues with actual operational policies. The lab records an escalation. A real case would need a human workflow, an auditable resolution authority and provider statements.
- Test backup restoration of the independent databases at deliberately different cutoffs. Verify every outstanding reservation before releasing any payment.
- Validate a production adapter against documented idempotency retention, conflict semantics, lookup delays and notification guarantees before connecting it to real funds.
