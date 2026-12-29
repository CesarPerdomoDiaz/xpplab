//! Portable oriented restart. No parsing files, deserializing code or changing
//! the caller's experiment. Values use little-endian binary64 throughout.
use super::{
    AtomicBool, Branch, BranchOptions, Checkpoint, Error, Experiment, MeshChange, Method, Phase,
    SegmentGuards, Work,
};
use crate::{analysis::periodic::ShootingOptions, source_fingerprint};

const MAGIC: &[u8; 8] = b"XPPMSH01";
const DIGEST: usize = 64;
/// At most 511 nodal values twice, 256 edges and a bounded header.
pub const MAX_CHECKPOINT_BYTES: usize = 11 * 1024;

fn count(bytes: &mut Vec<u8>, value: usize) {
    bytes.extend_from_slice(&(value as u64).to_le_bytes());
}
fn numbers(bytes: &mut Vec<u8>, values: &[f64]) {
    for value in values {
        bytes.extend_from_slice(&value.to_le_bytes());
    }
}

fn identity(exp: &Experiment) -> String {
    let model = exp.model();
    let mut bytes = MAGIC.to_vec();
    bytes.extend_from_slice(model.source_sha256.as_bytes());
    count(&mut bytes, usize::from(model.register_stats().is_some()));
    count(&mut bytes, model.dependencies().len());
    for (name, hash) in model.dependencies() {
        count(&mut bytes, name.len());
        bytes.extend_from_slice(name.as_bytes());
        bytes.extend_from_slice(hash.as_bytes());
    }
    for (names, values) in [
        (model.states(), exp.initial_values()),
        (model.parameters(), exp.parameter_values()),
    ] {
        count(&mut bytes, names.len());
        for name in names {
            count(&mut bytes, name.len());
            bytes.extend_from_slice(name.as_bytes());
        }
        numbers(&mut bytes, values);
    }
    let tables = exp.bindings().tables;
    count(&mut bytes, tables.len());
    for table in tables {
        count(&mut bytes, table.samples().len());
        numbers(&mut bytes, table.samples());
    }
    source_fingerprint(&bytes)
}

struct Reader<'a>(&'a [u8]);
impl Reader<'_> {
    fn word(&mut self) -> Result<[u8; 8], Error> {
        let (word, rest) = self
            .0
            .split_first_chunk()
            .ok_or_else(|| Error::new("truncated mesh checkpoint"))?;
        self.0 = rest;
        Ok(*word)
    }
    fn count(&mut self) -> Result<usize, Error> {
        usize::try_from(u64::from_le_bytes(self.word()?))
            .map_err(|_| Error::new("invalid mesh checkpoint count"))
    }
    fn value(&mut self) -> Result<f64, Error> {
        let x = f64::from_le_bytes(self.word()?);
        if !x.is_finite() {
            return Err(Error::new(
                "nonfinite mesh checkpoint coordinate or setting",
            ));
        }
        Ok(x)
    }
    fn vector(&mut self, n: usize) -> Result<Vec<f64>, Error> {
        (0..n).map(|_| self.value()).collect()
    }
}

pub(super) fn valid_size(
    method: Method,
    segments: usize,
    n: usize,
    options: ShootingOptions,
) -> bool {
    let range = match method {
        Method::Multiple => 2..=32,
        _ => 4..=256,
    };
    range.contains(&segments)
        && segments * n <= 511
        && options.steps.is_multiple_of(segments)
        && options.steps / segments >= 2
        // Honor the browser limits even when the settings arrive in a record.
        && (!cfg!(target_arch = "wasm32") ||
            (segments <= 64 && options.steps <= 1024 && options.max_iterations <= 16))
}

impl Checkpoint {
    /// Store the last point with a resolved tangent. Keep the original .ode,
    /// its named resources and the initial experiment inputs alongside it.
    /// The checksum detects corruption, not malicious authorship.
    pub fn to_bytes(&self) -> Vec<u8> {
        let model = self.experiment.model();
        let index = model
            .parameters()
            .iter()
            .position(|name| name.eq_ignore_ascii_case(&self.parameter))
            .unwrap();
        let segments = self.segments();
        let mut bytes = MAGIC.to_vec();
        bytes.extend_from_slice(identity(&self.experiment).as_bytes());
        let kind = match self.method {
            Method::Multiple => 0,
            // A supplied time mesh without redistribution. Older readers
            // reject this tag rather than treating the grid as uniform.
            Method::Collocation if !self.edges.is_empty() => 6,
            Method::Collocation => 1,
            Method::Redistributed(n) => 1 + n,
        };
        let settings = self.settings.shooting;
        for value in [
            index,
            kind,
            segments,
            settings.steps,
            settings.max_iterations,
        ] {
            count(&mut bytes, value);
        }
        numbers(
            &mut bytes,
            &[
                settings.tolerance,
                self.settings.ds,
                self.period_guess,
                self.period_scale,
                self.length,
                self.tangent_parameter
                    .expect("only oriented checkpoints are exposed"),
            ],
        );
        numbers(&mut bytes, &self.phase.seed);
        numbers(&mut bytes, &self.phase.normal);
        numbers(&mut bytes, &self.edges);
        numbers(&mut bytes, &self.coordinates);
        numbers(&mut bytes, &self.border);
        bytes.extend_from_slice(source_fingerprint(&bytes).as_bytes());
        debug_assert!(bytes.len() <= MAX_CHECKPOINT_BYTES);
        bytes
    }

