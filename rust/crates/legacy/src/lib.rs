//! Experimental process-isolated bindings to XPP Lab C engine APIs 30 through 32.
//! Every model owns a worker. Values returned to Rust are owned snapshots.
#![forbid(unsafe_code)]

use std::fmt;
use std::io::{self, Read, Write};
use std::marker::PhantomData;
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc;
use std::time::{Duration, Instant};

const ARG_LIMIT: usize = 1024 * 1024;
const FRAME_LIMIT: usize = 64 * 1024 * 1024;

#[derive(Debug)]
pub enum Error {
    Engine { code: i32, message: String },
    Transport(io::Error),
    Adapter(String),
    Interrupted { deadline: bool, retired: bool },
    Invalid(&'static str),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Engine { code, message } => write!(f, "C engine {code}: {message}"),
            Self::Transport(error) => write!(f, "C worker: {error}"),
            Self::Interrupted { deadline, retired } => write!(
                f,
                "{} (worker retired: {retired})",
                if *deadline {
                    "C worker deadline reached"
                } else {
                    "C worker cancelled"
                }
            ),
            Self::Adapter(message) => write!(f, "C adapter: {message}"),
            Self::Invalid(message) => f.write_str(message),
        }
    }
}
impl std::error::Error for Error {}
impl From<io::Error> for Error {
    fn from(error: io::Error) -> Self {
        Self::Transport(error)
    }
}
type Result<T> = std::result::Result<T, Error>;

#[repr(u8)]
#[derive(Clone, Copy)]
pub enum NameList {
    Variables = 0,
    Parameters = 1,
    Columns = 2,
    Sets = 3,
}

#[derive(Debug)]
pub struct Column {
    pub name: String,
    pub values: Vec<f64>,
}
#[derive(Debug)]
pub struct Table {
    pub rows: usize,
    pub columns: Vec<Column>,
}

#[derive(Debug)]
pub enum Termination {
    Success,
    Bound(String),
    NumericalFailure(String),
}
#[derive(Debug)]
pub struct Run {
    /// Includes the retained prefix for a BOUND or solver failure.
    pub trajectory: Table,
    pub termination: Termination,
    /// Absent for ranges and ensembles.
    pub diagnostics_json: Option<String>,
}

struct Reply {
    data: Vec<u8>,
    offset: usize,
}
impl Reply {
    fn bytes(&mut self, n: usize) -> Result<&[u8]> {
        let start = self.offset;
        let end = start
            .checked_add(n)
            .ok_or(Error::Invalid("invalid length"))?;
        let data = self
            .data
            .get(start..end)
            .ok_or(Error::Invalid("truncated worker response"))?;
        self.offset = end;
        Ok(data)
    }
    fn u32(&mut self) -> Result<u32> {
        Ok(u32::from_le_bytes(self.bytes(4)?.try_into().unwrap()))
    }
    fn i32(&mut self) -> Result<i32> {
        Ok(self.u32()? as i32)
    }
    fn f64(&mut self) -> Result<f64> {
        Ok(f64::from_le_bytes(self.bytes(8)?.try_into().unwrap()))
    }
    fn blob(&mut self) -> Result<&[u8]> {
        let size = self.u32()? as usize;
        self.bytes(size)
    }
    fn text(&mut self) -> Result<String> {
        String::from_utf8(self.blob()?.to_vec())
            .map_err(|_| Error::Invalid("invalid UTF-8 from worker"))
    }
    fn vector(&mut self, n: usize) -> Result<Vec<f64>> {
        let len = n
            .checked_mul(8)
            .ok_or(Error::Invalid("invalid vector length"))?;
        Ok(self
            .bytes(len)?
            .chunks_exact(8)
            .map(|a| f64::from_le_bytes(a.try_into().unwrap()))
            .collect())
    }
    fn table(&mut self) -> Result<Table> {
        let rows = self.u32()? as usize;
        let n = self.u32()? as usize;
        if n > 65_536 {
            return Err(Error::Invalid("invalid column count"));
        }
        let mut columns = Vec::with_capacity(n);
        for _ in 0..n {
            columns.push(Column {
                name: self.text()?,
                values: self.vector(rows)?,
            });
        }
        Ok(Table { rows, columns })
    }
    fn end(&self) -> Result<()> {
        if self.offset == self.data.len() {
            Ok(())
        } else {
            Err(Error::Invalid("trailing worker bytes"))
        }
    }
}

#[derive(Debug)]
pub struct RunInfo {
    pub requested_end: f64,
    pub solver_time: f64,
    pub last_sample_time: Option<f64>,
    pub status: i32,
    pub event: i32,
}

