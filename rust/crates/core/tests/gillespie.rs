use xpplab_core::gillespie::DirectEvents;

fn trial(seed: u32) -> (u64, u64, u64) {
    let mut run = DirectEvents::new(seed, 2).unwrap();
    let mut elapsed = None;
    for _ in 0..128 {
        let v = run.next_event(&[1., 3.]).unwrap();
        elapsed.get_or_insert(v.increment);
    }
    (run.counts()[0], run.counts()[1], elapsed.unwrap().to_bits())
}

#[test]
fn scheduling_does_not_change_seeded_ensembles_and_channels_follow_their_rates() {
    let serial: Vec<_> = (1..=512).map(trial).collect();
    let parallel = std::thread::scope(|s| {
        let handles: Vec<_> = (0..4)
            .map(|k| s.spawn(move || (1 + 128 * k..=128 + 128 * k).map(trial).collect::<Vec<_>>()))
            .collect();
        handles
            .into_iter()
            .flat_map(|h| h.join().unwrap())
            .collect::<Vec<_>>()
    });
    assert_eq!(serial, parallel);
    let first = serial.iter().map(|p| p.0).sum::<u64>() as f64 / (512. * 128.);
    assert!((first - 0.25).abs() < 0.009);
    let wait = serial.iter().map(|p| f64::from_bits(p.2)).sum::<f64>() / 512.;
    assert!((wait - 0.25).abs() < 0.045);
}

#[test]
fn absorption_initial_conditions_and_retry_do_not_consume_draws() {
    let mut a = DirectEvents::new(17, 2).unwrap();
    let mut b = a.clone();
    assert_eq!(a.initial_observation().increment, 0.0);
    assert_eq!(a.counts(), [0, 0]);
    assert!(a.next_event(&[-1., 2.]).is_err());
    assert!(a.next_event(&[f64::NAN, 0.]).is_err());
    assert_eq!(a.next_event(&[0., 0.]).unwrap(), a.initial_observation());
    let first = a.next_event(&[2., 0.]).unwrap();
    assert_eq!(first, b.next_event(&[2., 0.]).unwrap());
    assert_eq!(first.channel, Some(0));
    let absorbed = a.next_event(&[0., 0.]).unwrap();
    assert_eq!(absorbed.time, first.time);
    assert_eq!(absorbed.increment, 0.);
    assert_eq!(absorbed.channel, None);
    assert_eq!(a.counts(), [1, 0]);
}
