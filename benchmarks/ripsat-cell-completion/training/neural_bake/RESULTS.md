# Neural BAKE on the four-region CEM Native playground

The three policies use the same randomly initialized 3,938,688-parameter CEM, seed 71, eight CPU workers, 16 rounds of 4,096 terminal FCD suffix CE actions followed by 1,024 sampled worlds or suffixes in eight-sibling RLOO groups. Each round has 32 RL update opportunities and three complete 128-world evaluation panels. All 16 A action digests and post-RL panels reproduced the previous repaired LiveBake run. Each post-RL checkpoint was independently evaluated again with trajectory instrumentation. The largest replay log-prob error across the three arms was below 0.000005. These results concern the CEM Native playground.

A selects an enumerated scope. B selects arity two or three, picks published owners and chooses commit or cancel. C opens an abstraction, picks public owners, and can cancel or commit after two, with a cap of eight picks and the available history size. Duplicate picks are visible and subsequently rejected. All three use the existing once-per-publication abstraction opportunity. B and C expose it whenever two accepted instances are available, including disconnected histories. Skipping takes the ordinary compute path. This tests member selection under a publication gate. An always-available BAKE action interleaved with arbitrary within-page calls remains open. B's explicit cancel provides competition at the final APPLY decision. Fixed arity and cancellation distinguish B from an exact replica of the historical v4 sampler.

The model uses the same causal decoder for every decision. A member key combines its producing Recipe vector with the existing public feature encoding of the signed request, versioned inputs, owned children and current public outputs. The public descriptor is compressed into the existing feature channels. It does not encode future success. Recipe parameters and optimizer boundaries are shared. The archive restores old BAKE semantics solely for historical prefix decisions, then verifies original events, domain, registry and signed tape. Each of 426 demonstrations is replayed under the new grammar with identical fact graph, signed requests and origin credit. The new grammar changes suffix lengths and skip labels, so individual sampled action positions need not coincide at equal CE exposure.

| Training, trajectories and suffixes | A scope | B fixed members | C dynamic members |
|---|---:|---:|---:|
| Entered BAKE | 3445 | 919 | 1119 |
| Cancelled | 0 | 463 | 582 |
| Registered | 3193 | 24 | 16 |
| Registered / committed | 92.7% | 5.3% | 3.0% |
| Distinct templates by constituent rule text, run offsets and wiring | 22 | 12 | 6 |
| Registrations called at least once | 1209 | 10 | 5 |
| Higher calls / different binding / productive on different binding | 1581 / 1453 / 117 | 11 / 11 / 0 | 6 / 5 / 3 |
| Nested registrations / productive nested calls | 1 / 0 | 0 / 0 | 0 / 0 |
| Native accepted primitive instances including restored prefix | 62273 | 60838 | 61106 |
| Charged suffix selection decisions, all kinds | 220331 | 224374 | 225410 |
| BAKE entry, member, commit and cancel decisions | 3445 | 4014 | 6054 |
| BAKE decisions per registration with productive use | 30.8 | undefined | 2018 |
| Native completed Higher internal continuation steps | 117 | 0 | 3 |
| Training + three evaluations, median seconds per round | 7.76 | 7.01 | 7.11 |

Under the current Native budget a BAKE decision costs one symbol and signing a request costs five ticks plus its neural symbols. Registration itself adds no paid Cell. Expanding completed layouts at declared arity gives 117, 0 and 3 extra primitive requests. Charging all observed BAKE decisions against those potential saved requests gives (5 × extra requests − BAKE decisions) / 5 = −572, −802.8 and −1207.8 paid-Cell equivalents. This accounting excludes the primitive selection symbols that expansion would require, failed calls, compiler wall time and changes in later decisions. It does not establish realized same-terminal savings. Natural termination varies across arms.

| Autonomous initial-state evaluation | A | B | C |
|---|---:|---:|---:|
| Attempts / registrations across 16 post-RL panels | 204 / 153 | 25 / 1 | 18 / 0 |
| Higher calls / productive across those panels | 95 / 7 | 0 / 0 | 0 / 0 |
| Cross-region calls / productive | 36 / 7 | 0 / 0 | 0 / 0 |
| Round 16 regions / effective operations / paid Cells | 21 / 84 / 728 | 25 / 87 / 794 | 27 / 90 / 778 |
| Round 16 four-goal worlds | 0/128 | 0/128 | 0/128 |
| Time for 16 post-RL 128-world evaluation panels, seconds | 3.59 | 3.33 | 3.47 |

