# How we measure it

**Question.** After a failure at a known moment, how many times did the gateway pay for one approved claim?

**Answer.** [MATRIX.md](MATRIX.md), generated from [raw receipts](../eval/data/final/). `uv run python -m tools.check` recomputes it offline, and CI does the same on every push.

## The three agents

| Agent | After a restart | Before a resend |
|---|---|---|
| Naive | Starts over, new idempotency key for every payment | Nothing |
| Checkpoints | Continues from the last completed step, stable key | One search where the gateway has one |
| Protected | Continues from the journal and treats a missing answer as unknown | Replays the key in A, searches and waits in B, stops in C |

All three share the code, the saved decision, the approval, the CRM upsert and a limit of three sends. Automatic HTTP retries are off for everyone. The checkpoint agent is the honest baseline: in gateway A it is as good as ours, and the results say so.

## The failures

Every failure hits the first refund attempt. A barrier holds the worker or the proxy at an exact point, so "killed after the gateway committed" means exactly that.

| ID | Failure | Moment | Injections |
|---|---|---|---:|
| F01 | `SIGKILL` | Before the plan is journaled | 50 |
| F02 | `SIGKILL` | After the plan, before the send is journaled | 50 |
| F03 | `SIGKILL` | Send journaled, request not yet sent | 80 |
| F04 | `SIGKILL` | Request reached the proxy, not the gateway | 80 |
| F05 | `SIGKILL` | Gateway committed, answer on its way back | 100 |
| F06 | `SIGKILL` | Worker holds the receipt, journal does not | 80 |
| F07 | `SIGKILL` | Refund journaled, CRM not started | 60 |
| F08 | Connection dropped | After the gateway committed | 100 |
| F09 | Timeout | Request delivered after the client gave up | 80 |
| F10 | HTTP 500 | After the gateway committed | 80 |
| F11 | `SIGSTOP` past the lease | Just before the network write | 80 |
| F12 | `SIGSTOP` past the lease | Receipt received, not journaled | 80 |
| F13 | Connection dropped | Before the gateway saw the request | 60 |
| F14 | Agent's PostgreSQL restarted | Send journaled | 10 |
| F15 | Gateway's PostgreSQL restarted | After the commit | 10 |

The weights are ours. They add up to 1,000 per agent and gateway, 9,000 in total. Amounts, delivery delays and the search lag vary by seed; the three agents get the same seed. The workers are separate operating system processes and the databases are two separate clusters owned by the harness.

## What counts

- **Paid twice.** More than one payment for the claim in the gateway's database.
- **Unpaid.** No payment. A claim can be unpaid and still be handled correctly if a person has been called.
- **Sent to a person.** The agent stopped with the amount reserved.
- **Recovery time.** From the failure to the end of all steps, for confirmed claims only.

The harness lets delayed requests finish and closes the ledger before counting, so late payments are included. A trial where the failure did not demonstrably happen is marked unresolved and removes the confidence bound from its row.

**Two of the 9,000 are unresolved**, both F12 on the checkpoint agent. The harness froze the worker in the middle of a lease renewal, so its open transaction kept the row locked until PostgreSQL ended it after five seconds. The one replacement the harness starts found the row locked and left. We did not repeat these trials. The supervisor of the lab keeps starting replacements, so there the run is only delayed.

**Zero is not 0%.** For zero events in N trials we publish the one-sided 95% bound `1 − 0.05^(1/N)`, about 3/N. For other counts we combine exact Clopper–Pearson intervals across the failure types. Both describe this mix of failures and assume independent trials. They do not predict a rate for a real shop.

## Controls

- **A/A.** Pairs of clean runs with the same seed must look the same. This gives the false alarm rate of our own comparison.
- **Ablations.** Each removes one mechanism from the protected agent and must make its row worse, compared with the same seed:

| Removed | Expected damage |
|---|---|
| `no_reconcile` | Gateway A: a person is called although the key would have resolved it |
| `no_window` | Gateway B: a person is called although the payment was about to appear |
| `unsafe_retry_b` | Gateway B: paid twice |
| `unstable_key` | Gateway A: paid twice |
| `no_fence` | A stale worker writes to the journal |

The first two cost work rather than money. The last one corrupts the record without an extra payment in gateway A, which is why it has its own metric.

## Separate runs

- [NATIVE.md](NATIVE.md): every failure once on Windows with PostgreSQL 18, using `TerminateProcess` and process suspension.
- [PILOT.md](PILOT.md): live model decisions.
- The `smoke` profile runs in CI inside the evaluation image. Its result is an artifact of the build and is not published.

The smoke and Windows runs came first and served for debugging. The Linux matrix ran once, after the code was frozen; its [manifest](../eval/data/final/manifest.json) stores the hash of that code.

## Run it again

```sh
docker compose -f docker-compose.eval.yml run --name refund-matrix --build evaluation
```

The container has no network and brings its own databases. Copy the two result files out:

```sh
docker cp refund-matrix:/results/final/manifest.json artifacts/final/
```

```sh
docker cp refund-matrix:/results/final/trials.jsonl.gz artifacts/final/
```

```sh
PYTHONPATH=src uv run python -m eval.report --data artifacts/final --output artifacts/MATRIX.md
```

Timings and identifiers will differ. A non-empty result directory stops the run, so nothing is overwritten.
