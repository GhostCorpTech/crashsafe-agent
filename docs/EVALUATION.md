# Can the agent tell whether a refund was posted?

The [native report](NATIVE.md) uses real worker processes, two PostgreSQL clusters and a TCP fault proxy. The saved [manifest](../eval/data/native/manifest.json) identifies the historical environment, seed, concurrency and source fingerprint. The [compressed raw rows](../eval/data/native/trials.jsonl.gz) contain observations, receipts and the generation history. This Windows pass covers every fault once for each variant and gateway. The smaller [smoke report](SMOKE.md) is a separate regression run. Both use fixed approvals and recorded decisions. The [decision pilot](PILOT.md) measures a different question.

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

Run the offline recalculation from the root with `python -m eval.report --check`. The [deployment guide](DEPLOY.md) covers local tooling. Use `python -m tools.evidence --check` to compare the two README tables and both business cases with the native receipts. CI verifies the decision log with `python -m eval.pilot --check` and independently exercises Linux smoke.

## Read the native result

The [strategy totals](NATIVE.md#payment-integrity-by-strategy) distinguish duplicate claims, missing payments, manual review and confirmed success. On mode A the protected worker and the checkpoint baseline each confirmed every primary refund. In B, removing the wait window sends work to review prematurely. Immediate second sends produced duplicates. In C, loss after delivery and loss before delivery can have the same local trace. In F09/C the ledger changed after the local outcome. The 16 protected reviews therefore include ten payments and six empty ledgers.

Every primary request has one approved order and synthetic funds. The naive worker also has a finite request cap and the same decision. The checkpoint baseline uses a stable payment key in A, journals completions, and performs a public search in B. Acknowledged payment, CRM and email steps survive the checkpoint restart. The protected variant adds a durable send boundary, frozen arguments and a bounded evidence policy. CRM and mail metrics cover simulator writes. A successful mail acceptance cannot establish inbox delivery.

Windows uses forced process termination and process suspension. Linux uses SIGKILL, SIGSTOP and SIGCONT. The native run also restarts each owned cluster immediately and checks a new server start time. The evaluation uses one local host and shared scheduling. Different fault points have different risks. The [receipt controls](NATIVE.md#controls) test both repeatability of a clean comparison and the expected degradation after a specific safeguard is removed.

## Reproduce

For an offline check use the existing native traces from this repository. For a new rehearsal, use Python 3.12 with dependencies from `uv sync --locked`. Set `PYTHONPATH` as in [the native launcher](DEPLOY.md#native-lab) and pass a PostgreSQL 18 binary directory. Runs start on loopback with fresh disposable clusters. Keep observations and test tuning in separate directories.

~~~powershell
uv run python -m eval.matrix --profile native --pg-bin "C:/Program Files/PostgreSQL/18/bin" --output artifacts/native
~~~

~~~powershell
uv run python -m eval.report --data artifacts/native --output artifacts/NATIVE.md
~~~

On Linux the declared allocation is **1,000 injections per variant and mode** across F01–F15. A primary matrix contains 9,000 trials. The controls add 28. Each primary fault count appears in [scenarios.py](../eval/scenarios.py). The offline protocol records variation in amount, delivery and lookup visibility. The Linux final run is pending. The [manual workflow](../.github/workflows/matrix.yml) exports the raw data and report for owner review. The command below builds the image and runs the declared distribution in a network-isolated container using its own PostgreSQL binaries. Supply a fresh project name on each later run. A pre-existing nonempty result path aborts early.

~~~sh
docker compose -p refund-final-01 -f docker-compose.eval.yml run --name refund-final-01 --build evaluation
~~~

Copy only the evidence to a new directory, leaving throwaway clusters inside the lab volume.

~~~sh
mkdir -p artifacts/final
~~~

~~~sh
docker cp refund-final-01:/results/final/manifest.json artifacts/final/
~~~

~~~sh
docker cp refund-final-01:/results/final/trials.jsonl.gz artifacts/final/
~~~

~~~sh
uv run python -m eval.report --data artifacts/final --output artifacts/FINAL.md
~~~

~~~sh
uv run python -m eval.report --data artifacts/final --output artifacts/FINAL.md --check
~~~

Before publishing a new result inspect diagnostics, control alerts, observer closure, fault evidence, mismatched amounts and missing operations as well as duplicate counts. A zero cell in the Windows pass remains descriptive. A future Linux result belongs in a separate directory with its own report and profile.

## Trace inspection

~~~python
from pathlib import Path
from eval.report import read, metrics

manifest, trials = read(Path("eval/data/native"))
case = next(r for r in trials if r["id"] == "F09-000:full:C")
print(case["status"], metrics(case))
print(case["terminal_observed_at"])
print([p["committed_at"] for p in case["ledger"]["payments"]])
~~~

The fault plan fixes the point and seed. Host scheduling, UUIDs, ledger timestamps and latencies vary. Committed observational data are the source for published counts. A new run can discover a different outcome. Retain the new manifest and investigate the difference.