struct Scratch(PathBuf);
impl Scratch {
    fn new() -> io::Result<Self> {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let mut builder = std::fs::DirBuilder::new();
        builder.recursive(false);
        #[cfg(unix)]
        {
            use std::os::unix::fs::DirBuilderExt;
            builder.mode(0o700);
        }
        for _ in 0..128 {
            let seq = NEXT.fetch_add(1, Ordering::Relaxed);
            let dir =
                std::env::temp_dir().join(format!("xpplab-worker-{}-{seq}", std::process::id()));
            match builder.create(&dir) {
                Ok(()) => return Ok(Self(dir)),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            }
        }
        Err(io::Error::other(
            "could not reserve an exclusive worker scratch directory",
        ))
    }
}
impl Drop for Scratch {
    fn drop(&mut self) {
        // Only this parent-created root is removed, also after abnormal worker exit.
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// A private loaded engine and its single-threaded worker. The worker and
/// library are trusted executable paths supplied by the embedding application.
pub struct LegacyModel {
    child: Child,
    input: Option<ChildStdin>,
    output: ChildStdout,
    // Keep engine calls on the owning thread. Scientific snapshots can travel.
    _owner: PhantomData<Rc<()>>,
    _scratch: Scratch,
}

impl LegacyModel {
    pub fn open(
        worker: impl AsRef<Path>,
        library: impl AsRef<Path>,
        model: impl AsRef<Path>,
    ) -> Result<Self> {
        let cwd = std::env::current_dir()?;
        let library = cwd.join(library);
        let model = cwd.join(model);
        let utf8 = |p: &Path| {
            p.to_str()
                .map(str::as_bytes)
                .map(<[u8]>::to_vec)
                .ok_or(Error::Invalid("the C engine requires UTF-8 paths"))
        };
        let model_dir = model
            .parent()
            .ok_or(Error::Invalid("expected a model file"))?;
        let (library, model) = (utf8(&library)?, utf8(&model)?);
        let scratch = Scratch::new()?;
        let mut child = Command::new(cwd.join(worker))
            .env("TMPDIR", &scratch.0)
            .env("TEMP", &scratch.0)
            .env("TMP", &scratch.0)
            .current_dir(model_dir)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()?;
        let input = child.stdin.take();
        let output = child.stdout.take().expect("piped stdout");
        let mut obj = Self {
            child,
            input,
            output,
            _owner: PhantomData,
            _scratch: scratch,
        };
        obj.request(b'O', &[&library, &model], |r| {
            if !matches!(r.u32()?, 30..=32) {
                return Err(Error::Invalid("expected C API 30 through 32"));
            }
            Ok(())
        })?;
        Ok(obj)
    }

    fn exchange(
        input: &mut Option<ChildStdin>,
        output: &mut ChildStdout,
        op: u8,
        args: &[&[u8]],
    ) -> Result<(i32, Reply)> {
        let input = input.as_mut().ok_or(Error::Invalid("worker is closed"))?;
        input.write_all(&[op, args.len() as u8])?;
        for bytes in args {
            input.write_all(&(bytes.len() as u32).to_le_bytes())?;
            input.write_all(bytes)?;
        }
        input.flush()?;
        let mut header = [0; 8];
        output.read_exact(&mut header)?;
        let status = i32::from_le_bytes(header[..4].try_into().unwrap());
        let len = u32::from_le_bytes(header[4..].try_into().unwrap()) as usize;
        if len > FRAME_LIMIT {
            return Err(Error::Invalid("oversized worker response"));
        }
        let mut data = vec![0; len];
        output.read_exact(&mut data)?;
        Ok((status, Reply { data, offset: 0 }))
    }
    fn request<T>(
        &mut self,
        op: u8,
        args: &[&[u8]],
        decode: impl FnOnce(&mut Reply) -> Result<T>,
    ) -> Result<T> {
        if args.len() > 3 || args.iter().any(|a| a.len() > ARG_LIMIT) {
            return Err(Error::Invalid("argument exceeds the adapter limit"));
        }
        let frame = Self::exchange(&mut self.input, &mut self.output, op, args);
        self.decode_frame(frame, decode)
    }
    fn decode_frame<T>(
        &mut self,
        frame: Result<(i32, Reply)>,
        decode: impl FnOnce(&mut Reply) -> Result<T>,
    ) -> Result<T> {
        let (status, mut reply) = match frame {
            Ok(reply) => reply,
            Err(error) => {
                self.input.take();
                let _ = self.child.kill();
                return Err(error);
            }
        };
        if status != 0 {
            let message = String::from_utf8_lossy(reply.blob()?).into_owned();
            reply.end()?;
            if status == -100 {
                return Err(Error::Adapter(message));
            }
            if status == -3 {
                self.input.take();
            }
            return Err(Error::Engine {
                code: status,
                message,
            });
        }
        let value = decode(&mut reply)?;
        reply.end()?;
        Ok(value)
    }

    /// Release the image and wait for confirmation that worker cleanup succeeded.
    /// Drop also reaps the worker, but cannot return a shutdown error.
    pub fn close(mut self) -> Result<()> {
        self.input.take();
        let status = self.child.wait()?;
        if !status.success() {
            return Err(Error::Transport(io::Error::other(format!(
                "worker exited with {status}"
            ))));
        }
        Ok(())
    }

    pub fn names(&mut self, list: NameList) -> Result<Vec<String>> {
        self.request(b'N', &[&[list as u8]], |r| {
            let n = r.u32()?;
            if n > 65_536 {
                return Err(Error::Invalid("invalid name count"));
            }
            (0..n).map(|_| r.text()).collect()
        })
    }
    pub fn get(&mut self, name: &str) -> Result<f64> {
        self.request(b'G', &[name.as_bytes()], Reply::f64)
    }
    pub fn set(&mut self, name: &str, value: &str) -> Result<()> {
        self.request(b'S', &[name.as_bytes(), value.as_bytes()], |_| Ok(()))
    }
    /// One slot per XPPE_VARIABLES entry. Markov slots, which have no
    /// deterministic derivative, hold NaN.
    pub fn rhs(&mut self, time: f64, state: &[f64]) -> Result<Vec<f64>> {
        if state.len() > ARG_LIMIT / 8 {
            return Err(Error::Invalid("state exceeds the adapter limit"));
        }
        let data: Vec<_> = state.iter().flat_map(|x| x.to_le_bytes()).collect();
        self.request(b'D', &[&time.to_le_bytes(), &data], |r| {
            r.vector(state.len())
        })
    }
    pub fn run(&mut self) -> Result<Run> {
        self.request(b'R', &[], Self::decode_run)
    }

    /// A cancelled or timed-out in-flight C call is stopped by killing and
    /// reaping its process. Other model workers and previously copied data survive.
    pub fn run_controlled(
        &mut self,
        cancel: &AtomicBool,
        deadline: Option<Instant>,
    ) -> Result<Run> {
        let interruption = || {
            if cancel.load(Ordering::Acquire) {
                Some(false)
            } else if deadline.is_some_and(|d| Instant::now() >= d) {
                Some(true)
            } else {
                None
            }
        };
        if let Some(deadline) = interruption() {
            return Err(Error::Interrupted {
                deadline,
                retired: false,
            });
        }
        let child = &mut self.child;
        let input = &mut self.input;
        let output = &mut self.output;
        let frame = std::thread::scope(|scope| -> Result<_> {
            let (done, wait) = mpsc::channel::<()>();
            let watcher = std::thread::Builder::new()
                .name("xpplab-worker-deadline".into())
                .spawn_scoped(scope, move || -> io::Result<Option<bool>> {
                    loop {
                        let quantum = Duration::from_millis(5);
                        let timeout = deadline.map_or(quantum, |d| {
                            d.saturating_duration_since(Instant::now()).min(quantum)
                        });
                        match wait.recv_timeout(timeout) {
                            Ok(()) | Err(mpsc::RecvTimeoutError::Disconnected) => return Ok(None),
                            Err(mpsc::RecvTimeoutError::Timeout) => (),
                        }
                        if let Some(reason) = interruption() {
                            if child.try_wait()?.is_none() {
                                child.kill()?;
                                child.wait()?;
                            }
                            return Ok(Some(reason));
                        }
                    }
                })?;
            let frame = Self::exchange(input, output, b'R', &[]);
            let _ = done.send(());
            if let Some(deadline) = watcher
                .join()
                .map_err(|_| Error::Invalid("worker supervisor failed"))??
            {
                input.take();
                return Err(Error::Interrupted {
                    deadline,
                    retired: true,
                });
            }
            frame
        });
        if let Err(error @ Error::Interrupted { .. }) = frame {
            return Err(error);
        }
        self.decode_frame(frame, Self::decode_run)
    }

    pub fn run_info(&mut self) -> Result<Option<RunInfo>> {
        self.request(b'Q', &[], |r| {
            if r.u32()? == 0 {
                return Ok(None);
            }
            let requested_end = r.f64()?;
            let solver_time = r.f64()?;
            let last = r.f64()?;
            Ok(Some(RunInfo {
                requested_end,
                solver_time,
                last_sample_time: last.is_finite().then_some(last),
                status: r.i32()?,
                event: r.i32()?,
            }))
        })
    }

    fn decode_run(r: &mut Reply) -> Result<Run> {
        let code = r.i32()?;
        let why = r.text()?;
        let termination = match code {
            0 => Termination::Success,
            -6 => Termination::NumericalFailure(why),
            -7 => Termination::Bound(why),
            _ => return Err(Error::Invalid("unrecognized integration status")),
        };
        let json = r.text()?;
        Ok(Run {
            trajectory: r.table()?,
            termination,
            diagnostics_json: (!json.is_empty()).then_some(json),
        })
    }
    pub fn histogram(&mut self, column: &str, bins: u32, lo: f64, hi: f64) -> Result<Table> {
        let mut ends = [0; 16];
        ends[..8].copy_from_slice(&lo.to_le_bytes());
        ends[8..].copy_from_slice(&hi.to_le_bytes());
        self.request(
            b'H',
            &[column.as_bytes(), &bins.to_le_bytes(), &ends],
            Reply::table,
        )
    }
    pub fn auto(&mut self) -> Auto<'_> {
        Auto(self)
    }
    pub fn source(&mut self, bytes: &[u8]) -> Result<ModelSource<'_>> {
        self.request(b'P', &[bytes], |_| Ok(()))?;
        Ok(ModelSource(self))
    }
}

