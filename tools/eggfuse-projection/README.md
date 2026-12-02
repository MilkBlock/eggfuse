# EggFuse Projection

This frozen two-Run experiment compiles a scheduled `.egg` program into a projection plan and verifies predicted `make` and `finish` outputs, including their selected parent slots.

| Distribution | Import | Entry point |
|---|---|---|
| `eggfuse-projection` (this directory) | `eggfuse_projection` | `python -m eggfuse_projection` |
| `eggfuse` (RipSat) | `eggfuse.ripsat` | `ripsat` |

From the repository root in an activated virtual environment:

```sh
python -m pip install ./tools/eggfuse-projection
python -m eggfuse_projection --help
python -m eggfuse_projection compile scheduled.egg --compiler-binary "$COMPILER" --output plan.json
python -m eggfuse_projection verify --plan plan.json --input graph.json --predictions predictions.json
```

The compiler binary is the historical Rust example `real_completion_dataset`. Build it in the research checkout with `cargo build --release --locked -p eggfuse-cell-compiler --example real_completion_dataset`, then set `COMPILER` to its absolute path. Verification of an existing plan uses NumPy. The plan schema remains `eggfuse.crossrun.direct-input-projection/v1`.

### Migrate an existing experiment

In scripts using `compile_projection`, `projection_recipe`, or `verify_crossrun`, change `import eggfuse` to `import eggfuse_projection as eggfuse`. Change CLI invocations from `python -m eggfuse` to `python -m eggfuse_projection`. Both new distributions can be installed in a single clean environment. A clean environment also avoids leaving files from the old distribution under the shared name.

The compiler, lowering and verifier come from `python/src/eggfuse` at EggFuse research revision `069417fbf0a6f0b5ef514671362f9d66b446111c`. For exact reproduction with the original imports, install that revision's `./python` in a separate environment. The earlier MLX experiments using `eggfuse.load_model` require their own 0.1 snapshot (`9320cce7`).

With the renamed wheel installed, check the historical compiler output byte for byte, then exercise both the correct-parent and wrong-parent cases:

```sh
t=tools/eggfuse-projection/tests
python "$t/check_offline.py" --binary "$COMPILER" --rules "$t/fixtures/rules.egg" --plan "$t/fixtures/plan.json"
```
