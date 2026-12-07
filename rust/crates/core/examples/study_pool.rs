//! Measure persistent versus freshly started worker threads with the same model,
//! channels, ordered jobs and calculations. Run with a release build.
use std::error::Error;
use std::sync::{atomic::AtomicBool, mpsc, Arc};
use std::thread;
use std::time::Instant;
use xpplab_core::{Experiment, Model};

fn batches(
    model: &Arc<Model>,
    jobs: usize,
    steps: usize,
    count: usize,
) -> Result<u64, Box<dyn Error>> {
    thread::scope(|scope| {
        let (result, receive) = mpsc::channel();
        let mut senders = Vec::new();
        for index in 0..jobs {
            let (send, commands) = mpsc::sync_channel::<()>(0);
            let result = result.clone();
            let definition = Arc::clone(model);
            scope.spawn(move || {
                while commands.recv().is_ok() {
                    let mut e = Experiment::new(Arc::clone(&definition));
                    let value = e
                        .set_initial("x", 0.125 + (index as f64) / 16.)
                        .and_then(|_| e.integrate(1. / 128., steps, &AtomicBool::new(false)))
                        .map(|r| r.values.last().unwrap().to_bits());
                    if result.send((index, value)).is_err() {
                        break;
                    }
                }
            });
            senders.push(send);
        }
        drop(result);
        let mut digest = 0u64;
        for _ in 0..count {
            for s in &senders {
                s.send(())?;
            }
            let mut cells = vec![0; jobs];
            for _ in 0..jobs {
                let (index, value) = receive.recv()?;
                cells[index] = value?;
            }
            digest = digest.wrapping_add(
                cells
                    .into_iter()
                    .fold(0u64, |acc, x| acc.rotate_left(7) ^ x),
            );
        }
        Ok(digest)
    })
}

fn main() -> Result<(), Box<dyn Error>> {
    let model = Arc::new(Model::parse("x'=x-x^3\ninit x=.5\ndone\n")?);
    let jobs = 4;
    let count = 40;
    println!("steps,workers,batches,repeat,fresh_ms,persistent_ms,digest");
    for steps in [8, 2048] {
        for repeat in 0..8 {
            let fresh = || -> Result<u64, Box<dyn Error>> {
                let mut sum = 0u64;
                for _ in 0..count {
                    sum = sum.wrapping_add(batches(&model, jobs, steps, 1)?);
                }
                Ok(sum)
            };
            let persistent = || batches(&model, jobs, steps, count);
            let time=|action:&dyn Fn()->Result<u64,Box<dyn Error>>|->Result<(u64,f64),Box<dyn Error>>{
                let start=Instant::now();
                Ok((action()?,1000.*start.elapsed().as_secs_f64()))
            };
            let (f, p) = if repeat % 2 == 0 {
                (time(&fresh)?, time(&persistent)?)
            } else {
                let p = time(&persistent)?;
                (time(&fresh)?, p)
            };
            if f.0 != p.0 {
                return Err("pool results differ".into());
            }
            if repeat != 0 {
                println!(
                    "{steps},{jobs},{count},{repeat},{:.6},{:.6},{:016x}",
                    f.1, p.1, f.0
                );
            }
        }
    }
    Ok(())
}
