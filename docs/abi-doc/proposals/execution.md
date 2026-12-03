# Shared execution boundary · draft

| Boundary | Shared meaning | Adapter behavior |
|---|---|---|
| Program and start | Resolve exact program/schedule and initial state or native replayable prefix | Whole-schedule runner initializes a graph. Named workers can restore a prefix by replay |
| Selection | Declare the actor that selected each computation | Scheduled execution may find matches. Autonomous execution takes exactly the references proposed by the policy |
| Request | Preserve the program-scoped Recipe, ordered operands, signed owner, operation and version | Map stable Recipe identities to the compiled rule or layout in scope. Preserve actual receiver admission and errors |
| Publication | Identify the committed source Run and public state at a boundary | Each adapter declares its feedback granularity. A policy Page submission and a completed native Run may differ |
| Outcome | Return native status and a canonical state or comparison contract; distinguish schedule closure, budget and verified fixed point | Attach a receipt and effective work where supported. A data task interprets that feedback as reward |

First acceptance case: capture one supported program, replay the captured requests from the same start, compare reference and named state at each publication under the declared canonicalization. Add an invalid binding on an independent fork and verify the receiver rejects it without discovering a replacement. Check the window adapter separately on a program supported by both paths. A GPU compiled environment needs its own native parity evidence for each supported scope.

The data proposal owns logical `reset` / `step` and task reward. Calls to the same Rust type across revisions do not establish binary compatibility or execution parity. [RL playground draft 0.2](https://github.com/MilkBlock/eggfuse_data/blob/codex/training-data-abi/docs/abi-doc/proposals/playground.md)