    /// Check the record against the original experiment. Re-evaluate the
    /// model equations, phase section and oriented tangent before accepting
    /// even the first point. An optional mesh change takes place after that.
    pub fn resume_from_bytes(
        exp: &Experiment,
        bytes: &[u8],
        points: usize,
        change: MeshChange,
        cancel: &AtomicBool,
    ) -> Result<Branch, Error> {
        Self::resume_from_bytes_with_guard(exp, bytes, points, change, None, cancel)
    }

    /// As above, optionally checking resolution throughout this segment.
    pub fn resume_from_bytes_with_guard(
        exp: &Experiment,
        bytes: &[u8],
        points: usize,
        change: MeshChange,
        guard_defect: Option<f64>,
        cancel: &AtomicBool,
    ) -> Result<Branch, Error> {
        Self::resume_from_bytes_with_guards(
            exp,
            bytes,
            points,
            change,
            SegmentGuards {
                guard_defect,
                ..Default::default()
            },
            cancel,
        )
    }

    /// Revalidate the portable checkpoint, then check the requested segment.
    pub fn resume_from_bytes_with_guards(
        exp: &Experiment,
        bytes: &[u8],
        points: usize,
        change: MeshChange,
        guards: SegmentGuards,
        cancel: &AtomicBool,
    ) -> Result<Branch, Error> {
        let mut work = Work::new(cancel);
        work.check()?;
        if bytes.len() < MAGIC.len() + 2 * DIGEST
            || bytes.len() > MAX_CHECKPOINT_BYTES
            || !bytes.starts_with(MAGIC)
        {
            return Err(Error::new("invalid mesh checkpoint version or size"));
        }
        let (data, digest) = bytes.split_at(bytes.len() - DIGEST);
        if source_fingerprint(data).as_bytes() != digest {
            return Err(Error::new("mesh checkpoint checksum mismatch"));
        }
        let (saved, payload) = data[MAGIC.len()..].split_at(DIGEST);
        if saved != identity(exp).as_bytes() {
            return Err(Error::new(
                "mesh checkpoint source, resources, parameters, initial values or evaluator differ",
            ));
        }
        let mut r = Reader(payload);
        let parameter = exp
            .model()
            .parameters()
            .get(r.count()?)
            .ok_or_else(|| Error::new("invalid mesh checkpoint parameter"))?
            .clone();
        let kind = r.count()?;
        let method = match kind {
            0 => Method::Multiple,
            1 | 6 => Method::Collocation,
            k @ 2..=5 => Method::Redistributed(k - 1),
            _ => return Err(Error::new("invalid mesh checkpoint method")),
        };
        let segments = r.count()?;
        let shooting = ShootingOptions {
            steps: r.count()?,
            max_iterations: r.count()?,
            tolerance: r.value()?,
        };
        let ds = r.value()?;
        let period_guess = r.value()?;
        let period_scale = r.value()?;
        let length = r.value()?;
        let slope = r.value()?;
        let n = exp.initial_values().len();
        if !(2..=8).contains(&n)
            || !valid_size(method, segments, n, shooting)
            || !(0.5..=2.).contains(&(period_scale / period_guess))
            || period_scale <= 0.
            || length <= 0.
            || length > ds.abs()
            || length < ds.abs() / 128.
            || slope.abs() > 1. + 64. * f64::EPSILON
        {
            return Err(Error::new(
                "invalid mesh checkpoint dimensions, period, tangent or arclength",
            ));
        }
        let seed = r.vector(n)?;
        let normal = r.vector(n)?;
        let phase = Phase::new(exp, exp.initial_values(), period_guess, shooting, &mut work)?;
        if seed
            .iter()
            .zip(&phase.seed)
            .any(|(x, y)| x.to_bits() != y.to_bits())
            || normal
                .iter()
                .zip(&phase.normal)
                .any(|(x, y)| (x - y).abs() > 128. * f64::EPSILON)
        {
            return Err(Error::new(
                "mesh checkpoint phase disagrees with the initial experiment",
            ));
        }
        let mut edges = Vec::new();
        if kind == 6 || matches!(method, Method::Redistributed(_)) {
            edges = r.vector(segments + 1)?;
            if !super::super::collocation::valid_knots(&edges, segments) {
                return Err(Error::new("invalid mesh checkpoint time boundaries"));
            }
        }
        let coordinates = r.vector(n * segments + 2)?;
        let border = r.vector(n * segments + 2)?;
        if !r.0.is_empty() {
            return Err(Error::new("trailing data in mesh checkpoint"));
        }
        Self {
            experiment: exp.clone(),
            parameter,
            phase: Phase { seed, normal },
            method,
            settings: BranchOptions {
                shooting,
                ds,
                points,
            },
            period_guess,
            period_scale,
            edges: edges.into(),
            coordinates,
            border,
            length,
            tangent_parameter: Some(slope),
        }
        .restart(points, change, guards, &mut work)
    }
}
