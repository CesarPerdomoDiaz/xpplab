//! Direct stochastic events with an independently owned XPPAUT-compatible uniform stream.
//! Model code supplies nonnegative propensities for the current population before each draw.
use crate::Error;

/// Park–Miller generator with XPPAUT's 32-entry shuffle (markov.c).
/// Positive seeds in [1, 2147483646] give a portable reproducible seed domain.
#[derive(Clone, Debug)]
pub struct RandomStream {
    state: u64,
    table: [u64; 32],
    previous: u64,
}

impl RandomStream {
    pub fn new(seed: u32) -> Result<Self, Error> {
        if !(1..2147483647).contains(&seed) {
            return Err(Error::new("seed must be between 1 and 2147483646"));
        }
        let mut r = Self {
            state: u64::from(seed),
            table: [0; 32],
            previous: 0,
        };
        for i in (0..40).rev() {
            r.advance();
            if i < 32 {
                r.table[i] = r.state;
            }
        }
        r.previous = r.table[0];
        Ok(r)
    }
    fn advance(&mut self) {
        self.state = (self.state * 16807) % 2147483647;
    }
    pub fn uniform(&mut self) -> f64 {
        self.advance();
        let k = (self.previous / 67108864) as usize;
        self.previous = std::mem::replace(&mut self.table[k], self.state);
        (self.previous as f64 * (1.0 / 2147483647.0)).min(1.0 - 1.2e-12)
    }
}

#[derive(Debug, Clone)]
pub struct DirectEvents {
    rng: RandomStream,
    time: f64,
    counts: Vec<u64>,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Firing {
    pub time: f64,
    pub increment: f64,
    /// Zero-based index of the fired channel. None denotes initial observation or absorption.
    pub channel: Option<usize>,
}

impl DirectEvents {
    pub fn new(seed: u32, channels: usize) -> Result<Self, Error> {
        if !(1..=256).contains(&channels) {
            return Err(Error::new(
                "direct method accepts 1 to 256 reaction channels",
            ));
        }
        Ok(Self {
            rng: RandomStream::new(seed)?,
            time: 0.0,
            counts: vec![0; channels],
        })
    }
    pub fn initial_observation(&self) -> Firing {
        Firing {
            time: 0.0,
            increment: 0.0,
            channel: None,
        }
    }
    pub fn counts(&self) -> &[u64] {
        &self.counts
    }
    pub fn time(&self) -> f64 {
        self.time
    }
    pub fn next_event(&mut self, rates: &[f64]) -> Result<Firing, Error> {
        if rates.len() != self.counts.len() || rates.iter().any(|r| !r.is_finite() || *r < 0.0) {
            return Err(Error::new(
                "provide one finite nonnegative propensity per channel",
            ));
        }
        let total: f64 = rates.iter().sum();
        if !total.is_finite() {
            return Err(Error::new("total propensity overflow"));
        }
        if total == 0.0 {
            return Ok(Firing {
                time: self.time,
                increment: 0.0,
                channel: None,
            });
        }
        // Stage draws until the event time, selected channel and count all validate.
        let mut rng = self.rng.clone();
        let increment = -rng.uniform().ln() / total;
        let time = self.time + increment;
        if !time.is_finite() || time <= self.time {
            return Err(Error::new("event clock cannot advance"));
        }
        let threshold = total * rng.uniform();
        let mut sum = 0.0;
        let channel = rates
            .iter()
            .position(|v| {
                sum += v;
                threshold < sum
            })
            .ok_or_else(|| {
                Error::new("reaction selection fell outside the representable cumulative rates")
            })?;
        let count = self.counts[channel]
            .checked_add(1)
            .ok_or_else(|| Error::new("reaction count overflow"))?;
        self.rng = rng;
        self.time = time;
        self.counts[channel] = count;
        Ok(Firing {
            time,
            increment,
            channel: Some(channel),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn refused_and_absorbing_steps_preserve_the_exact_shuffle_state() {
        let mut events = DirectEvents::new(17, 2).unwrap();
        let mut expected = events.rng.clone();
        let snapshot = |s: &RandomStream| (s.state, s.previous, s.table);
        assert!(events.next_event(&[-1.0, 0.0]).is_err());
        // A valid but very small rate overflows the waiting time after the
        // staged draw. A retry must still begin with the original stream.
        assert!(events.next_event(&[f64::from_bits(1), 0.0]).is_err());
        assert_eq!(
            events.next_event(&[0.0, 0.0]).unwrap(),
            events.initial_observation()
        );
        assert_eq!(snapshot(&events.rng), snapshot(&expected));
        assert_eq!(events.counts(), [0, 0]);

        assert_eq!(events.next_event(&[2.0, 0.0]).unwrap().channel, Some(0));
        expected.uniform();
        expected.uniform();
        assert_eq!(snapshot(&events.rng), snapshot(&expected));
        assert_eq!(events.counts(), [1, 0]);
    }
}
