//! Explicit native or API-30 model inspection, vector fields and integration.
//! Both backends receive the same source snapshot. Selection is explicit.
#![forbid(unsafe_code)]

use std::fmt;
use std::fs;
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use xpplab_core::{Experiment as NativeExperiment, Model};
use xpplab_legacy::{LegacyModel, NameList};

#[derive(Clone, Copy)]
pub enum Backend<'a> {
    Native,
    /// Absolute paths to trusted local binaries are required.
    Legacy {
        worker: &'a Path,
        library: &'a Path,
    },
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum BackendKind {
    Native,
    Legacy,
}

#[derive(Debug)]
pub enum Error {
    Native(xpplab_core::Error),
    Legacy(xpplab_legacy::Error),
    Io(io::Error),
    Contract(&'static str),
}

impl fmt::Display for Error {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Native(e) => write!(out, "native engine: {e}"),
            Self::Legacy(e) => write!(out, "legacy engine: {e}"),
            Self::Io(e) => write!(out, "model snapshot: {e}"),
            Self::Contract(reason) => out.write_str(reason),
        }
    }
}

impl std::error::Error for Error {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Native(e) => Some(e),
            Self::Legacy(e) => Some(e),
            Self::Io(e) => Some(e),
            Self::Contract(_) => None,
        }
    }
}
impl From<xpplab_core::Error> for Error {
    fn from(e: xpplab_core::Error) -> Self {
        Self::Native(e)
    }
}
impl From<xpplab_legacy::Error> for Error {
    fn from(e: xpplab_legacy::Error) -> Self {
        Self::Legacy(e)
    }
}
impl From<io::Error> for Error {
    fn from(e: io::Error) -> Self {
        Self::Io(e)
    }
}

/// Declaration order is preserved and names are in canonical ASCII lowercase.
#[derive(Clone, Debug, PartialEq)]
pub struct Declaration {
    pub name: String,
    pub default: f64,
}

fn declarations(names: &[String], values: &[f64]) -> Vec<Declaration> {
    names
        .iter()
        .zip(values)
        .map(|(name, &default)| Declaration {
            name: name.clone(),
            default,
        })
        .collect()
}

fn c_declarations(engine: &mut LegacyModel, list: NameList) -> Result<Vec<Declaration>, Error> {
    engine
        .names(list)?
        .into_iter()
        .map(|name| {
            Ok(Declaration {
                default: engine.get(&name)?,
                name: name.to_ascii_lowercase(),
            })
        })
        .collect()
}

