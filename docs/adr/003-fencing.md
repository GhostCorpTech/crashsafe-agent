# 003 · A fencing token on every lease

**Problem.** A worker freezes, its lease expires, a replacement finishes the claim, then the first one wakes up and carries on.

| Option | Why not, or why |
|---|---|
| Lease with a timeout | The sleeper checks the clock only when it wakes up, possibly after writing. |
| PostgreSQL advisory lock | Tied to a connection. It disappears on a database restart, which is one of our faults. |
| **Counter raised on every claim, checked in every transaction** | A stale worker cannot write anything. |

**Decision.** `fence` grows with each claim. `guard` locks the row and compares it before any change.

**What it does not do.** The gateway never sees the token. A request sent by a sleeper still arrives. In A the idempotency key absorbs it. In B and C the rule "one send per claim" prevents the replacement from adding a second one.

**Evidence.** F11 freezes the worker just before the network write, F12 just after the receipt. The `no_fence` ablation lets the stale write through. See the [matrix](../MATRIX.md) and [`guard`](../../src/crashsafe/store.py).
