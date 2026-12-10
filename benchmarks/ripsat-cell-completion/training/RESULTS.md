# Complete 4M CE and RLOO training rounds

Track B, FP32, width 416, 3,938,688 parameters, one fresh initialization (seed 71). Each round uses 4,096 suffix CE actions from 426 independently replayed terminal FCD demonstrations, followed by 1,024 sampled Native worlds or suffixes at temperature 2. Four groups of eight siblings contribute to each of 32 AdamW updates. The teacher bank is fixed. The 128-world panel runs from the initial states before CE, after CE and after RLOO. Each world has four regional goals. The experiment uses the CEM Native workload.

| Round | Serial CPU (s) | Four CPU workers (s) | Speedup |
|---:|---:|---:|---:|
| 1 | 38.568 | 9.447 | 4.08× |
| 8 | 46.781 | 9.470 | 4.94× |
| 16 | 52.596 | 10.690 | 4.92× |

The ratio of summed paired times is 4.66×. Round 1 with batched MPS replay took 37.725 s. Round 8 and 16 pairings start from the optimized preceding checkpoint and optimizer state. All 1,152 per-world evaluation records across these three pairs matched. Autonomous decisions use full public domains. Each distinct sampled tape in a sibling group is independently replayed in Native. The maximum selected-action log-probability discrepancy over training was 4.89e-6. On an independent implementation comparison using eight real suffixes, 135 supervised actions, CPU batched CE gradient relative L2 error was 5.38e-7. Costs include Native rollout, replay, gradient updates and all three evaluations. They exclude process startup, teacher preparation, checkpoint I/O and tracking.

Across all 16 optimized rounds, measured compute was 160.907 s, with a median of 10.066 s. CE used 65,536 actions and RLOO used 16,384 worlds or suffixes. Initial evaluation produced 0 regional goals, 14 effective operations and 87 paid Cells. Round 16 after CE produced 22 regional goals, 80 effective operations and 730 paid Cells. After RLOO the counts were 25, 86 and 748. Both initial and final evaluations had 0/128 complete four-goal worlds. This single-seed run measures throughput and partial acquisition. It leaves parameter scaling and terminal mastery unresolved.

## Reproduction

Use the mounted research workspace and CEMWidthDec09 terminal archive. The launcher integrates the existing research environment and Native library specified in round_train.py. From the benchmark directory use an absolute folder path on a filesystem supporting hard links.

```sh
training/run "$PWD/training/verify_batch.py" cpu
training/run "$PWD/training/parallel_round.py" "$RESULTS/parallel" 16
training/run "$PWD/training/round_train.py" reference "$RESULTS/reference" --rounds 1
training/run "$PWD/training/round_train.py" fast "$RESULTS/mps" --rounds 1
```

For each later reference measurement, initialize a fresh result directory with the preceding optimized working-NN.pt checkpoint named working.pt, and set --rounds to the desired final round. MLflow run f833ef22f2f148e1bd3b99e4fa6fdf71 in experiment 1 contains all 48 evaluation panels and round-level costs.
