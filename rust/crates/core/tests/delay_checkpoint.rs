use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{delay::DelaySession, Experiment, Model, Termination};

static GO: AtomicBool = AtomicBool::new(false);
const MULTI:&str="par lag=.4375\nx'=.5*delay(x,lag)+.25*delay(x,0.75)\nx(0)=0\ninit x=1\naux past=delay(x,lag)\n@ delay=1,ddehist=1,dt=.03125,total=4,bound=1e6\ndone";

fn experiment(s: &str) -> Experiment {
    Experiment::new(Arc::new(Model::parse(s).unwrap()))
}

#[test]
fn every_resumed_stage_and_observation_matches_the_regular_source_run() {
    for mode in ["0", "1"] {
        let text = MULTI.replace("ddehist=1", &format!("ddehist={mode}"));
        let exp = experiment(&text);
        for dt in [0.03125, 0.07] {
            let mut s = exp.model().settings();
            s.dt = dt;
            let grid = exp.run_steps(s, 128, &GO).unwrap();
            assert_eq!(grid.termination, Termination::Completed);
            let mut serial = DelaySession::new(&exp, s).unwrap();
            for index in 0..=128 {
                assert_eq!(
                    serial.time().to_bits(),
                    grid.trajectory.times[index].to_bits()
                );
                assert_eq!(
                    serial.state()[0].to_bits(),
                    grid.trajectory.values[index].to_bits()
                );
                assert_eq!(
                    serial.auxiliaries()[0].to_bits(),
                    grid.trajectory.auxiliary_values[index].to_bits()
                );
                if [0, 1, 6, 14, 24, 51, 127].contains(&index) {
                    let binary = serial.checkpoint();
                    serial = DelaySession::restore(&experiment(&text), s, &binary).unwrap();
                    assert_eq!(binary, serial.checkpoint());
                }
                if index < 128 {
                    assert_eq!(
                        serial.advance(1, &GO).unwrap().termination,
                        Termination::Completed
                    );
                }
            }
        }
    }
}

#[test]
fn source_inputs_resources_clock_and_binary_integrity_are_required() {
    let exp = experiment(MULTI);
    let s = exp.model().settings();
    let mut session = DelaySession::new(&exp, s).unwrap();
    session.advance(17, &GO).unwrap();
    let bytes = session.checkpoint();
    let mut other = exp.clone();
    other.set_parameter("lag", 0.5).unwrap();
    assert!(DelaySession::restore(&other, s, &bytes).is_err());
    other = exp.clone();
    other.set_initial("x", 0.75).unwrap();
    assert!(DelaySession::restore(&other, s, &bytes).is_err());
    assert!(DelaySession::restore(
        &experiment(&MULTI.replace(".25*delay", ".26*delay")),
        s,
        &bytes
    )
    .is_err());
    let mut retimed = s;
    retimed.dt *= 2.;
    assert!(DelaySession::restore(&exp, retimed, &bytes).is_err());
    let mut corrupt = bytes.clone();
    corrupt[90] ^= 1;
    assert!(DelaySession::restore(&exp, s, &corrupt).is_err());
    assert!(DelaySession::restore(&exp, s, &bytes[1..]).is_err());
    let text = MULTI.replace("par lag=.4375", "#include rates.inc");
    let with = |v: &str| {
        Experiment::new(Arc::new(
            Model::parse_with_resources(&text, &[("rates.inc".into(), v.into())]).unwrap(),
        ))
    };
    let exp1 = with("par lag=.4375");
    let exp2 = with("par lag=.4375000");
    let data = DelaySession::new(&exp1, s).unwrap().checkpoint();
    assert!(DelaySession::restore(&exp2, s, &data).is_err());
    assert!(DelaySession::restore(&exp, s, &data).is_err());
}

#[test]
fn failed_observations_and_cancel_leave_a_reusable_accepted_history() {
    let source = MULTI.replace("aux past=delay(x,lag)", "aux past=sqrt(.2-t)+delay(x,lag)");
    let exp = experiment(&source);
    let s = exp.model().settings();
    let mut run = DelaySession::new(&exp, s).unwrap();
    run.advance(6, &GO).unwrap();
    let prefix = run.checkpoint();
    let stopped = AtomicBool::new(true);
    assert_eq!(
        run.advance(9, &stopped).unwrap().termination,
        Termination::Cancelled
    );
    assert_eq!(run.checkpoint(), prefix);
    assert_eq!(
        run.advance(5, &GO).unwrap().termination,
        Termination::NumericalFailure
    );
    assert_eq!(run.checkpoint(), prefix);
    assert_eq!(run.total_steps(), 6);
    assert!(run.advance(1_000_001, &GO).is_err());
    let mut replay = DelaySession::restore(&exp, s, &prefix).unwrap();
    assert_eq!(
        replay.advance(1, &GO).unwrap().termination,
        Termination::NumericalFailure
    );
    assert_eq!(replay.checkpoint(), prefix);
}