fn source_bytes(path: &Path) -> Result<Vec<u8>, Error> {
    const LIMIT: u64 = 16 * 1024 * 1024;
    let mut bytes = Vec::new();
    fs::File::open(path)?
        .take(LIMIT + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() as u64 > LIMIT {
        return Err(Error::Contract("top-level source exceeds 16 MiB"));
    }
    Ok(bytes)
}
struct PrivateSource(PathBuf);
impl PrivateSource {
    fn create(source: &str) -> io::Result<Self> {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let mut builder = fs::DirBuilder::new();
        // Atomic single-directory creation reports collisions with existing entries.
        builder.recursive(false);
        #[cfg(unix)]
        {
            use std::os::unix::fs::DirBuilderExt;
            builder.mode(0o700);
        }
        let parent = std::env::temp_dir();
        for _ in 0..128 {
            let seq = NEXT.fetch_add(1, Ordering::Relaxed);
            let dir = parent.join(format!("xpplab-rust-source-{}-{seq}", std::process::id()));
            match builder.create(&dir) {
                Ok(()) => {
                    let owner = Self(dir);
                    let mut options = fs::OpenOptions::new();
                    options.write(true).create_new(true);
                    #[cfg(unix)]
                    {
                        use std::os::unix::fs::OpenOptionsExt;
                        options.mode(0o600);
                    }
                    options.open(owner.path())?.write_all(source.as_bytes())?;
                    return Ok(owner);
                }
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            }
        }
        Err(io::Error::new(
            io::ErrorKind::AlreadyExists,
            "could not reserve a private model directory",
        ))
    }
    fn path(&self) -> PathBuf {
        self.0.join("model.ode")
    }
}
impl Drop for PrivateSource {
    fn drop(&mut self) {
        let _ = fs::remove_file(self.path());
        let _ = fs::remove_dir(&self.0);
    }
}

enum Execution {
    Native(NativeExperiment),
    Legacy {
        // Field drop order stops the worker before removing its working directory.
        engine: LegacyModel,
        _source: Option<PrivateSource>,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Precision {
    Binary64,
    Binary32Widened,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Status {
    Completed,
    Bound,
    NumericalFailure,
    Event(i32),
    Section,
    Cancelled,
    Deadline,
    StorageLimit,
    Unreported,
}

#[derive(Debug)]
pub enum EffectiveSettings {
    Native(xpplab_core::Settings),
    /// Original diagnostics include the exact C method, DT, NOUT, tolerances,
    /// transient, coordinate and history requirements on ordinary runs.
    Legacy {
        diagnostics_json: Option<String>,
    },
}

/// Method requested by the loaded model. API 30 exposes METH as a numeric ID.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum MethodRequest {
    Native(xpplab_core::Method),
    LegacyId(i32),
}

#[derive(Debug)]
pub struct RunReport {
    pub selected_backend: BackendKind,
    pub executed_backend: Option<BackendKind>,
    pub source_fingerprint: String,
    pub source_path: Option<PathBuf>,
    pub requested_method: MethodRequest,
    pub states: Vec<String>,
    pub auxiliaries: Vec<String>,
    /// Actual exported column names and data, including any C model selection.
    pub trajectory: xpplab_legacy::Table,
    pub status: Status,
    pub message: Option<String>,
    pub precision: Precision,
    pub settings: EffectiveSettings,
    pub requested_end: Option<f64>,
    pub solver_time: Option<f64>,
    pub last_sample_time: Option<f64>,
    pub steps: Option<usize>,
    pub evaluations: Option<usize>,
}

pub struct Experiment {
    source_fingerprint: String,
    source_path: Option<PathBuf>,
    requested_method: MethodRequest,
    auxiliaries: Vec<String>,
    execution: Execution,
    states: Vec<Declaration>,
    parameters: Vec<Declaration>,
}

impl Experiment {
    /// Source-only legacy models load in an isolated directory. Use from_path
    /// for a model whose includes, lookup tables or other inputs are relative.
    pub fn from_source(backend: Backend<'_>, source: &str) -> Result<Self, Error> {
        Self::load(backend, source.as_bytes(), None)
    }

    /// The digest identifies the top-level source bytes. Dependencies of legacy
    /// multi-file models must also be archived by the caller for replay.
    pub fn from_path(backend: Backend<'_>, path: impl AsRef<Path>) -> Result<Self, Error> {
        let path = path.as_ref();
        Self::load(backend, &source_bytes(path)?, Some(path))
    }

    fn load(backend: Backend<'_>, bytes: &[u8], path: Option<&Path>) -> Result<Self, Error> {
        let source_fingerprint = xpplab_core::source_fingerprint(bytes);
        let text = || {
            std::str::from_utf8(bytes)
                .map_err(|_| Error::Contract("source snapshot requires UTF-8"))
        };
        let (execution, states, parameters, auxiliaries, requested_method) = match backend {
            Backend::Native => {
                let definition = Model::parse(text()?)?;
                let states = declarations(definition.states(), definition.initial_values());
                let parameters =
                    declarations(definition.parameters(), definition.parameter_values());
                let auxiliaries = definition.auxiliaries().to_vec();
                let requested_method = MethodRequest::Native(definition.settings().method);
                (
                    Execution::Native(NativeExperiment::new(Arc::new(definition))),
                    states,
                    parameters,
                    auxiliaries,
                    requested_method,
                )
            }
            Backend::Legacy { worker, library } => {
                if !worker.is_absolute() || !library.is_absolute() {
                    return Err(Error::Contract(
                        "the worker and C library paths must be absolute",
                    ));
                }
                if bytes.len() > 16 * 1024 * 1024 {
                    return Err(Error::Contract("top-level source exceeds 16 MiB"));
                }
                let snapshot = if path.is_none() {
                    Some(PrivateSource::create(text()?)?)
                } else {
                    None
                };
                let file = match &snapshot {
                    Some(s) => s.path(),
                    None => path.unwrap().to_owned(),
                };
                let mut engine = LegacyModel::open(worker, library, &file)?;
                if path.is_some() && source_bytes(&file)? != bytes {
                    return Err(Error::Contract("model source changed during loading"));
                }
                let states = c_declarations(&mut engine, NameList::Variables)?;
                let parameters = c_declarations(&mut engine, NameList::Parameters)?;
                let state_names: std::collections::HashSet<_> =
                    states.iter().map(|state| state.name.as_str()).collect();
                // ONLY can omit time or a state and can reorder exported columns.
                let auxiliaries = engine
                    .names(NameList::Columns)?
                    .into_iter()
                    .map(|n| n.to_ascii_lowercase())
                    .filter(|n| n != "t" && !state_names.contains(n.as_str()))
                    .collect();
                let method = engine.get("METH")?;
                if !method.is_finite()
                    || method.fract() != 0.
                    || method < 0.
                    || method > i32::MAX as f64
                {
                    return Err(Error::Contract("invalid legacy method identifier"));
                }
                let requested_method = MethodRequest::LegacyId(method as i32);
                (
                    Execution::Legacy {
                        engine,
                        _source: snapshot,
                    },
                    states,
                    parameters,
                    auxiliaries,
                    requested_method,
                )
            }
        };
        Ok(Self {
            source_fingerprint,
            source_path: path.map(Path::to_owned),
            requested_method,
            auxiliaries,
            execution,
            states,
            parameters,
        })
    }

    pub fn source_fingerprint(&self) -> &str {
        &self.source_fingerprint
    }

    pub fn set_parameter(&mut self, name: &str, value: f64) -> Result<(), Error> {
        if !value.is_finite()
            || !self
                .parameters
                .iter()
                .any(|d| d.name.eq_ignore_ascii_case(name))
        {
            return Err(Error::Contract("unknown parameter or nonfinite value"));
        }
        match &mut self.execution {
            Execution::Native(e) => e.set_parameter(name, value)?,
            Execution::Legacy { engine, .. } => engine.set(name, &value.to_string())?,
        }
        Ok(())
    }

    pub fn set_initial(&mut self, name: &str, value: f64) -> Result<(), Error> {
        if !value.is_finite()
            || !self
                .states
                .iter()
                .any(|d| d.name.eq_ignore_ascii_case(name))
        {
            return Err(Error::Contract("unknown state or nonfinite value"));
        }
        match &mut self.execution {
            Execution::Native(e) => e.set_initial(name, value)?,
            Execution::Legacy { engine, .. } => engine.set(name, &value.to_string())?,
        }
        Ok(())
    }

    pub fn run(&mut self, cancelled: &AtomicBool) -> Result<RunReport, Error> {
        self.run_with_deadline(cancelled, None)
    }

    /// An in-flight legacy interruption retires its worker. Native outcomes
    /// retain accepted samples. Previously returned snapshots remain owned.
    pub fn run_with_deadline(
        &mut self,
        cancelled: &AtomicBool,
        deadline: Option<Instant>,
    ) -> Result<RunReport, Error> {
        let backend = self.backend();
        let fields = self
            .states
            .iter()
            .map(|s| s.name.clone())
            .collect::<Vec<_>>();
        let mut result = RunReport {
            selected_backend: backend,
            executed_backend: Some(backend),
            source_fingerprint: self.source_fingerprint.clone(),
            states: fields,
            source_path: self.source_path.clone(),
            requested_method: self.requested_method,
            auxiliaries: self.auxiliaries.clone(),
            status: Status::Unreported,
            trajectory: xpplab_legacy::Table {
                rows: 0,
                columns: Vec::new(),
            },
            message: None,
            settings: EffectiveSettings::Legacy {
                diagnostics_json: None,
            },
            precision: Precision::Binary32Widened,
            requested_end: None,
            solver_time: None,
            last_sample_time: None,
            steps: None,
            evaluations: None,
        };
        match &mut self.execution {
            Execution::Native(engine) => {
                let settings = engine.model().settings();
                result.settings = EffectiveSettings::Native(settings);
                result.precision = Precision::Binary64;
                let already_cancelled = cancelled.load(Ordering::Acquire);
                if already_cancelled || deadline.is_some_and(|d| Instant::now() >= d) {
                    result.status = if already_cancelled {
                        Status::Cancelled
                    } else {
                        Status::Deadline
                    };
                    result.executed_backend = None;
                    result.requested_end = Some(settings.t0 + settings.total.copysign(settings.dt));
                    result.message = Some("interrupted before dispatch".into());
                    return Ok(result);
                }
                let (output, timed_out) = if let Some(limit) = deadline {
                    let stopped = AtomicBool::new(false);
                    std::thread::scope(|scope| -> Result<_, Error> {
                        let (done, wait) = std::sync::mpsc::channel::<()>();
                        let flag = &stopped;
                        let watch =
                            std::thread::Builder::new().spawn_scoped(scope, move || loop {
                                if cancelled.load(Ordering::Acquire) {
                                    flag.store(true, Ordering::Release);
                                    break false;
                                }
                                let remaining = limit.saturating_duration_since(Instant::now());
                                if remaining.is_zero() {
                                    flag.store(true, Ordering::Release);
                                    break true;
                                }
                                if !matches!(
                                    wait.recv_timeout(remaining.min(Duration::from_millis(5))),
                                    Err(std::sync::mpsc::RecvTimeoutError::Timeout)
                                ) {
                                    break false;
                                }
                            })?;
                        let run = engine.run(settings, &stopped);
                        let _ = done.send(());
                        let timed_out = watch
                            .join()
                            .map_err(|_| Error::Contract("native deadline supervisor failed"))?;
                        Ok((run?, timed_out))
                    })?
                } else {
                    (engine.run(settings, cancelled)?, false)
                };
                result.requested_end = Some(output.requested_end);
                result.solver_time = Some(output.solver_time);
                result.message = output.message;
                use xpplab_core::Termination as T;
                result.status = match output.termination {
                    T::Completed => Status::Completed,
                    T::Event(n) => Status::Event(n as i32),
                    T::Bound => Status::Bound,
                    T::NumericalFailure => Status::NumericalFailure,
                    T::StorageLimit => Status::StorageLimit,
                    T::Cancelled if timed_out => Status::Deadline,
                    T::Cancelled => Status::Cancelled,
                };
                let tr = output.trajectory;
                result.last_sample_time = tr.times.last().copied();
                result.steps = Some(tr.steps);
                result.evaluations = Some(tr.rhs_evaluations);
                result.trajectory.rows = tr.times.len();
                result.trajectory.columns.push(xpplab_legacy::Column {
                    name: "t".into(),
                    values: tr.times,
                });
                for (names, data) in [
                    (engine.model().states(), tr.values),
                    (engine.model().auxiliaries(), tr.auxiliary_values),
                ] {
                    for (j, name) in names.iter().enumerate() {
                        result.trajectory.columns.push(xpplab_legacy::Column {
                            name: name.clone(),
                            values: data.chunks_exact(names.len()).map(|r| r[j]).collect(),
                        });
                    }
                }
            }
            Execution::Legacy { engine, .. } => {
                let run = match engine.run_controlled(cancelled, deadline) {
                    Ok(r) => r,
                    Err(xpplab_legacy::Error::Interrupted { deadline, retired }) => {
                        result.status = if deadline {
                            Status::Deadline
                        } else {
                            Status::Cancelled
                        };
                        result.executed_backend = retired.then_some(backend);
                        result.message = Some(if retired {
                            "interrupted C worker was retired; reopen the model".into()
                        } else {
                            "interrupted before dispatch".into()
                        });
                        return Ok(result);
                    }
                    Err(e) => return Err(e.into()),
                };
                result.message = match run.termination {
                    xpplab_legacy::Termination::Success => None,
                    xpplab_legacy::Termination::Bound(s) => {
                        result.status = Status::Bound;
                        Some(s)
                    }
                    xpplab_legacy::Termination::NumericalFailure(s) => {
                        result.status = Status::NumericalFailure;
                        Some(s)
                    }
                };
                result.settings = EffectiveSettings::Legacy {
                    diagnostics_json: run.diagnostics_json,
                };
                result.trajectory = run.trajectory;
                if let Some(info) = engine.run_info()? {
                    result.requested_end = Some(info.requested_end);
                    result.solver_time = Some(info.solver_time);
                    result.last_sample_time = info.last_sample_time;
                    result.status = match info.status {
                        0 => Status::Completed,
                        1 => Status::Event(info.event),
                        2 => Status::Section,
                        3 => Status::Bound,
                        4 => Status::NumericalFailure,
                        _ => Status::Unreported,
                    };
                }
            }
        }
        Ok(result)
    }
    pub fn backend(&self) -> BackendKind {
        match self.execution {
            Execution::Native(_) => BackendKind::Native,
            Execution::Legacy { .. } => BackendKind::Legacy,
        }
    }
    pub fn states(&self) -> &[Declaration] {
        &self.states
    }
    pub fn auxiliaries(&self) -> &[String] {
        &self.auxiliaries
    }
    pub fn parameters(&self) -> &[Declaration] {
        &self.parameters
    }

    /// Return binary64 derivatives in declaration order. The state and time
    /// belong to this call. Parameters use the current experiment overrides.
    pub fn rhs(&mut self, time: f64, state: &[f64]) -> Result<Vec<f64>, Error> {
        if state.len() != self.states.len()
            || !time.is_finite()
            || !state.iter().all(|v| v.is_finite())
        {
            return Err(Error::Contract(
                "RHS requires finite time and one finite value per state",
            ));
        }
        let values = match &mut self.execution {
            Execution::Native(e) => e.rhs(time, state)?,
            Execution::Legacy { engine, .. } => engine.rhs(time, state)?,
        };
        if values.len() != state.len() || !values.iter().all(|v| v.is_finite()) {
            return Err(Error::Contract(
                "backend returned an invalid or nonfinite derivative",
            ));
        }
        Ok(values)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_private_snapshot_has_a_bounded_lifetime() {
        let bytes = "# UTF-8 café\r\nx'=0\r\ndone\r\n";
        let snapshot = PrivateSource::create(bytes).unwrap();
        let other = PrivateSource::create(bytes).unwrap();
        assert_ne!(other.0, snapshot.0);
        let path = snapshot.path();
        assert_eq!(fs::read(&path).unwrap(), bytes.as_bytes());
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(
                fs::metadata(&snapshot.0).unwrap().permissions().mode() & 0o077,
                0
            );
        }
        drop(snapshot);
        assert!(!path.parent().unwrap().exists());
        assert!(other.path().is_file());
    }

    #[test]
    #[ignore = "requires XPPLAB_RUST_ENGINE and XPPLAB_RUST_WORKER"]
    fn c_file_model_resolves_its_relative_include() {
        let worker = PathBuf::from(std::env::var_os("XPPLAB_RUST_WORKER").unwrap());
        let library = PathBuf::from(std::env::var_os("XPPLAB_RUST_ENGINE").unwrap());
        let source = "# relative include\n#include odepars.inc\nx'=gain\n@ dt=.1,total=.2\ndone\n";
        let snapshot = PrivateSource::create(source).unwrap();
        fs::write(snapshot.0.join("odepars.inc"), "par gain=3\n").unwrap();
        let mut model = Experiment::from_path(
            Backend::Legacy {
                worker: &worker,
                library: &library,
            },
            snapshot.path(),
        )
        .unwrap();
        assert_eq!(model.parameters()[0].default, 3.0);
        let run = model.run(&AtomicBool::new(false)).unwrap();
        assert_eq!(run.status, Status::Completed);
        assert_eq!(run.source_path, Some(snapshot.path()));
        assert_eq!(
            run.source_fingerprint,
            xpplab_core::source_fingerprint(source.as_bytes())
        );
        assert_eq!(run.requested_method, MethodRequest::LegacyId(3));
        assert_eq!(run.trajectory.columns[1].values[2], f64::from(0.6_f32));
    }
}
