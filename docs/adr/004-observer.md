# 004 · Count payments at the gateway

**Problem.** An agent that paid twice usually believes it paid once. Its own journal cannot be the evidence.

| Option | Why not, or why |
|---|---|
| Count from the agent's journal | Misses exactly the failures we are looking for. |
| Use the gateway's public search | Shows payments with a delay and does not exist in A and C. |
| **A separate read-only service over the gateway database** | Sees every committed payment, including ones the search still hides. |

**Decision.** The gateway has its own PostgreSQL cluster. The observer reads it under a role with `SELECT` only. The worker has no address or token for it.

**Evidence.** In F09 with gateway C the payment arrives after the agent has stopped. Only the observer sees it. The harness waits for the proxy to drain and closes the ledger before counting. See the [grants](../../db/gateway/002_observer.sql).
