# Native fault evaluation

Windows · PostgreSQL 18.4 · 135 primary trials · 28 controls · 0 paid calls

Descriptive counts on this host. The Linux matrix in MATRIX.md uses a larger sample.

| Variant | Mode | N | Bad | Duplicates | No payment | Wrong fields | Reviews | Unresolved | p50 / p95 ms, confirmed | 95% bound for bad |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | A | 15 | 10 | 10 | 0 | 0 | 0 | 0 | 4516 / 4985 | — |
| naive | B | 15 | 10 | 10 | 0 | 0 | 0 | 0 | 4235 / 5469 | — |
| naive | C | 15 | 10 | 10 | 0 | 0 | 0 | 0 | 4531 / 5469 | — |
| checkpoint | A | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 4156 / 5454 | — |
| checkpoint | B | 15 | 4 | 4 | 0 | 0 | 0 | 0 | 4172 / 5047 | — |
| checkpoint | C | 15 | 9 | 9 | 0 | 0 | 0 | 0 | 4523 / 5062 | — |
| full | A | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 4156 / 4984 | — |
| full | B | 15 | 3 | 0 | 3 | 0 | 4 | 0 | 4234 / 7500 | — |
| full | C | 15 | 3 | 0 | 3 | 0 | 12 | 0 | 4234 / 4250 | — |

## Results by fault

| Fault | Variant | Mode | N | Extra postings | Silent losses | Reviews with payment | Confirmed by agent | Stale writes | 95% upper bound for duplicates¹ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| F01 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F01 | full | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F02 | full | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F03 | full | B | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F03 | full | C | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F04 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F04 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F04 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F04 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F04 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F04 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F04 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F04 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F04 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F05 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F05 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F05 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F06 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F06 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F06 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F06 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F06 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F06 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F06 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F06 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F06 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F07 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F07 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F07 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F07 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F07 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F07 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F07 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F07 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F07 | full | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | checkpoint | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F08 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F08 | full | B | 1 | 0 | 0 | 1 | 0 | 0 | — |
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
| F10 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F10 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F10 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F10 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F10 | checkpoint | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F10 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F10 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F10 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F10 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F11 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F11 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F11 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F11 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F11 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F11 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F11 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F11 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F11 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F12 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F12 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F12 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F12 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F12 | checkpoint | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F12 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F12 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F12 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F12 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |
| F13 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F13 | full | B | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F13 | full | C | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F14 | naive | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | naive | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | naive | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | checkpoint | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | checkpoint | C | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F14 | full | B | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F14 | full | C | 1 | 0 | 0 | 0 | 0 | 0 | — |
| F15 | naive | A | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F15 | naive | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F15 | naive | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F15 | checkpoint | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F15 | checkpoint | B | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F15 | checkpoint | C | 1 | 1 | 0 | 0 | 0 | 0 | — |
| F15 | full | A | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F15 | full | B | 1 | 0 | 0 | 0 | 1 | 0 | — |
| F15 | full | C | 1 | 0 | 0 | 1 | 0 | 0 | — |

¹ A one-sided upper bound is shown for zero observations in the final profile. Intervals for positive counts are two-sided.

## Controls

A/A outcome comparisons raised 0 alerts in 9 pairs.

Each ablation removes one mechanism from the protected agent and replays the same seed.

| Removed mechanism | Gateway | Fault | Pairs | Pairs that got worse in the expected way |
|---|---|---|---:|---:|
| no_reconcile | A | F08 | 1 | 1 |
| no_window | B | F08 | 1 | 1 |
| unsafe_retry_b | B | F08 | 1 | 1 |
| unstable_key | A | F08 | 1 | 1 |
| no_fence | A | F12 | 1 | 1 |

## Late postings

Trials where the gateway committed a payment after the agent had already stopped.

| Fault | Variant | Mode | Trials |
|---|---|---|---:|
| F09 | full | C | 1 |

The observer supplies posting counts. A missing payment can coexist with an open review. See the raw rows for separately timed process and network evidence.

## Payment integrity by strategy

| Strategy | Primary trials | Duplicate cases | Missing postings | Reviews | Confirmed with correct payment |
|---|---:|---:|---:|---:|---:|
| naive | 45 | 30 | 0 | 0 | 15 |
| checkpoint | 45 | 13 | 0 | 0 | 32 |
| full | 45 | 0 | 6 | 16 | 29 |

## Ordered receipt checks

- CRM · 0 extra effects, 0 missing after a verified refund.
- MAIL · 0 extra effects, 0 missing after a verified refund.

## How to read a zero count

For illustration only, a zero count in 15 independent draws would give a one-sided 95% upper bound of 18.10%. Each cell here uses fixed fault locations with sparse sampling. This is a calculation example, not an estimate of field risk.
