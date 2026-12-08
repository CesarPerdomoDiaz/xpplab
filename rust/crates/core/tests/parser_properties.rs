//! Offline deterministic model generator and edit corpus for the Rust parser.
//! A failing case prints its seed or exact source for replay.
use std::sync::atomic::AtomicBool;
use std::sync::Arc;
use xpplab_core::{Experiment, Model, MAX_SOURCE_BYTES};

struct Generator(u64);

impl Generator {
    fn choose(&mut self, n: usize) -> usize {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 % n as u64) as usize
    }
}

// Each column is an independent (t, x, y, parameter) evaluation point.
const T: [f64; 4] = [-1.0, 0.0, 0.25, 2.0];
const X: [f64; 4] = [1.5, 0.0, -0.5, 3.0];
const Y: [f64; 4] = [-1.0, 0.5, 1.5, -0.25];
const P: [f64; 4] = [2.0, 1.5, 0.0, -2.0];

fn expression(rng: &mut Generator, depth: usize) -> (String, [f64; 4]) {
    if depth == 0 || rng.choose(4) == 0 {
        let (source, values) =
            [("t", T), ("x", X), ("Y", Y), ("p", P), ("0.5", [0.5; 4])][rng.choose(5)];
        return (source.into(), values);
    }
    let (a, left) = expression(rng, depth - 1);
    let (b, right) = expression(rng, depth - 1);
    let op = rng.choose(6);
    let source = match op {
        0 => format!("({a}+{b})"),
        1 => format!("({a}-{b})"),
        2 => format!("({a}*{b})"),
        3 => format!("MAX({a},{b})"),
        4 => format!("abs({a})"),
        _ => format!("(-({a}))"),
    };
    let oracle = std::array::from_fn(|i| match op {
        0 => left[i] + right[i],
        1 => left[i] - right[i],
        2 => left[i] * right[i],
        3 => left[i].max(right[i]),
        4 => left[i].abs(),
        _ => -left[i],
    });
    (source, oracle)
}

#[test]
fn generated_models_preserve_order_bindings_and_expression_values() {
    for seed in 1..=512 {
        let mut rng = Generator(seed);
        let (expr, expected) = expression(&mut rng, 4);
        let reversed = rng.choose(2) == 0;
        let eqs = if reversed {
            format!("dy/dt=x-y\nX'={expr}")
        } else {
            format!("dx/dt={expr}\nY'=x-y")
        };
        let mut source = format!("# Δοκιμή 🧮\ninit y=3,x=2\n{eqs}\npar P=1\ndone");
        if rng.choose(2) == 0 {
            source = source.replace('\n', "\r\n").to_ascii_uppercase();
        }
        let model = Model::parse(&source).unwrap_or_else(|e| panic!("seed {seed}: {e}\n{source}"));
        let mut exp = Experiment::new(Arc::new(model));
        assert_eq!(
            exp.initial_values(),
            if reversed { [3.0, 2.0] } else { [2.0, 3.0] }
        );
        for i in 0..T.len() {
            exp.set_parameter("P", P[i]).unwrap();
            let state = if reversed { [Y[i], X[i]] } else { [X[i], Y[i]] };
            let other = X[i] - Y[i];
            let oracle = if reversed {
                [other, expected[i]]
            } else {
                [expected[i], other]
            };
            // Dyadic inputs and the small expression depth make the arithmetic
            // exactly representable. Independent values never use the parser.
            assert_eq!(
                exp.rhs(T[i], &state).unwrap(),
                oracle,
                "seed {seed}, point {i}\n{source}"
            );
        }
    }
}

