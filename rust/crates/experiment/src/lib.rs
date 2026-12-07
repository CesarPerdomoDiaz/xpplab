//! A common inspection and vector-field interface for deterministic ODEs.
//! Both backends receive the same source snapshot. Selection is explicit.
#![forbid(unsafe_code)]

use std::fmt;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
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

fn check_declarations(
    engine: &mut LegacyModel,
    list: NameList,
    expected: &[Declaration],
) -> Result<(), Error> {
    let names = engine.names(list)?;
    if names.len() != expected.len() {
        return Err(Error::Contract("C and Rust declaration counts disagree"));
    }
    for (name, declared) in names.iter().zip(expected) {
        if !name.eq_ignore_ascii_case(&declared.name) {
            return Err(Error::Contract(
                "C and Rust declaration names or order disagree",
            ));
        }
        if engine.get(name)?.to_bits() != declared.default.to_bits() {
            return Err(Error::Contract("C and Rust declaration defaults disagree"));
        }
    }
    Ok(())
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
        _source: PrivateSource,
    },
}

pub struct Experiment {
    execution: Execution,
    states: Vec<Declaration>,
    parameters: Vec<Declaration>,
}

impl Experiment {
    /// Compile one immutable, self-contained UTF-8 snapshot. Reject any construct
    /// outside the native deterministic ODE subset for either backend.
    pub fn from_source(backend: Backend<'_>, source: &str) -> Result<Self, Error> {
        let definition = Model::parse(source)?;
        let states = declarations(definition.states(), definition.initial_values());
        let parameters = declarations(definition.parameters(), definition.parameter_values());
        let execution = match backend {
            Backend::Native => Execution::Native(NativeExperiment::new(Arc::new(definition))),
            Backend::Legacy { worker, library } => {
                if !worker.is_absolute() || !library.is_absolute() {
                    return Err(Error::Contract(
                        "the worker and C library paths must be absolute",
                    ));
                }
                let snapshot = PrivateSource::create(source)?;
                let mut engine = LegacyModel::open(worker, library, snapshot.path())?;
                check_declarations(&mut engine, NameList::Variables, &states)?;
                check_declarations(&mut engine, NameList::Parameters, &parameters)?;
                Execution::Legacy {
                    engine,
                    _source: snapshot,
                }
            }
        };
        Ok(Self {
            execution,
            states,
            parameters,
        })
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
    pub fn parameters(&self) -> &[Declaration] {
        &self.parameters
    }

    /// Return binary64 derivatives in declaration order. The state and time
    /// belong to this call. Defaults and parameters stay as declared in the source.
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
}
