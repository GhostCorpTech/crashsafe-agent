# The refund that went out twice

*A study case on simulated money. No client data and no real payments.*

A customer reports a broken pair of headphones. The AI agent reads the claim, checks the order and approves ₽2,400. The payment gateway sends the money. At that second the server restarts and the confirmation is lost.

The agent comes back, sees an unfinished claim and pays again. Nobody notices: its own journal shows one refund.

## What we built

An agent that knows the difference between "did not happen" and "I do not know". If it is unsure, it checks with the gateway. If it cannot check, it holds the amount and calls a person with the full history of the claim.

Then we broke it on purpose at the worst possible moments, next to two simpler versions of the same agent.

<!-- headline:begin -->

**3,000 injected failures, 0 double refunds** (95% upper bound 0.10%). Under the same failures an agent with ordinary checkpoints paid twice 926 times, a naive one 2,250 times. The price is manual work: 1,056 of our 3,000 claims went to a person, and in 280 of them the money had not left.

<!-- headline:end -->

<!-- results:begin -->

| What the gateway offers | Failures per agent | Naive: paid twice | Checkpoints: paid twice | Protected: paid twice | Protected: sent to a person | of those, unpaid |
|---|---:|---:|---:|---:|---:|---:|
| A · idempotency key | 1,000 | 750 | 0 | 0 (≤ 0.30%) | 0 | 0 |
| B · delayed search | 1,000 | 750 | 237 | 0 (≤ 0.30%) | 226 | 140 |
| C · neither | 1,000 | 750 | 689 | 0 (≤ 0.30%) | 830 | 140 |

In 2 checkpoint trials the failure was not injected as planned. They stay in the totals and are not counted as double refunds.

<!-- results:end -->

## What this means for a business

**Ask your payment provider one question first:** does it accept an idempotency key? With one, no claim in our test needed a person. Without one, ask whether a payment can be looked up: a search settled most unclear cases, even with a delay. With neither, every lost answer becomes manual work or a double payment.

**A review queue is part of the system.** Some of the claims in it are already paid. An operator needs a fresh statement from the provider before paying, otherwise the double refund comes back by hand.

**The model is the small part.** It reads the claim and proposes an amount. Whether the money may go, how much and how many times is decided by ordinary code that can be tested.

## What we cannot tell you from this

How often it happens in your shop. We placed failures where they hurt most. To estimate the savings you need your own rate of lost answers, the time one check takes and the average refund.

[Try it yourself](../README.md#break-it-yourself) · [Method](EVALUATION.md) · [tech@ghostcorp.online](mailto:tech@ghostcorp.online) · [Русский](CASE_STUDY.ru.md)
