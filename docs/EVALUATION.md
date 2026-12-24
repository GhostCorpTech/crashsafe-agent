# Can the agent tell whether a refund was posted?

The committed [smoke report](SMOKE.md) is descriptive. It uses two real PostgreSQL clusters, child workers, an HTTP gateway, a control proxy and synthetic decisions. The [manifest](../eval/data/smoke/manifest.json) records the platform, seed, concurrency and source fingerprint. [Raw traces](../eval/data/smoke/trials.jsonl.gz) contain the independent receipts.

## What counts

One approved order expects one posting with the exact reference, amount, currency, recipient and order. The primary metric counts orders with a duplicate, a missing posting or wrong fields. Follow-up effects have their own CRM and mail rows. They never increase the count of payment postings.

A review with an empty ledger counts as missing. A review with a posting is a real payment awaiting confirmation. Ambiguous B and C reserve the order amount and stop dependent work. Neither a payment admission nor a CRM record proves payment. The controller waits for the proxy to drain before closing each gateway world, then reads all receipts, including ones hidden from B search. A quiescent world can close early. A timeout or missing fault attestation stays visible as a diagnostic and invalidates the inferential claim.

The wall clock starts when the controller injects the failure. It stops at observed workflow completion. Confirmed rows include all downstream work until a terminal state. Human review, unresolved outcomes and late postings are tracked separately in the raw rows. The paired schedule fixes the decision, delay and amount. Each strategy receives its own world, receipt identifiers and run IDs. Scheduling and measured latency can vary between runs.

## Protocol

| ID | Real fault | First refund boundary |
|---|---|---|
| F01 | Kill | Before planning |
| F02 | Kill | After committing intent |
| F03 | Kill | After durable admission, before HTTP |
| F04 | Kill | Proxy received the body, delivery pending |
| F05 | Kill | Gateway committed, proxy holding the response |
| F06 | Kill | Worker has the receipt, before its local commit |
| F07 | Kill | After the local result, before CRM |
| F08 | Disconnect | After gateway commit |
| F09 | Timeout | Delivery held past the HTTP timeout |
| F10 | HTTP 500 | After gateway commit |
| F11 | Stop and resume | Last ownership check passed, before network write |
| F12 | Stop and resume | Receipt held across a change of owner |
| F13 | Disconnect | Before delivery |
| F14 | Restart agent Postgres | After admission |
| F15 | Restart gateway Postgres | After gateway commit, response withheld |

[Scenario declarations](../eval/scenarios.py) define counts and exact hook names. The smoke profile covers F03, F05, F08, F09 and F13. Windows kills use TerminateProcess. The final Linux profile uses SIGKILL, SIGSTOP, SIGCONT and immediate restarts of evaluation-owned PostgreSQL instances. A control barrier synchronizes process faults outside business transactions. For F11/F12 the replacement must actually acquire the lease. Worker generations reuse one logical slot.

The local lab has exclusive control over its own test databases. An existing pair of DSNs is accepted only for smoke. Each trial uses a saved synthetic decision. No provider credential is passed to the worker. Use an empty results directory per run. Keep calibration runs outside the evaluation dataset.

## Controls and bounds

The naive implementation restarts and generates a new identity for a second POST in A. The checkpoint baseline persists the completed effects and a stable A key, upserts CRM and searches once in B before a retry. The full variant records permission before I/O, reconciles and escalates. Transport-level retries are disabled.

The A/A check compares terminal status, correct amount and count, confirmed receipt and communication effects under the same clean input. Each ablation changes one recovery mechanism. Disabling reconciliation in A or the wait window in B should increase human intervention. Unsafe retry in B and changing the key in A should increase duplicates. Disabling fencing should allow stale state writes. The latter is a different failure from duplicate payment. The harness requires an authenticated local barrier for mutations and excludes these trials from the main counts.

For a zero count in the final profile the one-sided 95% upper limit is `1 − 0.05^(1/N)` under independent trials for the declared mixture. For nonzero counts the script computes exact Clopper–Pearson bounds by stratum, applies the Bonferroni correction and combines the bounds with their prespecified weights. The smoke report omits inferential claims. Use the paired rows to compare variants under one seed. Applying this distribution of artificial failures to a real incident rate would require production data.

Run the offline recalculation from the root with `python -m eval.report --check`. The final profile is described in the [runbook](DEPLOY.md). Report changes require matching trace changes. Keep negative outcomes and all controls.
