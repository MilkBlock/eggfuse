//! In-process interface to the named-request capture and replay worker.
#[path = "../../eggfuse/ripsat/assets/corpus_worker.rs"]
mod worker;

use eggfuse_cell_runtime::executor::Executor;
use pyo3::exceptions::{PyOSError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use std::path::Path;
use std::sync::mpsc::{self, Sender, SyncSender};

fn public_frames(executor: &mut Executor, path: &Path) -> worker::Result<()> {
    Ok(executor.export_token_memory_with_fields(path, true)?)
}

fn exception(error: Box<dyn std::error::Error>) -> PyErr {
    if let Some(io) = error.downcast_ref::<std::io::Error>() {
        PyOSError::new_err(io.to_string())
    } else {
        PyValueError::new_err(error.to_string())
    }
}

fn disconnected(_: impl std::fmt::Display) -> PyErr {
    PyRuntimeError::new_err("native executor stopped before returning its result")
}

enum Operation {
    Capture,
    Propose,
}

struct Call {
    operation: Operation,
    input: String,
    frames: String,
    reply: SyncSender<PyResult<String>>,
}

/// Parsed EggFuse Cell program. Each call executes on a fresh native graph.
#[pyclass(frozen, module = "eggfuse._native")]
struct NativeProgram {
    owner_pid: u32,
    calls: Sender<Call>,
}

impl NativeProgram {
    fn invoke(
        &self,
        py: Python<'_>,
        operation: Operation,
        input: String,
        frames: String,
    ) -> PyResult<String> {
        if self.owner_pid != std::process::id() {
            return Err(PyRuntimeError::new_err(
                "create a new NativeProgram in the forked process",
            ));
        }
        py.detach(|| {
            let (reply, result) = mpsc::sync_channel(1);
            self.calls
                .send(Call {
                    operation,
                    input,
                    frames,
                    reply,
                })
                .map_err(disconnected)?;
            result.recv().map_err(disconnected)?
        })
    }
}

#[pymethods]
impl NativeProgram {
    #[new]
    fn new(py: Python<'_>, program_json: String) -> PyResult<Self> {
        py.detach(|| {
            let (calls, requests) = mpsc::channel::<Call>();
            let (started, ready) = mpsc::sync_channel(1);
            // The native Program shares immutable plans using Rc. Keep those plans
            // on their owning thread, including when Python callers change threads.
            std::thread::Builder::new()
                .name("eggfuse-ripsat".into())
                .spawn(move || {
                    let program = match worker::read_program(&program_json) {
                        Ok(program) => program,
                        Err(error) => {
                            let _ = started.send(Err(exception(error)));
                            return;
                        }
                    };
                    if started.send(Ok(())).is_err() {
                        return;
                    }
                    for call in requests {
                        let frames = Path::new(&call.frames);
                        let record = match call.operation {
                            Operation::Capture => serde_json::from_str(&call.input)
                                .map_err(Into::into)
                                .and_then(|initial| {
                                    worker::complete(&program, initial, frames, public_frames)
                                }),
                            Operation::Propose => {
                                worker::propose(&program, &call.input, frames, public_frames)
                            }
                        };
                        let _ = call
                            .reply
                            .send(record.map(|value| value.to_string()).map_err(exception));
                    }
                })
                .map_err(|error| PyOSError::new_err(error.to_string()))?;
            ready.recv().map_err(disconnected)??;
            Ok(Self {
                owner_pid: std::process::id(),
                calls,
            })
        })
    }

    /// Saturate the entry, verify its named replay, and return the native JSON record.
    fn capture(
        &self,
        py: Python<'_>,
        initial_json: String,
        frames_path: String,
    ) -> PyResult<String> {
        self.invoke(py, Operation::Capture, initial_json, frames_path)
    }

    /// Replay a full packet against a fresh native receiver and return its JSON receipt.
    fn propose(
        &self,
        py: Python<'_>,
        packet_json: String,
        frames_path: String,
    ) -> PyResult<String> {
        self.invoke(py, Operation::Propose, packet_json, frames_path)
    }
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<NativeProgram>()
}
