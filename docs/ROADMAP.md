# Roadmap

## Next

- **Public lab.** The [server stack](DEPLOY.md) is ready. Before opening: choose a port and a daily budget, then rehearse on the server.
- **A tool for the operator.** Today a review ends the run. A person should be able to attach a statement from the provider and either confirm the payment or release the reserve, with a second approval for a repeat.
- **Failures during CRM and email.** The matrix breaks the refund step only. The policy for the other two is covered by unit tests, not by injected crashes.

## Known gaps

- Two failures at once, such as a crash during recovery, are covered by the randomized test but not by the matrix.
- The first pilot has unresolved costs. They stay on hold until compared with the provider's bill.
- A backup of one database restored without the other has not been rehearsed.

## Not planned

A general workflow engine, a comparison of existing ones, real payments, several cooperating agents.
