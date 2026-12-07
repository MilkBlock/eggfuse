# Structured Latent Learning and Graph Coverage

All learning runs are isolated CPU research runs. Outputs, checkpoints, Native receipts, exported figures and the experiment manifest live on the mounted external training volume. The live dashboard is MLflow experiment 16. The default E policy still has its original primitive action domain. This study does not add an autonomous BAKE action.

## Foundation contrasts

The Hash128 arm resumes the historical 32,777-Cell checkpoint, including Adam moments, RNG state, shuffled data cursor and loss ledger. The original checkpoint remains available. Other arms use the same Foundation random initialization protocol, WF Adam, supervised actions, fixed 16-example batch, data order and continuous evaluation protocol. Development and sealed final panels use the existing evaluator. Seed 113 initializes weights, and 718209 sets data order. Wider models cannot have the same initial matrices as the 128-dimensional models.

The ordered input is a specific parameter-matched implementation. It tokenizes the entire canonical public JSON record, including ordered Recipe instructions, variable operands, object address, observed fields and version. Each chunk encodes 16 bytes in 16 disjoint coordinates, with zero padding reserved. Another 112 coordinates encode its position. It uses the existing shared trainable encoder across the chunk sequence and masked mean pooling to produce one candidate row. Instruction and field delimiters are in the sequence; chunks can span an instruction boundary. This candidate tests a structured serialization with learned order-sensitive aggregation, and does not test every possible IR encoder. Compute per row increases. Native identities use the original exact record and version. Only weight-independent chunk features persist through an update. The incremental store, joint Event, full-domain decoder and score path are reused.

The 256-dimensional branches keep the 128 input features unchanged and zero-extend to 256 before the wider network. Numeric hash buckets, public resource and Event tag semantics stay fixed. Independent width and representation effects are estimated within each corresponding pair. The corpus fingerprint and native traces are common. Data diversity does not increase merely by continuing training to 500K. Cell counts are supervised paid Cell exposures in the existing Foundation counter.

## Graph experiments

- `expansion.py` explores unassisted initial states. It forks after the publication of a Native-credited request, restores the initial graph and replays the complete causal prefix, then samples an independent suffix. In the fusion extension it combines disjoint training backgrounds from the exact same program. Prefix replay costs count toward search. Each productive retained path is independently executed as an ordinary full discrete action sequence. Receipts and full signed tapes remain outside Git. This is replay-based restoration and incurs prefix cost.
- `experience_value.py` compares retained paths to their actual unassisted parent on the same graph. An independent Native closure supplies the denominator. Terminal signatures and next-action identities permit compact deduplication. Report coverage of distinguishable anchored terms separately. More signed paths or different e-class names do not establish more knowledge.
- `reference_graph.py` evaluates typed ground constructor terms from the reference terminal graph, excluding those already supported initially. A term can match via any e-class in the evaluated graph, independently of its local numeric name. Open terms, unanchored cycles and arbitrary equality relations are outside that particular denominator. Exact terminal graph, return, consuming new products and correct END have separate measures. Reference knowledge is used only in offline labels, held-out evaluation and the explicitly registered exploration-reward arm.
- `reward_study.py` compares ordinary net ticks and distinct acquired reference terms under the same maximum 16 paid requests and four requests/page. Each arm starts at the identical Hash E donor with its Adam and RNG, with 32 updates, 32 trajectories/update, eight siblings, LR 3e-6, full-domain current-policy replay and clip 1. A separate observed-operation control fingerprints the difference between a credited operation and a unique reference goal. The zero-penalty coverage arm still records real paid/symbol cost and net ticks. Evaluation uses a common 64-rollout background panel without branching.
- `multi_data.py` groups actual verified complete trajectories only when program, initial state, action prefix, publicly observed history, versioned context and legal domain agree. Teacher examples use the first decision of productive traces. Search examples use individual signed, credited requests in verified suffix traces. Results include the origin. `multi_train.py` uses the same underlying complete trace losses in all arms and replaces the loss at just one decision. All candidate alternatives remain in the Softmax denominator. The single arm uses the original action. Set CE uses minus log total target mass. The weighted objective uses minus log of the mass after multiplying each verified target probability by exp((return - best return)/1000). Equal returns recover set CE. Original successful-path returns and fresh conditional expected returns are separate sources. `target_values.py` fixes only the target being valued, samples eight independent continuations per target using matched random streams across actions and includes all failures. Conditioned rollouts do not count toward unassisted success.

## Reproduction

Use the mounted research volumes and the exact historical Foundation and massive-RLOO checkouts referenced by the two launchers. Each new experiment directory should be unused. Archives share their read-only training shards through the manifest. The tracking server must serve MLflow on localhost port 6100. Example commands from this directory follow.

```sh
study=/Volumes/EggFuseWorkspace/structured-latent-learning-replica
mkdir -p "$study/fused"
./run-foundation "$PWD/resume_hash.py" "$study"
./run-foundation "$PWD/foundation.py" "$study/ordered" train 500000 --representation ordered
./run-foundation "$PWD/foundation.py" "$study/hash256" train 500000 --width 256 --representation hash
./run-foundation "$PWD/foundation.py" "$study/ordered256" train 500000 --width 256 --representation ordered
```

Start `monitor.py ROOT ABSOLUTE_RUN_FOUNDATION` independently for each root to consume actual post-update checkpoint crossings. `graph_monitor.py STUDY ABSOLUTE_RUN_FOUNDATION` measures graph coverage. The resumed Hash128 donor checkpoint at 32,777 Cells is in the historical Foundation E directory. The 10K live metrics use the locked seeds 193 and 307 and a 256-paid budget.

```sh
./run-graph "$PWD/expansion.py" "$study"
./run-graph "$PWD/expansion.py" "$study/fused" --fused
./run-graph "$PWD/experience_value.py" "$study"
./run-foundation "$PWD/multi_data.py" "$study"
./run-graph "$PWD/target_values.py" "$study"
for mode in single set weighted conditional; do ./run-graph "$PWD/multi_train.py" "$study" "$mode"; done
for mode in net coverage graph-net graph-coverage; do ./run-graph "$PWD/reward_study.py" "$study" "$mode"; done
```

`figures.py STUDY` (matplotlib) and `results.py STUDY` regenerate figures, the run index and measured aggregate tables. `finalize.py` refreshes them and executes matched inference wall budgets only after all four final panels have completed. GFLOPs are calibrated from four measured training batches using `foundation.py ROOT cost 0`. Reported supervised CE, estimated neural compute, optimizer steps and actual measured wall time are separate axes. The shared physical CPU is not reserved exclusively for these experiments.

## Long reward comparison

After completing Hash128 at 500,002 actual Cells, both primary reward arms also start from this same newer checkpoint, optimizer and RNG. Each gets a prespecified 1,024 updates and 32,768 autonomous training trajectories. Run the following separately from the 32-update donor study.

```sh
for mode in graph-net graph-coverage; do
    ./run-graph "$PWD/reward_study.py" "$study/post-foundation" "$mode" --updates 1024 --checkpoint "$study/E/mark-500002.pt"
done
```

Run `rl_monitor.py "$study/post-foundation" "$PWD/run-foundation"` concurrently to evaluate actual 10K paid crossings. The 64 rollout RL panel is held out from the RL sampler; `data_scope.py` checks overlap with the prior CE sources. `heldout.py` separately evaluates sealed program families. Return, known-goal coverage, other credited operations and cost-only variation have separate ledger columns. A second graph-search run with `--checkpoint "$study/E/mark-500002.pt"` measures how Foundation learning changes the productivity of the same prefix search.
