use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::hybrid::{Direction, Event};
use xpplab_core::{Experiment, Model, Termination};

fn ode(source: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(source).unwrap()))
}

#[test]
fn reset_clock_matches_all_physical_crossings() {
    let model = ode("x'=1\n@ total=2.6,dt=.13\ndone");
    let e = Event {
        direction: Direction::Rising,
        guard: &|_, y| y[0] - 0.37,
        reset: &|_, _, z| z[0] = 0.,
        terminal: false,
    };
    let run = model
        .hybrid(model.model().settings(), &[e], &AtomicBool::new(false))
        .unwrap();
    assert_eq!(run.outcome.termination, Termination::Completed);
    assert_eq!(run.hits.len(), 7);
    for (i, h) in run.hits.iter().enumerate() {
        assert_eq!(h.event, 1);
        assert!((h.time - (i + 1) as f64 * 0.37).abs() < 3e-14);
        assert!((h.before[0] - 0.37).abs() < 2e-15);
        assert_eq!(h.after, [0.]);
    }
}

#[test]
fn curved_guard_direction_simultaneous_assignments_order_and_terminal_time() {
    let model = ode("x'=2*t\ny'=0\nz'=0\ninit y=1,z=2\n@ dt=.2,total=1\ndone");
    let guard = |_: f64, y: &[f64]| y[0] - 0.4;
    let noop = |_: f64, _: &[f64], _: &mut [f64]| {};
    let swap = |_: f64, b: &[f64], a: &mut [f64]| {
        a[1] = b[2];
        a[2] = b[1];
    };
    let plus = |_: f64, b: &[f64], a: &mut [f64]| a[2] = 10. * b[1] + b[2];
    let events = [
        Event {
            direction: Direction::Falling,
            guard: &guard,
            reset: &noop,
            terminal: false,
        },
        Event {
            direction: Direction::Rising,
            guard: &guard,
            reset: &swap,
            terminal: false,
        },
        Event {
            direction: Direction::Either,
            guard: &guard,
            reset: &plus,
            terminal: true,
        },
    ];
    let run = model
        .hybrid(model.model().settings(), &events, &AtomicBool::new(false))
        .unwrap();
    assert_eq!(run.outcome.termination, Termination::Event(3));
    assert_eq!(run.hits.len(), 2);
    assert_eq!(run.hits[0].event, 2);
    assert_eq!(&run.hits[0].after[1..], &[2., 1.]);
    assert_eq!(run.hits[1].event, 3);
    assert_eq!(run.hits[1].after[2], 21.);
    assert_eq!(run.hits[0].time, run.hits[1].time);
    assert!((run.outcome.solver_time - 0.4_f64.sqrt()).abs() < 2e-15);
    assert_eq!(
        run.outcome.trajectory.times.last(),
        Some(&run.outcome.solver_time)
    );
}

#[test]
fn drinking_duck_dips_agree_with_scipy_dop853_and_radau() {
    // Reuse the shipped physical equations; replace the XPPAUT source event
    // and graphical helpers with this explicit guard/reset and fixed grid.
    let original = include_str!("../../../../engine/xppaut/ode/duck.ode");
    let physical = original.split("global 1").next().unwrap();
    let model = ode(&format!(
        "{physical}\ninit mu=.25,x=1.5\n@ meth=rk4,dt=.004,total=1000,nout=1250\ndone"
    ));
    let event = Event {
        direction: Direction::Rising,
        guard: &|_, y| y[1] - 1.6,
        reset: &|_, _, a| {
            a[0] = 0.4;
            a[2] = 0.;
        },
        terminal: false,
    };
    let run = model
        .hybrid(model.model().settings(), &[event], &AtomicBool::new(false))
        .unwrap();
    assert_eq!(
        run.outcome.termination,
        Termination::Completed,
        "{:?}",
        run.outcome.message
    );
    let times: Vec<_> = run.hits.iter().map(|h| h.time).collect();
    eprintln!("drinking-duck dt=.004 crossing times {times:?}");
    assert_eq!(times.len(), 3, "{times:?}");
    for (i, (&dop, &radau)) in [93.42459691, 446.09920538, 798.77381606]
        .iter()
        .zip(&[93.42459656, 446.09920348, 798.77381107])
        .enumerate()
    {
        assert!(
            (times[i] - dop).abs() < 0.02 && (times[i] - radau).abs() < 0.02,
            "{times:?}"
        );
    }
    for hit in &run.hits {
        assert!((hit.after[1] - 1.6).abs() < 1e-12 && hit.after[0] == 0.4 && hit.after[2] == 0.);
    }
}
