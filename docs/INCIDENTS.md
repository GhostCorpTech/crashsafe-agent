# Reproduction notes

## Suspending a launcher on Windows

A process control test observed a different PID at the HTTP barrier than the supervisor had targeted. A Windows virtual environment can start a launcher which waits on the actual interpreter. Suspending the launcher leaves the lease heartbeat running. The worker now starts with the base interpreter and explicit project and virtual-environment import paths. The barrier verifies the actual child identity. The old smoke dataset was replaced by a fresh run. The native run reports process controls separately.

A later full-suite run hit an access error while trying to resume a worker already exiting. The supervisor now records that it has signalled the process and keeps the handle for cleanup. The browser integration tests exercise both forced termination and suspension.

## Lost model usage receipts

The decision endpoint occasionally exceeded its own response deadline. During the second batch a local change to the rate calculator also broke usage parsing on case 16. The gateway had returned HTTP 200. No trustworthy receipt survived. The offline test harness now feeds a successful receipt and a malformed decision through a local mock. The cost ledger retains a full estimate for each missing usage record. Saved case IDs stay spent and the experiment never posts them twice. [Decision report](PILOT.md)
