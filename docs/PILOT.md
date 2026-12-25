# Does a live model decide like the recorded one?

The fault matrix uses recorded decisions. This page checks that they are realistic: 50 synthetic claims in Russian and English, each sent once, plus three probes for the format, the system prompt and a repeated refund.

<!-- pilots:begin -->

| Model as requested | Claims | Answered | Answer correct | Unusable answer | No answer | Interrupted by us | p50 | Slowest | Known cost | Held for missing usage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `glm-5.3-flash` | 50 | 20 | 19 | 11 | 19 | 0 | 19.8 s | 53.1 s | ₽0.186 | ₽0.462 |
| `gpt-6-luna` | 50 | 41 | 41 | 0 | 5 | 4 | 3.5 s | 55.0 s | ₽0.013 | ₽0.048 |

<!-- pilots:end -->

Both models were called through a third-party OpenAI-compatible endpoint. It reports the model name itself and may change requests, so these numbers describe the route we used. They say nothing about either model or its developer.

## What we learned

- **`gpt-6-luna` is the default for the live lab.** Every answer that came back matched the expected action and the exact amount. Nothing was approved that should not have been.
- **Delivery is the weak spot, not judgement.** The endpoint cuts a stalled call with HTTP 504 after 60 seconds. The lab returns the run to the visitor when that happens and never retries on its own.
- **Four claims were lost by us.** We ran the batch under a shell timeout that killed it with four requests in the air. The plan allowed one request per claim, so we did not send them again. They count as unanswered.
- **A tight output cap wastes money.** In the first batch ten early answers hit a 220-token cap and arrived empty but billed. The cap is now 1,000, because reasoning tokens count towards it.
- **The model can be wrong in a costly way.** In [case 46](../eval/experiments/decision-pilot/case-46.json) `glm-5.3-flash` approved a refund for a claim that said it had no order number. Code now [refuses that](../src/crashsafe/decision.py) whatever the model says.

The two batches ran on different days with different prices, caps and settings. They are not a fair comparison of the models.

## Limits of this check

The expected answers were written by us for a small set. The guard for missing order numbers was added after seeing case 46, so the set is not independent of the code. Correctness means the action and the amount, not the stated reason.

## Cost

Known cost comes from the usage in each response and the price list on the day. A response without usage has an unknown cost, not zero. We hold the most it could have cost. The final bill is with the provider.

[Claims](../eval/fixtures/decisions.jsonl) · [Receipts: luna](../eval/experiments/decision-luna/), [glm](../eval/experiments/decision-pilot/) · [Ledger](../eval/experiments/ledger.json) · [Code](../eval/pilot.py)

A new paid batch needs a new experiment name, a price check and an agreed limit. The script refuses to resend a claim that already has a receipt.
