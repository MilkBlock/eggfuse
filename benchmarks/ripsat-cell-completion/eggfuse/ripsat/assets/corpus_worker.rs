//! Offline only. Feed one entry's native initial rows per line. Fixed compiled recipe.
use eggfuse_cell_runtime::{executor::Executor, graph::Graph, program::Program, token_ept::Ledger};
use serde_json::{json, Value};
use std::{
    env, fs,
    io::{self, BufRead, Write},
    path::Path,
};

pub(crate) type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

fn export(engine: &Executor) -> Result<Value> {
    let mut bytes = Vec::new();
    engine.graph.write_export(&mut bytes)?;
    Ok(serde_json::from_slice(&bytes)?)
}

fn engine(program: &Program) -> Result<Executor> {
    let mut engine = Executor::new(Graph::new(program.clone())?, false);
    let mut ledger = Ledger::default();
    ledger.enable_origins();
    engine.graph.token_ept = Some(ledger);
    Ok(engine)
}

type FrameExport = fn(&mut Executor, &Path) -> Result<()>;

pub(crate) fn read_program(source: &str) -> Result<Program> {
    Ok(Program::parse(serde_json::from_str(source)?)?)
}

pub(crate) fn complete(
    base: &Program,
    initial: Vec<Value>,
    path: &Path,
    export_frames: FrameExport,
) -> Result<Value> {
    let mut program = base.clone();
    program.initial = initial;
    let mut teacher = engine(&program)?;
    teacher.start_tokens_with_initial_names(None, None)?;
    let before = export(&teacher)?;
    teacher.execute_until(None)?;
    let steps: Vec<_> = teacher.steps.iter().map(|s| s.changed).collect();
    if steps.last() != Some(&false) {
        return Err("no native fixed point".into());
    }
    let after = export(&teacher)?;
    let tape = &teacher.tokens().unwrap().tape;
    let credit = teacher.graph.token_ept.as_ref().unwrap().report();
    let mut replay = engine(&program)?;
    replay.start_tokens_with_initial_names(Some(tape.clone()), None)?;
    export_frames(&mut replay, path)?;
    replay.execute_until(None)?;
    let history = replay.tokens().unwrap();
    if history.unused() != 0
        || history.counts.accepted as usize != tape.len()
        || credit != replay.graph.token_ept.as_ref().unwrap().report()
        || steps != replay.steps.iter().map(|s| s.changed).collect::<Vec<_>>()
        || after != export(&replay)?
    {
        return Err("named replay differs from native teacher".into());
    }
    drop(replay);
    let frames = fs::read_to_string(path)?
        .lines()
        .map(serde_json::from_str)
        .collect::<serde_json::Result<Vec<Value>>>()?;
    Ok(
        json!({"initial": before["rows"], "final": after["rows"], "changed": steps,
              "requests": tape, "credit": credit, "frames": frames}),
    )
}

pub(crate) fn propose(
    base: &Program,
    input: &str,
    path: &Path,
    export_frames: FrameExport,
) -> Result<Value> {
    let mut proposal: Value = serde_json::from_str(input)?;
    let mut program = base.clone();
    program.initial = serde_json::from_value(proposal["initial"].take())?;
    let tape = serde_json::from_value(proposal["requests"].take())?;
    let mut receiver = engine(&program)?;
    receiver.start_tokens_with_initial_names(Some(tape), None)?;
    if proposal.get("audit_next").and_then(Value::as_bool) != Some(true) {
        export_frames(&mut receiver, path)?;
    }
    let through = proposal
        .get("through")
        .map(|n| {
            n.as_u64()
                .and_then(|v| usize::try_from(v).ok())
                .ok_or("invalid Run boundary")
        })
        .transpose()?;
    receiver.execute_until(through)?;
    if through.is_some_and(|n| receiver.steps.len() != n) {
        return Err("schedule closed before requested boundary".into());
    }
    let history = receiver.tokens().unwrap();
    let mut result = json!({"counts": history.counts, "unused": history.unused(),
        "final": export(&receiver)?["rows"], "credit":receiver.graph.token_ept.as_ref().unwrap().report()});
    if let Some(n) = through {
        if history.unused() != 0 {
            return Err("requests beyond boundary".into());
        }
        result["committed_runs"] = json!(n);
        result["last_run_changed"] = json!(receiver.steps.last().map(|step| step.changed));
        // Capture the next pre-request publication on this disposable replay fork.
        // Its empty Run has no influence on the already captured result.
        if proposal.get("audit_next").and_then(Value::as_bool) == Some(true) {
            result["offline_next"] = json!(receiver.audit_next_named_run()?);
            return Ok(result);
        }
        receiver.execute_until(Some(n.checked_add(1).ok_or("invalid Run boundary")?))?;
    }
    drop(receiver);
    Ok(result)
}

#[allow(dead_code)] // Also compiled as a module by the Python extension.
fn main() -> Result<()> {
    let args: Vec<_> = env::args().collect();
    let base = read_program(&fs::read_to_string(&args[1])?)?;
    let path = Path::new(&args[2]);
    let export_frames: FrameExport = |executor, dest| Ok(executor.export_token_memory(Some(dest))?);
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let input = line?;
        let result = if args.get(3).map(String::as_str) == Some("--propose") {
            propose(&base, &input, path, export_frames)?
        } else {
            complete(&base, serde_json::from_str(&input)?, path, export_frames)?
        };
        serde_json::to_writer(&mut out, &result)?;
        out.write_all(b"\n")?;
        out.flush()?;
    }
    Ok(())
}
