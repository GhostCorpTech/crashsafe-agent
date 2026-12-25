# What the next worker knows

A refund can be committed while its owner is still waiting for a response. Killing the worker at that instant leaves different truths in two databases. The API exposes both timelines. Recovery has access only to the workflow journal and the public contract of the selected simulated gateway.

~~~mermaid
flowchart LR
  Browser -->|JSON and SSE| API
  API -->|plans, commands, session| J[(Agent Postgres)]
  API -->|opt-in decision| M[Compatible endpoint]
  Runner -->|lease and generation| J
  Runner -->|own child handle| Worker
  Worker -->|intent and receipt| J
  Worker --> Proxy[Fault proxy]
  Proxy --> Gateway
  Gateway --> G[(Gateway Postgres)]
  API --> Observer
  Observer -->|read only| G
~~~

Both the [local](../docker-compose.yml) and [server](../docker-compose.demo.yml) stacks use independent clusters. The coordinator can provision an isolated world, arm a barrier or close the world. The [worker environment](../src/crashsafe/children.py) carries a journal connection, fault transport and barrier settings. It excludes the ledger DSN, observer credential and provider key. Linux process ownership gives the supervisor a concrete child handle to stop. The browser supplies a run ID. It cannot supply an OS PID or a destination URL.

## From claim to approved effect

The live path reserves money and a call slot in a transaction. The model sees synthetic order context and untrusted claim data. The saved decision uses a strict vocabulary, integer minor units and a server-owned order. Amounts above the approval threshold wait for a human. A changed amount creates another plan version and invalidates the old approval. Recorded examples and comparisons bypass the provider. The comparison copies a decision, starts a new world and requires fresh approval.

A committed decision survives a restart. An interrupted provider request can have unknown usage. The reservation survives and a background restart cannot purchase another decision. Model calls are outside the failure matrix. See [the receipts](PILOT.md).

## The hard boundary

1. Claim a due run using a renewable lease and increment its fencing counter. Validate session, approval version and balance while the row is locked.
2. Persist an immutable intent, logical identity and money reservation. Journal permission to send before making a network request. A crash here can leave an empty gateway ledger.
3. Release the database transaction. Execute one HTTP attempt through a real TCP proxy. The controller can hold a worker before send or after it receives a receipt. The proxy can drop the response after the gateway commits.
4. Lock the run again. Check the current generation, validate the receipt and update state. A stale completion cannot publish success. A worker that finds an admitted attempt without its result treats it as uncertain.
5. The gateway contract determines the next action. Verified payment unlocks the CRM update and then the simulated email. A review keeps the remaining work on hold.

| System | Recovery contract | Limit |
|---|---|---|
| A | A stable effect ID and frozen body identify one logical payment. A unique index and payload comparison preserve the first receipt. | Key reuse with changed fields fails. The simulated world must retain the key through the last possible delivery. |
| B | Search by merchant reference with increasing intervals. Verify the matched payload. Stop after the configured window. | A negative result can hide delayed visibility or a request still in flight. One admitted send can leave money unposted. |
| C | Escalate after an ambiguous attempt. | A human needs independent evidence before releasing the reserve. |
| CRM | Stable resource identity and payload-checked PUT. | A conflicting update requires investigation. |
| Email | Avoid another send once acceptance becomes ambiguous. | Mail can be missing. The evidence covers simulator acceptance only. |

A lease protects local writes. A frozen worker can wake after the final check and still deliver a request. F11 and F12 exercise both sides of this boundary. In B and C the protected variant withholds another send. Triaging a delayed payment always requires checking the ledger again. Session cleanup closes the gateway world for writes before deletion.

## Decisions and boundaries

- [001 · Durable workflow](adr/001-journal.md)
- [002 · Search and review](adr/002-search.md)
- [003 · Fencing](adr/003-fencing.md)
- [004 · Receipt witness](adr/004-observer.md)
- [005 · Saved model output](adr/005-decision.md)

The local simulator, API and process controller share a trust boundary. The decision provider, access key, observer and child process have different roles. Database privileges restrict the Compose observer. The harness owns both clusters for measurement and restart. Privileged operators and a malicious host are outside the isolation model.

[SQL migrations](../db/) · [Recovery policy](../src/crashsafe/recovery.py) · [Verification protocol](EVALUATION.md) · [Operational limits](DEPLOY.md)
