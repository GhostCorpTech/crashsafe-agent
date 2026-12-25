# 005 · Ask the model once

**Problem.** Repeating the model call after a crash costs money and can return a different amount for the same claim.

| Option | Why not, or why |
|---|---|
| Ask again on restart | The approval and the journal may refer to different answers. |
| Cache by prompt | Two customers with the same text would share a decision. |
| **Store the validated answer with the claim** | One call, one amount, one approval. |

**Decision.** The answer is validated against a fixed vocabulary and the order balance, then stored. Budget and quota are reserved before the call. If the usage receipt is lost, the reservation stays, because we cannot prove that the call was free.

**A guard the model does not control.** In the first pilot the model approved a claim without an order number. Code now turns such an approval into a request for details. The saved answer is a [regression test](../../tests/test_access.py).

**Evidence.** Races on the budget and cancellation by a closed tab are covered in [`test_access.py`](../../tests/test_access.py) and [`test_live_decision.py`](../../tests/test_live_decision.py).
