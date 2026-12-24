# Portable smoke evaluation

Windows · PostgreSQL 18.4 · 45 primary trials · 26 controls · 0 paid calls

Descriptive counts on this host. The final Linux protocol uses a larger sample.

| Variant | Mode | N | Bad | Duplicates | No payment | Wrong fields | Reviews | Unresolved | p50 / p95 ms, confirmed | 95% bound for bad |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | A | 5 | 3 | 3 | 0 | 0 | 0 | 0 | 3454 / 4219 | — |
| naive | B | 5 | 3 | 3 | 0 | 0 | 0 | 0 | 3711 / 4610 | — |
| naive | C | 5 | 3 | 3 | 0 | 0 | 0 | 0 | 2852 / 4203 | — |
| checkpoint | A | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 3141 / 4563 | — |
| checkpoint | B | 5 | 1 | 1 | 0 | 0 | 0 | 0 | 3016 / 4218 | — |
| checkpoint | C | 5 | 3 | 3 | 0 | 0 | 0 | 0 | 2852 / 4219 | — |
| full | A | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 1328 / 4735 | — |
| full | B | 5 | 2 | 0 | 2 | 0 | 2 | 0 | 1844 / 7454 | — |
| full | C | 5 | 2 | 0 | 2 | 0 | 5 | 0 | — / — | — |

## Results by fault

| Fault | Variant | Mode | N | Extra postings | Silent losses | Reviews with payment | Confirmed by agent | Stale writes | 95% upper bound for duplicates¹ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| F03 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | full | B | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F03 | full | C | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F05 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | checkpoint | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F08 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F09 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F09 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F09 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F09 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F09 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F09 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F09 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F09 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F09 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F13 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | full | B | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F13 | full | C | 1 | 0 | 0 | 0 | 0 | 0 | — |

¹ A one-sided upper bound is shown for zero observations in the final profile. Intervals for positive counts are two-sided.

## Controls

A/A outcome comparisons raised 0 alerts in 9 pairs.

| Ablation | Gateway | Expected regression observed |
|---|---|---|
| no_reconcile | A | yes |
| no_window | B | yes |
| unsafe_retry_b | B | yes |
| unstable_key | A | yes |

## Late postings

| Trial | Postings committed after the local outcome |
|---|---:|
| F09-000:full:C | 1 |

The observer supplies posting counts. A missing payment can coexist with an open review. See the raw rows for separately timed process and network evidence.

## Payment integrity by strategy

| Strategy | Primary trials | Duplicate cases | Missing postings | Reviews | Confirmed with correct payment |
|---|---:|---:|---:|---:|---:|
| naive | 15 | 9 | 0 | 0 | 6 |
| checkpoint | 15 | 4 | 0 | 0 | 11 |
| full | 15 | 0 | 4 | 7 | 8 |

## Ordered receipt checks

- CRM · 0 extra effects, 0 missing after a verified refund.
- MAIL · 0 extra effects, 0 missing after a verified refund.

## How to read a zero count

For illustration only, a zero count in 5 independent draws would give a one-sided 95% upper bound of 45.07%. Each cell here uses fixed fault locations with sparse sampling. This is a calculation example, not an estimate of field risk.
