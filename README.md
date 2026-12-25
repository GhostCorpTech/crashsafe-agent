# crashsafe-agent

[![CI](https://github.com/GhostCorpTech/crashsafe-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/GhostCorpTech/crashsafe-agent/actions/workflows/ci.yml) · [Русский](README.ru.md) · [Try it locally](http://127.0.0.1:8080/) · [Business case](docs/CASE_STUDY.md)

The gateway has committed a refund. The response disappears. Should the next worker pay again?

**0 duplicate refunds in 45 protected trials.** We sent 16 of those claims to review. Six had no posting when the ledger closed. The naive worker duplicated 30 refunds in the same 45 fault locations. [Inspect the native run](docs/NATIVE.md)

![A lost acknowledgement turns a simulated ₽2,400 refund into ₽4,800. The protected worker waits for the receipt.](docs/images/replay.gif)

The key-free lab runs locally. The public server awaits a port and a daily spending limit. [Deployment status](docs/DEPLOY.md)

## Reproduce the double refund

Use Python 3.12 and Docker Compose v2 from the repository root. The helper creates local passwords once. Recorded requests run without model credentials.

~~~powershell
python tools/env.py
~~~

~~~powershell
docker compose up --build -d
~~~

1. Open [the lab](http://127.0.0.1:8080/). Keep **Naive**, gateway **B**, and **Drop response**.
2. Start the damaged-order example, approve ₽2,400 and continue. The proxy closes the connection after the first commit. Read both receipts in the gateway ledger.
3. Choose **Compare with Protected**. Approve the same amount and continue. The new simulation reuses the saved decision and starts with an empty ledger. Watch delayed search find the original posting.
4. Try **C**. The protected worker stops for review when it cannot establish the outcome. Try **A** with a worker crash to see the same idempotency key return the original receipt.

[Comparison](docs/images/comparison.png) · [Manual review](docs/images/review.png) · [Mobile](docs/images/mobile.png) · [Dark theme](docs/images/dark.png)

On Windows with PostgreSQL 18 tools in PATH, Node and uv installed, run the [native launcher](tools/start.ps1) from the project root. It builds missing assets and serves the lab on loopback. The [deployment guide](docs/DEPLOY.md) also covers a custom PostgreSQL binary directory.

## What the observer measured

<!-- results:begin -->

| Strategy | Trials | Duplicate cases | No posting | Reviews | Confirmed |
|---|---:|---:|---:|---:|---:|
| Naive | 45 | 30 | 0 | 0 | 15 |
| Checkpoints | 45 | 13 | 0 | 0 | 32 |
| Protected | 45 | 0 | 6 | 16 | 29 |

<!-- results:end -->

One Windows run per combination of 15 faults, three gateway contracts and three strategies. The 28 control trials are separate. A review can contain an actual posting. The protected worker confirmed 29 refunds. Ten more posted but needed review. The other six stayed unposted. A late commit in F09/C shows why an operator must check before paying again.

These counts describe the simulated gateways. Even under an independent sampling assumption, zero duplicates in 15 trials per mode gives a one-sided 95% upper limit of 18.10%. The planned Linux matrix of 9,000 primary trials is pending. [Protocol](docs/EVALUATION.md) · [Raw receipts](eval/data/native/) · [Live decision pilot](docs/PILOT.md)

## What the live pilot caught

We sent 50 synthetic claims plus three probes to a third-party OpenAI-compatible endpoint. It reported the requested model name and could modify the prompt. 20 claims passed validation and 19 matched both decision and amount. In case 46 an approval lacked the required order reference. Replaying that receipt now exercises a deterministic guard. Visitor-written claims and public hosting remain pending. [Pilot results, usage gaps and limitations](docs/PILOT.md)

## How recovery works

A decision proposes an action. Code checks the order, available balance and plan version. A PostgreSQL transaction saves permission to send before the worker touches the network. A replacement with a new lease generation can reject a stale database write. A packet already in flight can still reach the gateway.

| Gateway capability | Action after an uncertain send |
|---|---|
| A · idempotency key | Replay the frozen payload with the same key. |
| B · delayed lookup | Search for a matching reference and receipt. Escalate after the window. |
| C · neither | Keep funds reserved and request human review. |

CRM uses an upsert. Mail acceptance can remain uncertain. A review blocks downstream steps. The simulator has independent account and gateway databases. No connection to a real payment network is required.

For long-running production workflows we would start with an existing orchestrator. It can resume local work. Choosing a safe action after an ambiguous remote commit still depends on the provider contract.

## Verify the evidence

Set `PYTHONPATH` to `src` for commands importing the application. Only the optional decision pilot uses a model. CI checks the receipts and tables offline.

~~~powershell
python -m eval.report --check
~~~

~~~powershell
python -m tools.evidence --check
~~~

[Architecture and ADRs](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [Setup and operations](docs/DEPLOY.md) · [Roadmap](docs/ROADMAP.md) · [License](LICENSE)

[Email](mailto:tech@ghostcorp.online) · [Telegram](https://t.me/GhostCorpTech) · [GitHub](https://github.com/GhostCorpTech)
