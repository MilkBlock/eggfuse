# First 500K checkpoint

One 64-wide, two-layer model (seed 71) reached 500,000 complete target exposures in 2,085 AdamW updates. All 200,001 registered parameters were connected to backward. The run sampled 8,988 distinct states and 251,983 distinct state–named-target pairs. Training including periodic validation took 2,151.4 seconds, or 232.4 targets/s. The 26,310 Higher exposures drew from only 143 distinct state–Higher targets in the available corpus. Scaling this exposure count did not increase the distinct Higher supervision.

Under the fixed generation schedule and paid ceiling 256, both the Transformer and factorized random spent all 256 requests in both seeds. The entries below show the two generation seeds 193 / 307. Wall-clock rates include concurrent CPU activity. See native-first-cohort.csv for both baselines, actual paid counts, graph digests and every smaller cap and full schedule. The separate historical Stream uses host scheduling and watermark anchors and often finishes below the paid ceiling.

| Workload | Model Coverage % | Random Coverage % | Model EPT | Random EPT | Model EPS | Random EPS |
|---|---:|---:|---:|---:|---:|---:|
| fact | 5.80 / 4.73 | 5.09 / 5.00 | .441 / .391 | .441 / .402 | 84.9 / 45.9 | 255.8 / 248.1 |
| loopfact | 5.13 / 5.58 | 5.94 / 6.03 | .297 / .316 | .324 / .332 | 66.8 / 66.7 | 197.6 / 176.4 |
| sum-divisors | 1.47 / 1.50 | 1.76 / 1.77 | .875 / .879 | .949 / .957 | 145.5 / 121.8 | 474.5 / 468.2 |
| shared-polynomial | 5.67 / 6.93 | 6.46 / 7.87 | .176 / .203 | .191 / .223 | 28.8 / 39.7 | 112.7 / 140.6 |
| crossed-difference | 11.50 / 13.64 | 12.30 / 14.97 | .176 / .203 | .191 / .223 | 33.1 / 39.8 | 113.9 / 135.5 |

No Higher was selected in these ten 256-paid trials. A conditional completion rate given selection therefore has a zero denominator. On 114 held-out variable-binding states, sampled known-name recall at budget 32 was 81.2%, compared with an exact expectation of 33.6% for independent typed random. Known-target probability mass was 16.8% versus 2.26%. That benchmark supplies a single Recipe domain. Its result demonstrates transfer of conditional binding on these tasks. Open multi-rule discovery remains unresolved.

## Is the batch too small?

At 393,203 exposures, the last 100 sampled training points each used 16 independent states. Each contained 118–352 complete targets, with a median of 251. Training CE and batch target entropy had a Pearson correlation of 0.889. Each journal point samples one batch approximately every 1,000 exposures. It is not a windowed mean.

A separate frozen-weight test at 300,064 exposures used 40 blocks of 64 distinct states. Each block preserved the training strata and was divided into four groups of 16. Merging adjacent groups allowed comparisons on exactly the same states and target draws. All groups had grand mean CE 3.378. CE standard deviations at 16, 32 and 64 states were 0.434, 0.284 and 0.213. Even after subtracting the entropy of each batch, the standard deviations were 0.265, 0.194 and 0.138. Aggregating more states reduces sampling noise at fixed weights. It does not determine the best batch for training.

Validation CE on the same 308 states was 9.734, 12.152, 9.996, 11.211 and 13.769 across the five 100K boundaries. These changes require changes in the weights or their predictions. 1,513 of 2,085 optimizer updates exceeded the preclip norm threshold of 1. This frequency alone cannot identify a bad learning rate. A separate 500K run with 64 actual states per update uses the same initial weights and learning rate. At equal exposures its number of parameter updates is smaller. No winner is selected from this one seed.
