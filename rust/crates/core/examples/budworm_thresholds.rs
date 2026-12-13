//! Locate the outbreak threshold and check how many positive states survive
//! on either side of the folds. Pass --time to measure repeated searches.
use std::{error::Error, hint::black_box, sync::Arc, time::Instant};
use xpplab_core::{analysis::field::scalar_nullcline, Experiment, Model};

const MODEL: &str = include_str!("../../../../examples/classics/budworm.ode");
const TOL: f64 = 1e-10;

fn main() -> Result<(), Box<dyn Error>> {
    let mut exp = Experiment::new(Arc::new(Model::parse(MODEL)?));
    let search = |exp: &Experiment| scalar_nullcline(exp, 0., [0., 10.], 32, TOL);
    for (r, count) in [(0.35, 1), (0.6, 1), (0.5, 3)] {
        exp.set_parameter("r", r)?;
        let roots = search(&exp)?;
        assert_eq!(roots.len(), count + 1);
        assert_eq!(roots[0], 0.);
        for &u in &roots[1..] {
            assert!(u > 0. && exp.rhs(0., &[u])?[0].abs() <= TOL);
        }
        println!("r={r}, positive densities {:?}", &roots[1..]);
        if count == 3 {
            let expected = [4. - 11_f64.sqrt(), 2., 4. + 11_f64.sqrt()];
            for (&u, reference) in roots[1..].iter().zip(expected) {
                assert!((u - reference).abs() <= TOL * reference.max(1.));
            }
        }
    }

    if std::env::args().skip(1).any(|s| s == "--time") {
        // Model parsing and the preceding correctness checks are outside the timer.
        let mut times = [0.; 7];
        for ms in &mut times {
            let start = Instant::now();
            for _ in 0..1000 {
                black_box(search(black_box(&exp))?);
            }
            *ms = start.elapsed().as_secs_f64() * 1000.;
        }
        println!("Milliseconds for 1000 searches at r=0.5: {times:?}");
        times.sort_by(f64::total_cmp);
        println!("Median {:.3} microseconds per search", times[3]);
    }
    Ok(())
}
