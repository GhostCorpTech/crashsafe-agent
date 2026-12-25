# 002 · "Not found" is not an answer

**Problem.** Gateway B can look up a payment by our reference, but new payments show up with a delay, and a request may still be on its way.

| Option | Why not, or why |
|---|---|
| Search once, then resend | Pays twice whenever the search lags. The checkpoint baseline does this. |
| Wait a fixed time, then resend | Rarer duplicates, but still duplicates, and nobody notices them. |
| **Search with growing pauses, then ask a person** | Never resends. The price is a review for every payment that stays invisible past the window. |

**Decision.** Pauses grow from 0.25 to 1.5 seconds inside a five-second window. The amount stays reserved the whole time. A match must agree on every field, not only on the reference.

**Evidence.** The `no_window` ablation sends payable claims to review, and `unsafe_retry_b` pays twice. Both are in the [controls](../MATRIX.md#controls).

**Residual risk.** A payment can stay invisible longer than the window. The column "Reviews with payment" for gateway B in the [matrix](../MATRIX.md#results-by-fault) counts them: the money has left and a person still has to look.
