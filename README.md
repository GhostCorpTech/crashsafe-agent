# crashsafe-agent

[![CI](https://github.com/GhostCorpTech/crashsafe-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/GhostCorpTech/crashsafe-agent/actions/workflows/ci.yml) · [Русский](README.ru.md) · [Case study](docs/CASE_STUDY.md)

An AI agent approves a refund and sends the money. The process dies before the answer arrives. What should the next worker do?

<!-- headline:begin -->

**3,000 injected failures, 0 double refunds** (95% upper bound 0.10%). Under the same failures an agent with ordinary checkpoints paid twice 926 times, a naive one 2,250 times. The price is manual work: 1,056 of our 3,000 claims went to a person, and in 280 of them the money had not left.

<!-- headline:end -->

![The same dropped response: the naive agent refunds ₽4,800 for a ₽2,400 claim, the protected one finds the first payment and stops.](docs/images/replay.gif)

This repository is a refund agent, a payment simulator that keeps its own books, and a rig that kills the agent with real `SIGKILL`s, dropped connections and database restarts. All money, orders and emails are simulated. The lab runs on your machine without an API key; a public instance is being prepared.

## Break it yourself

You need Docker Compose v2 and Python 3.

```sh
python tools/env.py
```

```sh
docker compose up --build --wait
```

Open <http://127.0.0.1:8080>. The defaults are already the interesting case: naive agent, gateway B, dropped response.

1. Press **Run experiment**, approve ₽2,400, press **Continue**. The gateway ledger on the right shows two payments. The agent's own journal claims one.
2. Press **Compare with Protected** and approve again. Same decision, same fault, a fresh ledger. The agent searches, gets "not found", waits, finds the first payment and stops at ₽2,400.
3. Switch the gateway to **C** and repeat. Nothing can prove what happened, so the agent holds the amount and calls a person.
4. Before pressing **Continue**, change the amount. The approval you gave is void and the agent asks again.

`docker compose down -v` removes everything. On Windows without Docker, [`tools/start.ps1`](tools/start.ps1) runs the same lab on a local PostgreSQL 18.

## Results

Fifteen kinds of failure, 1,000 injections for every pair of agent and gateway. Payments are counted in the gateway's database, not in ours.

<!-- results:begin -->

| What the gateway offers | Failures per agent | Naive: paid twice | Checkpoints: paid twice | Protected: paid twice | Protected: sent to a person | of those, unpaid |
|---|---:|---:|---:|---:|---:|---:|
| A · idempotency key | 1,000 | 750 | 0 | 0 (≤ 0.30%) | 0 | 0 |
| B · delayed search | 1,000 | 750 | 237 | 0 (≤ 0.30%) | 226 | 140 |
| C · neither | 1,000 | 750 | 689 | 0 (≤ 0.30%) | 830 | 140 |

In 2 checkpoint trials the failure was not injected as planned. They stay in the totals and are not counted as double refunds.

<!-- results:end -->

The checkpoint agent is a fair opponent: it keeps completed steps, a stable idempotency key and searches before repeating. It fails for one reason. It reads "I have no answer" as "it did not happen".

Failures are placed at the worst moments on purpose, so these are not rates you would see in production. [Full matrix by fault](docs/MATRIX.md) · [Method](docs/EVALUATION.md) · [Raw receipts](eval/data/final/)

## Where there is no guarantee

- **Gateway C.** Without a key or a search, "exactly once" is impossible. The agent sends once and hands every unclear case to a person.
- **Gateway B.** The agent never sends twice, but "not found" may mean "not yet". After five seconds of searching the claim goes to a person, and a payment may still land later.
- **A frozen worker.** Fencing stops a stale worker from writing to our database. It cannot recall a request that is already on the wire. Only gateway A makes that harmless.
- **Email.** A lost acknowledgement means a review, not a second letter. We chose a missing email over a duplicate.
- **The operator.** Some of the claims sent for review are already paid. Paying them again by hand brings the double refund back.

## How it works

```mermaid
flowchart LR
  claim[Claim] --> model[Model proposes]
  model --> code[Code checks order and amount]
  code --> human[Person approves above ₽2,000]
  human --> intent[(Journal: sent)]
  intent --> gateway[Payment gateway]
  gateway --> crm[CRM] --> mail[Email]
  gateway -. no answer .-> unknown{unknown}
  unknown -- A: same key --> gateway
  unknown -- B: search and wait --> gateway
  unknown -- C --> review[Person]
```

- The model picks an action and an amount. Code decides whether that is allowed and how to do it. The answer is stored, so a restart never pays for the model twice.
- `sent` is committed **before** the request leaves. A `sent` without a result is `unknown`, never `failed`.
- An approval belongs to one version of the plan. Another amount needs another approval.
- Every write checks a fencing token, so two workers cannot both own a claim.

[Architecture](docs/ARCHITECTURE.md) · [Decision records](docs/adr/) · [Recovery code](src/crashsafe/recovery.py)

Long-running production processes deserve a ready engine such as Temporal or DBOS. This layer is still needed on top. An engine resumes your code, but it does not know whether the refund went through.

## Five minutes for a reviewer

1. [`recovery.py`](src/crashsafe/recovery.py): `choose`, `admit` and `finish` hold the whole policy.
2. [`test_recovery_machine.py`](tests/test_recovery_machine.py): random crashes against the real workflow, plus two controls that remove a safeguard and must fail.
3. [`MATRIX.md`](docs/MATRIX.md#controls): what breaks when each mechanism is switched off.
4. [`INCIDENTS.md`](docs/INCIDENTS.md): what we got wrong and how it surfaced.

Recompute every number in this file from the raw receipts, offline:

```sh
uv run python -m tools.check
```

Run the whole matrix again. It took us 1 h 43 min within a limit of three CPUs and needs no API key:

```sh
docker compose -f docker-compose.eval.yml run --build evaluation
```

## With a live model

The matrix replays recorded decisions, so it costs nothing. Separately we sent 50 synthetic claims to `gpt-6-luna`. Every answer that arrived was correct, but some never arrived. The calls went through a third-party OpenAI-compatible endpoint that reports the model name itself and may alter requests, so this measures the route, not the model. [Pilot and costs](docs/PILOT.md)

---

[Deployment](docs/DEPLOY.md) · [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) · [Apache-2.0](LICENSE)

GhostCorp builds AI automation for business processes. [tech@ghostcorp.online](mailto:tech@ghostcorp.online) · [Telegram](https://t.me/GhostCorpTech)
