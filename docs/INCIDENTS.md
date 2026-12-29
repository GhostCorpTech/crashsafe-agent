# What broke while we built this

## Closing the tab did not stop the paid call

**Symptom.** None in normal use. We added a test with a stubbed provider that sleeps for 30 seconds and a client that leaves after one. The call kept running.

**Cause.** The API used decorator-style HTTP middleware. It wraps the channel on which the server reports a disconnect, so `request.is_disconnected()` always said no. The abandoned call would have finished and been billed.

**Fix.** The request checks are now a plain ASGI layer. [Test](../tests/test_live_decision.py).

## One dead worker could stop everyone's

**Symptom.** Found in review, reproduced by a test. If a worker exited between the "is it alive" check and the signal, the exception left the supervisor loop. The container restarted and every visitor lost their run.

**Fix.** An unexpected error skips one run for one tick. A second test covers a related case: the database fails right after the signal, and the supervisor must not aim the same fault at the replacement worker. [Tests](../tests/test_supervisor.py).

## Every visitor shared one rate limit

**Symptom.** Found in review. Behind the outer proxy, the inner nginx saw a single Docker address for everybody. Fifteen session attempts a minute was a limit for the whole site.

**Fix.** nginx accepts the forwarded address from private hops only.

## The server stack claimed someone else's network

**Symptom.** On the first real server Docker refused to start the stack: "networks have overlapping IPv4". Our own machines and CI had nothing else in that range.

**Cause.** The API trusted the forwarded visitor address from one fixed IP, so the stack had to reserve a range for it.

**Fix.** Docker picks the range. The API publishes no port, and nginx overwrites the header, so the API can trust its private network. Reproduced with the range occupied, then checked that visitors still have separate limits.

## Half of each recovery was spent compiling Python

**Symptom.** The matrix ran far slower in the container than the waits in it explained.

**Cause.** The image had no bytecode, so each new worker compiled all of its dependencies. It also imported a web framework it never used.

**Fix.** Bytecode is built into the image and the import is gone. A worker loads in 0.48 s instead of 1.06 s.

## A frozen worker kept its row locked

**Symptom.** Two of 9,000 matrix trials never reached their failure.

**Cause.** The worker was suspended inside the short transaction that renews its lease. The lease expired, but the row stayed locked until `idle_in_transaction_session_timeout` closed the connection. The replacement skips locked rows, so it exited.

**Status.** The timeout did its job, and the supervisor retries. The harness starts a single replacement, so it marked the trials unresolved. We publish them that way instead of repeating them.

## Suspending the wrong process on Windows

**Symptom.** A frozen worker kept renewing its lease.

**Cause.** In a Windows virtual environment `python.exe` is a launcher that waits for the real interpreter. We were suspending the launcher.

**Fix.** The supervisor starts the base interpreter directly and the barrier reports the process ID that reached it. The affected dataset was discarded and measured again.

## Paid answers without a usage record

**Symptom.** In the first pilot one call returned HTTP 200, but a bug in our price calculator lost its usage. Others timed out.

**Fix.** Such calls keep their maximum cost on hold and are never resent. [Pilot](PILOT.md).
