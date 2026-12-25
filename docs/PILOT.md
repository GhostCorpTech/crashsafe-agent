# Can we use the stored model decisions?

**Only 19 of 50 submissions matched both the target action and the target amount end to end.** Some responses never reached the parser. Among valid decisions the error that matters most to the refund policy occurred on [case 46](../eval/experiments/decision-pilot/case-46.json). The customer asked for a refund and explicitly said the order reference was missing. The response approved a refund anyway.

The live route now requires an explicit R-2048 reference before it accepts an approval. Otherwise the application asks for the missing order ID. We tested the guard against the saved decision and against near-matching order IDs. [Regression](../tests/test_access.py) · [Decision boundary](../src/crashsafe/decision.py)

## One exploratory batch

We requested `glm-5.3-flash` through a third-party OpenAI-compatible endpoint. The endpoint reports model identity and may change requests. Results describe that path, including its response delivery, decoding and local validation. Three preflight calls tested the format, instruction precedence and a duplicate claim. Two passed. Each of the 50 subsequent requests used a different [synthetic claim](../eval/fixtures/decisions.jsonl). Each ID has at most one external attempt. No visitor claim was used.

<!-- results:begin -->

| Claims | Sent | Valid | Decision + amount match | Invalid | No usage |
|---|---:|---:|---:|---:|---:|
| 01–15 | 15 | 4 | 4 | 10 | 1 |
| 16–50 | 35 | 16 | 15 | 1 | 18 |
| All | 50 | 20 | 19 | 11 | 19 |

Usage was available for 34 of 53 attempts, including preflight. Known usage costs an estimated ₽0.185698. The 19 missing receipts hold ₽0.462336 under the declared token envelopes. Total budget accounted for is ₽0.648034. The final bill is unknown.

Across 50 claims the model returned 20 valid decisions. Of these, 19 matched the expected class, 19 also matched the amount. Median response time for valid decisions was 19766 ms.

<!-- results:end -->

A valid response must survive parsing, reason-code, money and field validation. Agreement scores the class and amount in minor units. Reasons and the exact missing-field set are outside the match score. The expectation labels are hand-written for a small synthetic exercise. The fault experiments use one preapproved recorded decision per trial and have separate denominators.

## How to read the failures

- The format probe and ten early claims exhausted the 220-token output cap with unusable decisions. Only the format probe used the original thinking settings. The remaining requests asked the endpoint to disable thinking.
- We kept cases 01–15 untouched and raised the cap to 480 for cases 16–50. The order of expected classes, network conditions, timeouts and tariffs differ between these batches. No causal comparison of the two limits is justified.
- HTTP 504, transport uncertainty and responses without retained usage stay in the denominator. Case 16 returned HTTP 200 while the client lost its usage record. [Incident analysis](INCIDENTS.md) · [Sanitized observations](../eval/experiments/decision-pilot/)
- The experiment changed the optional live response cap to 480 and extended the client deadline to 66 seconds. Live access remains disabled by default. A future server still needs a verified provider-side cost envelope. Replay uses a frozen decision.

## Cost and reproducibility

The local estimate uses the model listing on each batch, with rates per million tokens preserved in [the summary](../eval/experiments/decision-pilot/summary.json). The endpoint supplied no separate fixed request charge. Cached input replaces ordinary input only when explicitly reported. The estimates include format probes, invalid replies and every available usage record. The local reservation budgets up to 2,000 input tokens plus the configured output cap per unresolved call. This is a conservative planning assumption. A billing statement is required to determine the exact debit.

[Ledger](../eval/experiments/ledger.json) · [Definitions and request hashes](../eval/pilot.py)

Recalculate offline after `uv sync --locked` from the repository root. The following commands have no network calls to a model.

~~~powershell
$env:PYTHONPATH = "$PWD/src;$PWD"
~~~

~~~powershell
uv run python -m eval.pilot --check
~~~

~~~powershell
uv run python -m tools.evidence --check
~~~

The saved experiment is closed. Keep its unresolved costs on hold. Each new paid study needs a separate directory, measured tariff, explicit call count, aggregate approval and a fresh estimate.
