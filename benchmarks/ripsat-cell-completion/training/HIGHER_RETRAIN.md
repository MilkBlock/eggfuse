# Retraining after contextual Higher registration repair

This is a single-seed CEM Native experiment on the four-region playground. Seed 71, width 416, 3,938,688 parameters, 16 continuous CPU rounds, 65,536 terminal FCD CE actions and 16,384 eight-sibling RLOO worlds or suffixes. The starting initialization, teacher bank, optimizer, rollout temperature (2), and budgets match the reference-order eight-worker baseline. Native certification uses research runtime commit f8d2c81. Recovering an archived demonstration with the corrected verifier changed historical registration events. The reproduction launcher therefore uses the historical certifier only during archived prefix actions and checks the original events, tape, registry and domain before proceeding. New CE suffixes, autonomous actions and independent evidence replays use the corrected verifier.

| Training observations | Prior verifier | Corrected verifier |
|---|---:|---:|
| BAKE selections | 3,392 | 3,445 |
| Registrations | 0 | 3,193 |
| Higher calls in sampled suffixes | 0 | 1,581 |
| Higher calls with positive Native origin credit | 0 | 117 |

112 trajectories or suffixes contained the 117 productive calls. In 108 of these, the trajectory reward exceeded the eight-sibling group mean, and four fell below it. RLOO weights the suffix actions by the trajectory advantage. The origin counts measure actual productive Higher calls, while the advantage measures the relative return of the complete sampled suffix. Registrations consisted of 3,192 two-step layouts and one three-step layout, counting instances of registration across worlds. In the latter the first result feeds two consumers and the second consumer also reads an external argument.

Both columns below use the corrected verifier on the same 128 initial worlds. The first row sums repeated evaluations after each of 16 rounds. The panel never supplied training actions.

| Frozen inference panel | Prior training | Retrained |
|---|---:|---:|
| Productive Higher calls across 16 post-RL panels | 7 | 7 |
| Region completions across 16 post-RL panels | 293 | 315 |
| Final-round Higher calls / productive calls | 13 / 0 | 3 / 0 |
| Final-round effective operations / paid Cells | 88 / 759 | 84 / 728 |
| Final-round region completions / fully solved worlds | 26 / 0 | 21 / 0 |

All three evaluation stages were recorded every round. Independent instrumentation reproduced the 2,048 post-RL per-world results. Maximum rollout/replay log-probability difference was 4.77e-6. Measured time summed over the 16 round interiors was 117.64 s including training and the three evaluation panels. Startup, output, tracking and the separate audit are excluded.

MLflow experiment 1, run be37ca526a8345079d5d355678d51c5e. The sibling seeds, returns, registrations, Native credit by root, round costs, scripts and checkpoint hashes are archived in the cem4m-dec11 directory on Extreme SSD as fixed-higher-training.tar.gz. Extract it into a fresh directory on a filesystem supporting hard links. With the same development checkout, research runtime and fixture volumes mounted, run the bundled launcher with absolute paths, for example:

```sh
./run "$PWD/parallel_round.py" "$PWD/retraining" 16 8
```
