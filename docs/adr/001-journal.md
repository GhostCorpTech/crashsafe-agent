# 001 · Record the send before it happens

**Problem.** After a crash the next worker sees no result. It cannot tell "never sent" from "sent, answer lost".

| Option | Why not, or why |
|---|---|
| Save the result only | The two cases look identical. This is what the checkpoint baseline does. |
| A workflow engine | It resumes code reliably and would suit production. It still leaves the same question open at the provider boundary, and hides that boundary in a demo about it. |
| **Commit `sent`, then send** | A crash in between costs one unnecessary review. The opposite order can cost a second refund. |

**Decision.** The intent, the reserved amount and the permission to send are committed under the active lease. The HTTP call happens outside any transaction. A `sent` row without a result becomes `unknown`.

**Evidence.** Compare F03 (killed before the request) with F05 (killed after the commit) in the [matrix](../MATRIX.md): in modes B and C the protected agent treats both the same way, because from the journal they are the same. Code: [`admit`](../../src/crashsafe/recovery.py), [schema](../../db/agent/002_effects.sql).

**Revisit** if the process needs parallel branches or timers measured in days.
