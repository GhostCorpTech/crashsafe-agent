# How much manual work buys protection from a second refund?

**16 of 45 refund requests required review** with the protected agent. Ten of those customers already had a refund in the simulated ledger. Six had none. An operator who pays every open case again would risk sending money twice.

A damaged order qualifies for a ₽2,400 refund. The gateway commits the payment. Its response is lost. The operator sees an unfinished task, while the customer already has the money. Our [recorded comparison](images/comparison.png) shows what happens after a restart.

## We checked the ledger

We used synthetic orders and simulated money. We ran each strategy with the same decision, gateway capabilities and fault location. The observer counted independent gateway receipts after late traffic drained.

<!-- results:begin -->

| Strategy | Trials | Duplicate cases | No posting | Reviews | Confirmed |
|---|---:|---:|---:|---:|---:|
| Naive | 45 | 30 | 0 | 0 | 15 |
| Checkpoints | 45 | 13 | 0 | 0 | 32 |
| Protected | 45 | 0 | 6 | 16 | 29 |

<!-- results:end -->

Posts and reviews overlap. In the protected variant all six empty ledgers remained visible to an operator. The service kept the claimed amount reserved, so another automatic payment could not quietly consume it. Each strategy handled a fixed set of deliberately difficult cases.

## What changes in operations

- A provider that remembers an operation key can return the original receipt. In this experiment every protected claim with that contract reached confirmation.
- Delayed search reduced automatic recovery. Four of the fifteen protected claims with that contract went to review. A search miss can mean the first payment has yet to become visible.
- Without either capability, twelve of the fifteen claims needed review. One delayed payment arrived after the worker had already stopped. The operator needs a fresh statement, amount, order and account before authorizing any compensating action.

The review queue is a real cost. Staffing it requires the merchant's incident rate, reconciliation time and provider reporting lag. This lab measures the shape of the problem. It cannot supply those business inputs. We tested a small, deliberately selected Windows sample. The larger Linux study is pending.

[Reproduce the example](../README.md#reproduce-the-double-refund) · [Read the evidence](NATIVE.md) · [Русский](CASE_STUDY.ru.md)
