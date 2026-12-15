//! Bounded crossing search on the accepted Dopri5 extension. A quadratic
//! extremum proposes an extra guard evaluation inside same-sign panels.
use super::Stages;
use crate::hybrid::{crosses, Event, Hit};
use crate::Error;
use std::sync::atomic::{AtomicBool, Ordering};

fn guard(event: &Event<'_>, time: f64, state: &[f64]) -> Result<f64, Error> {
    let value = (event.guard)(time, state);
    if value.is_finite() {
        Ok(value)
    } else {
        Err(Error::new(
            "nonfinite adaptive event guard or source evaluation budget exhausted",
        ))
    }
}

impl Stages {
    pub(super) fn dense_state<'a>(
        &'a mut self,
        y: &'a [f64],
        t: f64,
        end: f64,
        at: f64,
    ) -> &'a [f64] {
        if at == t {
            return y;
        }
        if at == end {
            return &self.next;
        }
        self.dopri_interpolate(y, end - t, (at - t) / (end - t));
        &self.temp
    }

    pub(super) fn first_crossing(
        &mut self,
        events: &[Event<'_>],
        t: f64,
        end: f64,
        y: &[f64],
        cancel: &AtomicBool,
    ) -> Result<Option<(f64, u64)>, Error> {
        let mut left = t;
        let mut before = [0.; 64];
        let mut after = [0.; 64];
        for (i, event) in events.iter().enumerate() {
            before[i] = guard(event, t, y)?;
        }
        for panel in 1..=8 {
            let right = if panel == 8 {
                end
            } else {
                t + (end - t) * (panel as f64 / 8.)
            };
            if right == left {
                continue;
            }
            if cancel.load(Ordering::Acquire) {
                return Err(Error::new("adaptive event search cancelled"));
            }
            let state = self.dense_state(y, t, end, right);
            for (i, event) in events.iter().enumerate() {
                after[i] = guard(event, right, state)?;
            }
            let mut roots = [f64::INFINITY; 64];
            let mut earliest = f64::INFINITY;
            for (i, event) in events.iter().enumerate() {
                let (mut lo, mut hi, start_value, end_value) =
                    if crosses(event.direction, before[i], after[i]) {
                        (left, right, before[i], after[i])
                    } else if before[i] != 0.
                        && after[i] != 0.
                        && before[i].is_sign_positive() == after[i].is_sign_positive()
                    {
                        let mid = left + 0.5 * (right - left);
                        if mid == left || mid == right {
                            continue;
                        }
                        let middle = guard(event, mid, self.dense_state(y, t, end, mid))?;
                        let opposite = |v: f64| {
                            v != 0. && v.is_sign_positive() != before[i].is_sign_positive()
                        };
                        let (at, value) = if opposite(middle) {
                            (mid, middle)
                        } else {
                            let scale = before[i].abs().max(after[i].abs()).max(middle.abs());
                            let (a, b, c) = (before[i] / scale, middle / scale, after[i] / scale);
                            let curvature = a - 2. * b + c;
                            if curvature == 0. {
                                continue;
                            }
                            let offset = 0.25 * (a - c) / curvature;
                            // An interior vertex must predict a change of side. Confirm
                            // it with the original guard before accepting any bracket.
                            if offset.abs() >= 0.5 || !opposite(b + 0.5 * (c - a) * offset) {
                                continue;
                            }
                            let at = mid + offset * (right - left);
                            let v = guard(event, at, self.dense_state(y, t, end, at))?;
                            if !opposite(v) {
                                continue;
                            }
                            (at, v)
                        };
                        if crosses(event.direction, before[i], value) {
                            (left, at, before[i], value)
                        } else {
                            (at, right, value, after[i])
                        }
                    } else {
                        continue;
                    };
                if end_value != 0. {
                    for _ in 0..64 {
                        let mid = lo + (hi - lo) * 0.5;
                        if mid == lo || mid == hi {
                            break;
                        }
                        let value = guard(event, mid, self.dense_state(y, t, end, mid))?;
                        if crosses(event.direction, start_value, value) {
                            hi = mid;
                        } else {
                            lo = mid;
                        }
                    }
                }
                if hi <= t {
                    return Err(Error::new("adaptive event time cannot advance"));
                }
                roots[i] = hi;
                earliest = earliest.min(hi);
            }
            if earliest.is_finite() {
                let tolerance = 8. * f64::EPSILON * earliest.abs().max(1.);
                let mut pending = 0u64;
                for (i, root) in roots[..events.len()].iter().enumerate() {
                    if root - earliest <= tolerance {
                        pending |= 1u64 << i;
                    }
                }
                return Ok(Some((earliest, pending)));
            }
            before = after;
            left = right;
        }
        Ok(None)
    }
}

pub(super) fn apply(
    events: &[Event<'_>],
    mut pending: u64,
    time: f64,
    y: &mut Vec<f64>,
    hits: &mut Vec<Hit>,
) -> Result<Option<usize>, Error> {
    let mut fired = 0u64;
    let mut terminal = None;
    while pending != 0 {
        let i = pending.trailing_zeros() as usize;
        let bit = 1u64 << i;
        pending &= !bit;
        if fired & bit != 0 {
            return Err(Error::new(
                "unresolved reset-induced event cycle at one time",
            ));
        }
        fired |= bit;
        if hits.len() >= 4096.min(4_000_000 / (2 * y.len())) {
            return Err(Error::new("adaptive hybrid event storage limit exceeded"));
        }
        let mut after = y.clone();
        (events[i].reset)(time, y, &mut after);
        if after.iter().any(|v| !v.is_finite()) {
            return Err(Error::new("nonfinite adaptive event reset"));
        }
        // A state reset may take a different directed guard through its surface.
        // The guard performing the reset never fires itself at this same instant.
        for (j, e) in events.iter().enumerate() {
            if j != i && crosses(e.direction, guard(e, time, y)?, guard(e, time, &after)?) {
                pending |= 1u64 << j;
            }
        }
        let before = std::mem::replace(y, after);
        hits.push(Hit {
            event: i + 1,
            time,
            before,
            after: y.clone(),
        });
        if events[i].terminal && terminal.is_none() {
            terminal = Some(i + 1);
        }
    }
    Ok(terminal)
}