fn exercise(source: &str) -> bool {
    match Model::parse(source) {
        Ok(model) => {
            let width = model.states().len();
            assert!(width > 0);
            assert_eq!(model.initial_values().len(), width);
            assert_eq!(model.parameter_values().len(), model.parameters().len());
            let exp = Experiment::new(Arc::new(model));
            let first = exp.rhs(0.0, exp.initial_values());
            assert_eq!(first, exp.rhs(0.0, exp.initial_values()), "{source:?}");
            match first {
                Ok(values) => {
                    assert_eq!(values.len(), width);
                    assert!(values.iter().all(|v| v.is_finite()));
                }
                Err(error) => assert!(!error.message.is_empty()),
            }
            match exp.integrate(0.125, 1, &AtomicBool::new(false)) {
                Ok(tr) => {
                    assert_eq!(tr.values.len(), 2 * width);
                    assert_eq!(tr.times.len(), 2);
                    assert_eq!(tr.rhs_evaluations, 4);
                    assert!(tr.values.iter().all(|v| v.is_finite()));
                }
                Err(error) => assert!(!error.message.is_empty()),
            }
            true
        }
        Err(error) => {
            assert_eq!(error, Model::parse(source).unwrap_err(), "{source:?}");
            assert!(!error.message.is_empty());
            if let Some(line) = error.line {
                assert!((1..=source.lines().count()).contains(&line), "{source:?}");
            }
            false
        }
    }
}

#[test]
fn bounded_source_edits_and_character_truncations_are_replayable() {
    let corpus = [
        "# phase θ 🚲\nx'=k*(x-y)\ndy/dt=x*y\npar k=.25\ninit x=2,y=-.5\ndone\n",
        "pAr R=0.5\r\nX'=R*X*(1-X/3)\r\nX(0)=1\r\nD\r\n",
        "y'=max(abs(t),min(2,x))\nx'=y^2\n@ t0=1,dt=.125,total=4\ndone",
    ];
    let edits = [
        "", " ", "\t", "λ", "\0", "💡", "\r\n", "(", ")", "4", "#", "done", "@", "'", "1e", "x",
        ",", "**",
    ];
    let mut rng = Generator(0x9e37_79b9_7f4a_7c15);
    let mut accepted = 0;
    let mut rejected = 0;
    for original in corpus {
        let mut count = |candidate: &str| {
            if exercise(candidate) {
                accepted += 1;
            } else {
                rejected += 1;
            }
        };
        let boundaries: Vec<_> = original
            .char_indices()
            .map(|(i, _)| i)
            .chain([original.len()])
            .collect();
        for end in &boundaries {
            count(&original[..*end]);
        }
        for _ in 0..768 {
            let start = rng.choose(boundaries.len());
            let delete = rng.choose(4).min(boundaries.len() - 1 - start);
            let mut candidate = original.to_owned();
            candidate.replace_range(
                boundaries[start]..boundaries[start + delete],
                edits[rng.choose(edits.len())],
            );
            count(&candidate);
        }
    }
    assert!(
        accepted > 50 && rejected > 500,
        "accepted={accepted}, rejected={rejected}"
    );
}

#[test]
fn unsupported_statements_and_oversized_sources_fail_closed() {
    for statement in [
        "wiener r,r",
        "aux q=unknown",
        "x(t+2)=x",
        "global 2 x-1 {x=0}",
        "y'=λ",
        "x(0)=∞",
        "@ meth=cvode",
    ] {
        for (prefix, expected_line) in [("", 1), ("# 🧮\n", 2), ("\n\n", 3)] {
            let source = format!("{prefix}{statement}\nx'=1\ndone");
            let err = Model::parse(&source).unwrap_err();
            assert_eq!(err.line, Some(expected_line), "{source:?}");
        }
    }
    // Isolate total-size handling from the per-line limit.
    let mut at_limit = "x'=0\ndone\n".to_owned();
    while at_limit.len() + 2 <= MAX_SOURCE_BYTES {
        at_limit.push_str("#\n");
    }
    if at_limit.len() < MAX_SOURCE_BYTES {
        at_limit.push('#');
    }
    assert_eq!(at_limit.len(), MAX_SOURCE_BYTES);
    assert!(exercise(&at_limit));
    at_limit.push(' ');
    assert!(Model::parse(&at_limit).is_err());
}
