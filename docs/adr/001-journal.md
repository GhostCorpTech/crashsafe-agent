# 001 · Store the send boundary in PostgreSQL

Accepted. A workflow engine could schedule retries and approvals. A fixed sequence keeps the payment boundary visible in this lab. The effect record and attempts are committed under the active fence. The network call runs outside that transaction. The refund can therefore reach review even if the worker died before writing a byte.

Compare F03 with F06 in the [native report](../NATIVE.md). Inspect the [transaction boundaries](../../src/crashsafe/recovery.py) and the [schema](../../db/agent/002_effects.sql). Reconsider an orchestrator if the workflow needs parallel branches or multi-day timers. Preserve the receiver-specific policy.
