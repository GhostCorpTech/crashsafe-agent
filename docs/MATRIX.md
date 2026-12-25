# Final fault matrix

Linux · PostgreSQL 18.7 (Debian 18.7-1.pgdg12+5) · 9000 primary trials · 1120 controls · 0 paid calls

The individual 95% bounds below assume independent schedules within each declared stratum. They apply to the tested mixture.

| Variant | Mode | N | Bad | Duplicates | No payment | Wrong fields | Reviews | Unresolved | p50 / p95 ms, confirmed | 95% bound for bad |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | A | 1000 | 750 | 750 | 0 | 0 | 0 | 0 | 3732 / 4163 | 68.99–77.90% |
| naive | B | 1000 | 750 | 750 | 0 | 0 | 0 | 0 | 3744 / 4216 | 68.99–77.90% |
| naive | C | 1000 | 750 | 750 | 0 | 0 | 0 | 0 | 3748 / 4132 | 68.99–77.90% |
| checkpoint | A | 1000 | 0 | 0 | 0 | 0 | 0 | 0 | 3716 / 4679 | ≤ 0.299% |
| checkpoint | B | 1000 | 237 | 237 | 0 | 0 | 0 | 1 | 3688 / 4351 | — |
| checkpoint | C | 1000 | 689 | 689 | 0 | 0 | 0 | 1 | 3724 / 4055 | — |
| full | A | 1000 | 0 | 0 | 0 | 0 | 0 | 0 | 3704 / 4662 | ≤ 0.299% |
| full | B | 1000 | 140 | 0 | 140 | 0 | 226 | 0 | 3736 / 7172 | 12.78–21.68% |
| full | C | 1000 | 140 | 0 | 140 | 0 | 830 | 0 | 3735 / 4073 | 12.78–21.68% |

## Results by fault