Regions here refer to the four disjoint initial input groups of the evaluation fixture. The readout resolves donor and call ports through their public fields to the fixture's tagged roots. The heterogeneous training programs have no common four-region coordinate system. The panel uses the same 128 initial worlds at 16 checkpoints. C's final region count cannot be attributed to executing newly created Higher recipes on the panel.

All three arms saw zero positive BAKE labels in CE. Skip labels in the 65,536 sampled CE actions were 6,521, 6,801 and 6,801 respectively. B committed 456 selections, including 214 that failed the single-sink producer-slice check, 209 repeated-owner selections, seven incompatible Run sequences and two incomplete native witnesses. C committed 537, including 391 repeated selections, 129 failed producer slices and one incompatible Run sequence. A had 187 incomplete Higher witnesses, 45 incomplete native consumptions and 20 dynamic-catalogue chronology rejections. The machine-readable metrics include cancelled lengths and held-out reasons. These data conflate the cost of choosing multiple operands, the larger set of decision opportunities, exposure to invalid sets and a teacher that always skips. They do not isolate a single cause of the performance gap.

### Witnesses

In training world 7111184 C selected owner 7, owner 1 and commit. Rule 1 consumed Const(i) and published Sin(a). Rule 0 consumed Sin(a) and published Ln(b). Native ordered these as [1,7], lifted (-5,0,v0) to the external interface, and registered the template at Run 3. The model selected the new Recipe with (-3,0,v0), signed request 10 and earned one effective operation. All three productive C samples were fresh trajectories from distinct training programs, independently replayed with matching signed tape and origin credit. The external archive contains their full public inputs, decisions, registrations and Native results.

A native fixture separately certifies [7,12] and [12,7,2] with different boundaries, rejects repeats and conflicting outside consumers, rejects an explicitly stale Higher boundary, and accepts an otherwise legal late named Apply under current_snapshot. It also composes a previously certified and completed two-step Higher with its producer and executes the resulting three-step layout. This last fixture starts with a supplied Higher catalogue. No autonomous B/C rollout demonstrated productive nested reuse. The present extractor requires selected members to form a connected producer slice reaching one selected sink, with representable Native publication groups.

We replayed old v4 graph 15, generation seed 322, for both frozen checkpoints. Both chose (-17,0,v0) for the first and second operands of the same registered layout, whose first and second boundary table types differ. The v4 pointer admitted all valid Ports under the same Port category. Native rejected the complete request on type in each case. The replay file records the exact boundary types and public rows; Recipe table indices and Native table indices use different conventions.

### Reproduction

With the research runtime at 3c80848, from the training directory in the experiment checkout, run each arm in a separate empty result directory on a filesystem supporting hard links.

```sh
for arm in scope fixed dynamic; do
  ./run "$PWD/neural_bake/train.py" "$arm" "$RESULTS/$arm" 16
  ./run "$PWD/neural_bake/train.py" "$arm" "$RESULTS/$arm" eval
done
python3 neural_bake/measure.py "$RESULTS"
./run member_bake_checks.py
```

MLflow experiment 1 contains A (614fc85f4af9420db42ed04e12c1f64c), B (7586496fd507495389f8fe1abec053f5) and C (1a15f2ab69dd40a9aa3592ffd5264608). Timing is CPU wall time inside each round including the three evaluations, excluding startup, file writes and independent audits. It is a single-seed comparison.

### Same-terminal expansion and the reward ledger

We independently replayed all three productive dynamic-member cases. Replacing the productive Higher by the actual accepted Primitive steps in worlds 7115697 and 7114871 gave the same final facts and the same Native mutation ledger digest. The expanded tapes required 13 instead of 12 and 11 instead of 10 paid Cells respectively. In each case the four accepted native contributions split into three external and one internal origin in the Higher tape. In the expanded tape all four were external. The unchanged reward function iterates the external signed tape and sums credit at its signed tokens with parents. It consequently credited only three effective operations to the compressed tape and four to the expanded tape. The difference is worth 1,000 ticks before subtracting request and symbol costs. In world 7111184 direct expansion would require 17 paid Cells and five requests on one page, exceeding both limits; that expansion was not executed. These are concrete same-terminal comparisons on two trajectories. The reward was held fixed throughout all training.
