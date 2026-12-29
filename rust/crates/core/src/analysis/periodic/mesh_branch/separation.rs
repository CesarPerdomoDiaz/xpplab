//! A small closure defect can also describe two traversals of a parent.
//! Compare independently corrected nodes exactly half a cycle apart.
use super::{Checkpoint, Error, Method};

/// Requested screens for one segment. Repeat these on restart. The seeded
/// collocation default still applies when guard_defect is omitted.
#[derive(Clone, Copy, Default)]
pub struct SegmentGuards {
    pub guard_defect: Option<f64>,
    /// Absolute lower bound for every opposite pair, in model state units.
    pub min_half_period_separation: Option<f64>,
}

#[derive(Clone, Copy, Debug)]
pub struct HalfPeriodCheck {
    pub parameter: f64,
    pub period: f64,
    /// Euclidean gap at the phase section, as for the doubling corrector.
    pub at_section: f64,
    pub minimum: f64,
    pub maximum: f64,
    /// Zero-based index of the first closest pair in the first half.
    pub minimum_node: usize,
    pub accepted: bool,
}

pub struct HalfPeriodGuard {
    pub target: f64,
    /// Includes a final rejected candidate, if any.
    pub checks: Vec<HalfPeriodCheck>,
}

impl HalfPeriodGuard {
    pub(super) fn validate(
        target: f64,
        method: Method,
        segments: usize,
        edges: &[f64],
    ) -> Result<(), Error> {
        if !target.is_finite() || target <= 0. {
            return Err(Error::new(
                "minimum half-period separation must be finite and positive",
            ));
        }
        // Never compare nodes at unequal phases. Tiny time offsets can
        // masquerade as a gap in a fast component. Omit knots on uniform grids.
        if segments < 2
            || !segments.is_multiple_of(2)
            || matches!(method, Method::Redistributed(_))
            || edges
                .iter()
                .enumerate()
                .any(|(i, &t)| t != i as f64 / segments as f64)
        {
            return Err(Error::new(
                "half-period separation requires an even uniform mesh without redistribution, omit knots for uniform times",
            ));
        }
        Ok(())
    }

    pub(super) fn new(start: &Checkpoint, target: f64) -> Result<Self, Error> {
        Self::validate(target, start.method, start.segments(), &start.edges)?;
        Ok(Self {
            target,
            checks: Vec::new(),
        })
    }

    pub(super) fn check(&self, start: &Checkpoint, z: &[f64]) -> Result<HalfPeriodCheck, Error> {
        // A public Branch can be edited before localize_turns is called.
        Self::validate(self.target, start.method, start.segments(), &start.edges)?;
        let n = start.phase.seed.len();
        let size = n * start.segments();
        if z.len() != size + 2 {
            return Err(Error::new("inconsistent half-period mesh dimensions"));
        }
        let (first, second) = z[..size].split_at(size / 2);
        let mut check = HalfPeriodCheck {
            parameter: z[size + 1],
            period: z[size],
            at_section: 0.,
            minimum: f64::INFINITY,
            maximum: 0.,
            minimum_node: 0,
            accepted: false,
        };
        for (i, (x, y)) in first
            .chunks_exact(n)
            .zip(second.chunks_exact(n))
            .enumerate()
        {
            let gap = x.iter().zip(y).fold(0.0_f64, |d, (a, b)| d.hypot(a - b));
            if !gap.is_finite() {
                return Err(Error::new("nonfinite half-period separation"));
            }
            if i == 0 {
                check.at_section = gap;
            }
            if gap < check.minimum {
                check.minimum = gap;
                check.minimum_node = i;
            }
            check.maximum = check.maximum.max(gap);
        }
        check.accepted = check.minimum >= self.target;
        Ok(check)
    }
}

impl HalfPeriodCheck {
    pub(super) fn refusal(&self, target: f64, segments: usize) -> String {
        format!(
            "half-period separation {:.6e} at nodes {} and {}, below the requested minimum {:e}",
            self.minimum,
            self.minimum_node,
            self.minimum_node + segments / 2,
            target
        )
    }
}