| Fault | Variant | Mode | N | Extra postings | Silent losses | Reviews with payment | Confirmed by agent | Stale writes | 95% upper bound for duplicates¹ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| F01 | naive | A | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | naive | B | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | naive | C | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | checkpoint | A | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | checkpoint | B | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | checkpoint | C | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | full | A | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | full | B | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F01 | full | C | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | naive | A | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | naive | B | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | naive | C | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | checkpoint | A | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | checkpoint | B | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | checkpoint | C | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | full | A | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | full | B | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F02 | full | C | 50 | 0 | 0 | 0 | 50 | 0 | ≤ 5.816% |
| F03 | naive | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | naive | B | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | naive | C | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | checkpoint | B | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | checkpoint | C | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F03 | full | B | 80 | 0 | 0 | 0 | 0 | 0 | ≤ 3.675% |
| F03 | full | C | 80 | 0 | 0 | 0 | 0 | 0 | ≤ 3.675% |
| F04 | naive | A | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F04 | naive | B | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F04 | naive | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F04 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F04 | checkpoint | B | 80 | 24 | 0 | 0 | 56 | 0 | 20.26–41.28% |
| F04 | checkpoint | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F04 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F04 | full | B | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F04 | full | C | 80 | 0 | 0 | 80 | 0 | 0 | ≤ 3.675% |
| F05 | naive | A | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F05 | naive | B | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F05 | naive | C | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F05 | checkpoint | A | 100 | 0 | 0 | 0 | 100 | 0 | ≤ 2.951% |
| F05 | checkpoint | B | 100 | 29 | 0 | 0 | 71 | 0 | 20.36–38.93% |
| F05 | checkpoint | C | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F05 | full | A | 100 | 0 | 0 | 0 | 100 | 0 | ≤ 2.951% |
| F05 | full | B | 100 | 0 | 0 | 0 | 100 | 0 | ≤ 2.951% |
| F05 | full | C | 100 | 0 | 0 | 100 | 0 | 0 | ≤ 2.951% |
| F06 | naive | A | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F06 | naive | B | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F06 | naive | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F06 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F06 | checkpoint | B | 80 | 16 | 0 | 0 | 64 | 0 | 11.89–30.44% |
| F06 | checkpoint | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F06 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F06 | full | B | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F06 | full | C | 80 | 0 | 0 | 80 | 0 | 0 | ≤ 3.675% |
| F07 | naive | A | 60 | 60 | 0 | 0 | 0 | 0 | 94.04–100.00% |
| F07 | naive | B | 60 | 60 | 0 | 0 | 0 | 0 | 94.04–100.00% |
| F07 | naive | C | 60 | 60 | 0 | 0 | 0 | 0 | 94.04–100.00% |
| F07 | checkpoint | A | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F07 | checkpoint | B | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F07 | checkpoint | C | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F07 | full | A | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F07 | full | B | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F07 | full | C | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F08 | naive | A | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F08 | naive | B | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F08 | naive | C | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F08 | checkpoint | A | 100 | 0 | 0 | 0 | 100 | 0 | ≤ 2.951% |
| F08 | checkpoint | B | 100 | 25 | 0 | 0 | 75 | 0 | 16.88–34.66% |
| F08 | checkpoint | C | 100 | 100 | 0 | 0 | 0 | 0 | 96.38–100.00% |
| F08 | full | A | 100 | 0 | 0 | 0 | 100 | 0 | ≤ 2.951% |
| F08 | full | B | 100 | 0 | 0 | 20 | 80 | 0 | ≤ 2.951% |
| F08 | full | C | 100 | 0 | 0 | 100 | 0 | 0 | ≤ 2.951% |
| F09 | naive | A | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F09 | naive | B | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F09 | naive | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F09 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F09 | checkpoint | B | 80 | 44 | 0 | 0 | 36 | 0 | 43.47–66.15% |
| F09 | checkpoint | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F09 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F09 | full | B | 80 | 0 | 0 | 21 | 59 | 0 | ≤ 3.675% |
| F09 | full | C | 80 | 0 | 0 | 80 | 0 | 0 | ≤ 3.675% |
| F10 | naive | A | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F10 | naive | B | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F10 | naive | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F10 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F10 | checkpoint | B | 80 | 18 | 0 | 0 | 62 | 0 | 13.91–33.21% |
| F10 | checkpoint | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F10 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F10 | full | B | 80 | 0 | 0 | 18 | 62 | 0 | ≤ 3.675% |
| F10 | full | C | 80 | 0 | 0 | 80 | 0 | 0 | ≤ 3.675% |
| F11 | naive | A | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F11 | naive | B | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F11 | naive | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F11 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F11 | checkpoint | B | 80 | 58 | 0 | 0 | 22 | 0 | 61.38–81.90% |
| F11 | checkpoint | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F11 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F11 | full | B | 80 | 0 | 0 | 27 | 53 | 0 | ≤ 3.675% |
| F11 | full | C | 80 | 0 | 0 | 80 | 0 | 0 | ≤ 3.675% |
| F12 | naive | A | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F12 | naive | B | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F12 | naive | C | 80 | 80 | 0 | 0 | 0 | 0 | 95.49–100.00% |
| F12 | checkpoint | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F12 | checkpoint | B | 80 | 21 | 0 | 0 | 58 | 0 | — |
| F12 | checkpoint | C | 80 | 79 | 0 | 0 | 0 | 0 | — |
| F12 | full | A | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F12 | full | B | 80 | 0 | 0 | 0 | 80 | 0 | ≤ 3.675% |
| F12 | full | C | 80 | 0 | 0 | 80 | 0 | 0 | ≤ 3.675% |
| F13 | naive | A | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | naive | B | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | naive | C | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | checkpoint | A | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | checkpoint | B | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | checkpoint | C | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | full | A | 60 | 0 | 0 | 0 | 60 | 0 | ≤ 4.870% |
| F13 | full | B | 60 | 0 | 0 | 0 | 0 | 0 | ≤ 4.870% |
| F13 | full | C | 60 | 0 | 0 | 0 | 0 | 0 | ≤ 4.870% |
| F14 | naive | A | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | naive | B | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | naive | C | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | checkpoint | A | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | checkpoint | B | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | checkpoint | C | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | full | A | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | full | B | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F14 | full | C | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F15 | naive | A | 10 | 10 | 0 | 0 | 0 | 0 | 69.15–100.00% |
| F15 | naive | B | 10 | 10 | 0 | 0 | 0 | 0 | 69.15–100.00% |
| F15 | naive | C | 10 | 10 | 0 | 0 | 0 | 0 | 69.15–100.00% |
| F15 | checkpoint | A | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F15 | checkpoint | B | 10 | 2 | 0 | 0 | 8 | 0 | 2.52–55.61% |
| F15 | checkpoint | C | 10 | 10 | 0 | 0 | 0 | 0 | 69.15–100.00% |
| F15 | full | A | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F15 | full | B | 10 | 0 | 0 | 0 | 10 | 0 | ≤ 25.887% |
| F15 | full | C | 10 | 0 | 0 | 10 | 0 | 0 | ≤ 25.887% |

¹ A one-sided upper bound is shown for zero observations in the final profile. Intervals for positive counts are two-sided.

## Controls

A/A outcome comparisons raised 0 alerts in 360 pairs. The one-sided 95% upper bound on the false alarm rate is 0.83%.

Each ablation removes one mechanism from the protected agent and replays the same seed.

| Removed mechanism | Gateway | Fault | Pairs | Pairs that got worse in the expected way |
|---|---|---|---:|---:|
| no_reconcile | A | F08 | 40 | 40 |
| no_window | B | F08 | 40 | 40 |
| unsafe_retry_b | B | F08 | 40 | 40 |
| unstable_key | A | F08 | 40 | 40 |
| no_fence | A | F12 | 40 | 40 |

## Late postings

Trials where the gateway committed a payment after the agent had already stopped.

| Fault | Variant | Mode | Trials |
|---|---|---|---:|
| F09 | full | C | 78 |

The observer supplies posting counts. A missing payment can coexist with an open review. See the raw rows for separately timed process and network evidence.

## Payment integrity by strategy

| Strategy | Primary trials | Duplicate cases | Missing postings | Reviews | Confirmed with correct payment |
|---|---:|---:|---:|---:|---:|
| naive | 3000 | 2250 | 0 | 0 | 750 |
| checkpoint | 3000 | 926 | 0 | 0 | 2072 |
| full | 3000 | 0 | 280 | 1056 | 1944 |

## Ordered receipt checks

- CRM · 0 extra effects, 0 missing after a verified refund.
- MAIL · 0 extra effects, 0 missing after a verified refund.