impl Drop for LegacyModel {
    fn drop(&mut self) {
        // EOF asks the worker to free editor state and close its private
        // engine image and scratch directory. Always reap the process.
        self.input.take();
        let _ = self.child.wait();
    }
}

#[derive(Debug)]
pub struct AutoPoint {
    pub branch: i32,
    pub point: i32,
    pub label: i32,
    pub stable: bool,
    pub periodic: bool,
    pub two_parameter: i32,
    pub primary_parameter: f64,
    pub secondary_parameter: f64,
    pub norm: f64,
    pub period: f64,
    pub type_name: String,
}

pub struct Auto<'a>(&'a mut LegacyModel);
impl Auto<'_> {
    pub fn setting(&mut self, name: &str) -> Result<f64> {
        self.0.request(b'A', &[name.as_bytes()], Reply::f64)
    }
    /// Start a steady-state branch and return the total diagram size.
    /// Call reset before starting a new diagram for the current model.
    pub fn equilibria(&mut self, parameter: &str) -> Result<u32> {
        self.0.request(b'B', &[parameter.as_bytes()], Reply::u32)
    }
    pub fn point(&mut self, index: u32) -> Result<AutoPoint> {
        self.0.request(b'I', &[&index.to_le_bytes()], |r| {
            Ok(AutoPoint {
                branch: r.i32()?,
                point: r.i32()?,
                label: r.i32()?,
                stable: r.i32()? != 0,
                periodic: r.i32()? != 0,
                two_parameter: r.i32()?,
                primary_parameter: r.f64()?,
                secondary_parameter: r.f64()?,
                norm: r.f64()?,
                period: r.f64()?,
                type_name: r.text()?,
            })
        })
    }
    pub fn reset(&mut self) -> Result<()> {
        self.0.request(b'C', &[], |_| Ok(()))
    }
}

