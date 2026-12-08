//! Reproduce the constant-rate and one-molecule controls in python/tests/test_gillespie.py.
use std::error::Error;
use xpplab_core::gillespie::DirectEvents;

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 3 {
        return Err("expected constant|absorption, seed and iteration count".into());
    }
    let seed = args[1].parse()?;
    let steps = args[2].parse::<usize>()?;
    if steps > 1_000_000 {
        return Err("iteration limit exceeded".into());
    }
    let mut exp = DirectEvents::new(seed, 2)?;
    let mut event = exp.initial_observation();
    println!("iteration,event_time,increment,channel_1,channel_2,rate_1,rate_2");
    for i in 0..=steps {
        let rates = match args[0].as_str() {
            "constant" => [1., 3.],
            "absorption" => [if exp.counts()[0] == 0 { 2. } else { 0. }, 0.],
            _ => return Err("unknown control".into()),
        };
        println!(
            "{i},{},{},{},{},{},{}",
            event.time,
            event.increment,
            u8::from(event.channel == Some(0)),
            u8::from(event.channel == Some(1)),
            rates[0],
            rates[1]
        );
        if i < steps {
            event = exp.next_event(&rates)?;
        }
    }
    Ok(())
}
