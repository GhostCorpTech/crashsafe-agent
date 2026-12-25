# Architecture

Two databases can disagree about one refund. The agent's journal knows what we intended. The gateway's ledger knows what happened. Everything here exists to close that gap without paying twice.

```mermaid
flowchart LR
  Browser -->|JSON, SSE| API
  API --> J[(Agent PostgreSQL)]
  API -->|only on the visitor's click| M[Model endpoint]
  Supervisor -->|spawns, kills, freezes| Worker
  Supervisor --> J
  Worker -->|lease, intent, receipt| J
  Worker --> Proxy[Fault proxy]
  Proxy --> Gateway
  Gateway --> G[(Gateway PostgreSQL)]
  API --> Observer
  Observer -->|SELECT only| G
```

| Process | Job | Does not have |
|---|---|---|
| [API](../src/crashsafe/api.py) | Sessions, approvals, model call, event stream | Access to the gateway or to processes |
| [Supervisor](../src/crashsafe/runner.py) | One child process per claim, failures, session cleanup | The model key |
| [Worker](../src/crashsafe/worker.py) | Runs one claim and exits | The observer, the ledger, the model key |
| [Fault proxy](../services/fault_proxy/server.py) | Drops, delays or breaks real TCP connections | Databases |
| [Gateway and observer](../services/gateway/app.py) | Payments, CRM, email; independent count | The agent's journal |

## A claim from start to end

1. **Decision.** The model, or a recorded answer, proposes an action and an amount. Code checks the vocabulary, the order balance and, for live text, the order number. The answer is stored once.
2. **Approval.** Above ₽2,000 a person confirms the exact amount. An edit creates a new plan version and revokes the old approval.
3. **Claim.** A worker takes a three-second lease, renews it in the background and raises the fencing token.
4. **Intent.** Under a row lock the worker saves the frozen payload, reserves the amount and commits `sent`.
5. **Send.** One HTTP request, no transaction open, no automatic retry.
6. **Result.** Under the lock again: still the owner? Does every field of the receipt match? Then `confirmed`.
7. **Follow-up.** CRM and email run only after a confirmed refund, by the same rules.

## States of an external action

```mermaid
stateDiagram-v2
  [*] --> planned
  planned --> sent: permission committed
  sent --> confirmed: matching receipt
  sent --> failed: refused on the first attempt
  sent --> unknown: no answer, or a new owner
  unknown --> reconciled: replay or search succeeded
  unknown --> needs_human: contract cannot tell, or window over
```

Approval lives on the plan, not on the action, because CRM and email inherit it.

## What each contract allows

| System | After an unclear send | What is left |
|---|---|---|
| Gateway A | Same key, same payload | The key must live longer than the slowest retry. Changed fields are refused. |
| Gateway B | Search by our reference, check all fields, stop after five seconds | "Not found" may be a delay. The payment can appear later. |
| Gateway C | Stop, keep the reserve, call a person | The person needs evidence from outside the system. |
| CRM | `PUT` to a fixed ID | Safe to repeat. A conflicting record goes to a person. |
| Email | Do not repeat | The letter may be missing. Accepted does not mean delivered. |

## A worker that wakes up late

Fencing protects our database. It cannot protect the gateway, which never sees the token.

- **A:** the late request carries the same key and returns the first receipt.
- **B and C:** the replacement sees `sent` and does not send. If the sleeper then delivers its request, that is the first payment, not the second. It may arrive after the claim went to review.

## Trust

The model's text and the visitor's text are data. Neither can choose a recipient, an address, a tool or a process. The browser knows run IDs only, never process IDs. Each session has its own runs, its own ledger and its own workers.

The operator of the host, the databases and the supervisor trust each other. Protection from a malicious administrator is out of scope.

[Decision records](adr/) · [Method](EVALUATION.md) · [Deployment](DEPLOY.md)