pub struct ModelSource<'a>(&'a mut LegacyModel);
impl ModelSource<'_> {
    pub fn snapshot(&mut self) -> Result<(u64, Vec<u8>)> {
        self.0.request(b'T', &[], |r| {
            let revision = u64::from_le_bytes(r.bytes(8)?.try_into().unwrap());
            Ok((revision, r.blob()?.to_vec()))
        })
    }
    pub fn edit_parameter(&mut self, revision: u64, name: &str, value: &str) -> Result<bool> {
        self.0.request(
            b'E',
            &[&revision.to_le_bytes(), name.as_bytes(), value.as_bytes()],
            |r| Ok(r.i32()? == 1),
        )
    }
    pub fn undo(&mut self, revision: u64) -> Result<bool> {
        self.0
            .request(b'U', &[&revision.to_le_bytes()], |r| Ok(r.i32()? == 1))
    }
    pub fn redo(&mut self, revision: u64) -> Result<bool> {
        self.0
            .request(b'Y', &[&revision.to_le_bytes()], |r| Ok(r.i32()? == 1))
    }
}

impl Drop for ModelSource<'_> {
    fn drop(&mut self) {
        let _ = self.0.request(b'F', &[], |_| Ok(()));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_incomplete_and_inconsistent_snapshots() {
        let mut reply = Reply {
            data: vec![8, 0, 0, 0, 1],
            offset: 0,
        };
        assert!(reply.blob().is_err());
        assert!(reply.end().is_err());
        let mut reply = Reply {
            data: vec![1, 0, 0, 0, 255, 255, 255, 255],
            offset: 0,
        };
        assert!(reply.table().is_err());
    }
}
