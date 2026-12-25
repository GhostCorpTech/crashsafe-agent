# 005 · Freeze the decision and reserve cost before I/O

Accepted. Repeating inference after a fault can change both the amount and the cost. The API stores a validated decision and a plan version. A comparison reuses the saved output and starts with its own ledger. A live call reserves the declared upper cost and key quota before it leaves the API. Uncertain usage keeps the reservation.

The [comparison test](../../tests/test_demo.py) checks shared decision identity and independent receipts. The [access tests](../../tests/test_access.py) race multiple reservations. The [pilot](../PILOT.md) records format failures and unknown receipts, which keep the estimated total open. A new approved evaluation uses a separate directory.
