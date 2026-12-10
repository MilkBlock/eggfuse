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

## Eight workers with the reference gradient order

The current default uses eight resident CPU workers. Each pair samples and independently verifies four siblings per worker. Before a backward pass, the pair reunites its eight siblings in seed order. Identical action sequences share the differentiable replay after witness agreement checks. The update uses the original eight-sibling reward mean, the original four CE partitions and the same ordered sum of four gradients. Workers share immutable parameters during each update. Four designated workers own the gradient buffers. The three full Native evaluation panels are partitioned by program and initial seed. The controller verifies the terminal teacher bank once during preparation and distributes its weight-independent records.

| Continuous configuration (seed 71) | Sum of 16 training and evaluation rounds | Median round | Full process wall |
|---|---:|---:|---:|
| Previous four workers, serial panels | 160.91 s | 10.07 s | Unmeasured |
| Four workers, distributed panels | 138.79 s | 8.64 s | 148.98 s |
| Eight workers, independent gradient shards (diagnostic) | 113.97 s | 7.12 s | 122.59 s |
| Eight workers, reference gradient order | 119.51 s | 7.51 s | 129.81 s |

The two runs using distributed panels and the reference reduction reproduced the original sequence of sixteen serialized model and AdamW checkpoints. The instrumented four- and eight-worker runs also matched all sixteen per-round digests of sampled actions (16,384 native training trajectories or suffixes), the training reward and the 6,144 evaluation records. Final panel totals remain 25 regional goals, 0 complete worlds, 86 effective operations and 748 paid Cells.

Independent gradient shards passed the round-16 restart probe but changed the order of floating-point reductions. During continuous training their first different sampled-action digest appeared in round 9, the first different evaluation records in round 12. Across the panel there were 37 different per-world records. This implementation remains in the diagnostic archive.

On the same three rounds used for the original serial comparison (1, 8 and 16), the reference-order eight-worker implementation took 7.02, 7.25 and 8.00 s respectively. The ratio of summed historical serial times to summed new times is 6.19×. These are single-machine measurements. Eight workers consumed more CPU time than four: 617.27 vs 467.78 user CPU seconds over the continuous runs. Process wall includes startup, checkpoint writes and shutdown, and excludes external MLflow ingestion.

```sh
training/run "$PWD/training/parallel_round.py" "$RESULTS/four" 16 4
training/run "$PWD/training/parallel_round.py" "$RESULTS/eight" 16 8
python3 training/check_rounds.py "$RESULTS/four" "$RESULTS/eight"
```

The MLflow run IDs in experiment 1 are 1ae878a008bf45e0919451863e47d886 (four workers), 94ffe0ed06eb4028adffc362c381fc29 (independent gradients) and 351226fe483e4d2682b23910646c4b2e (reference-order gradients).

Additional restarts from the same round-15 working checkpoint took 8.73 and 8.81 s for eight workers, 9.09 s for twelve and 9.04 s for sixteen. All four produced the archived round-16 checkpoint byte for byte. Process startup is outside these individual round times.
