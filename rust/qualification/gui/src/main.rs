mod model_app;
mod science;
use eframe::egui;
use egui_plot::{Line, Plot, PlotPoints};
use std::io::{BufRead, BufReader, Write};
use std::{env, fs, time::Instant};

fn read_trajectory(path: &str) -> Result<Vec<[f64; 3]>, String> {
    let file = fs::File::open(path).map_err(|e| e.to_string())?;
    if file.metadata().map_err(|e| e.to_string())?.len() > 8 * 1024 * 1024 {
        return Err("CSV exceeds 8 MiB".to_owned());
    }
    let mut lines = BufReader::new(file).lines();
    if lines
        .next()
        .transpose()
        .map_err(|e| e.to_string())?
        .as_deref()
        != Some("T,X,V")
    {
        return Err("expected a desktop oscillator CSV with columns T,X,V".to_owned());
    }
    let mut rows = Vec::new();
    for line in lines {
        let line = line.map_err(|e| e.to_string())?;
        let mut fields = line.split(',');
        let mut row = [0.0; 3];
        for value in &mut row {
            *value = fields
                .next()
                .and_then(|v| v.parse::<f64>().ok())
                .filter(|v| v.is_finite())
                .ok_or("invalid trajectory value")?;
        }
        if fields.next().is_some() || rows.len() == 100_001 {
            return Err("unexpected trajectory shape".to_owned());
        }
        rows.push(row);
    }
    if rows.len() < 2 {
        return Err("expected at least two observations".to_owned());
    }
    Ok(rows)
}

struct Plotter {
    rows: Vec<[f64; 3]>,
    time_axis: usize,
    started: Instant,
    frames: u32,
    check: bool,
    switched: bool,
    image_path: Option<String>,
}

impl eframe::App for Plotter {
    fn raw_input_hook(&mut self, _ctx: &egui::Context, input: &mut egui::RawInput) {
        if self.check && self.frames == 2 && !self.switched {
            input.events.push(egui::Event::Key {
                key: egui::Key::Space,
                physical_key: None,
                pressed: true,
                repeat: false,
                modifiers: egui::Modifiers::NONE,
            });
        }
    }

    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.frames += 1;
        if ctx.input(|i| i.key_pressed(egui::Key::Space)) {
            self.time_axis = 3 - self.time_axis;
            self.switched = true;
        }
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading("Oscillator trajectory");
            ui.horizontal(|ui| {
                ui.label("Time-series column (Space)");
                ui.selectable_value(&mut self.time_axis, 1, "X");
                ui.selectable_value(&mut self.time_axis, 2, "V");
            });
            let component = if self.time_axis == 1 { "X" } else { "V" };
            for (id, x, y, x_axis, y_axis) in [
                ("series", 0, self.time_axis, "T", component),
                ("phase", 1, 2, "X", "V"),
            ] {
                Plot::new(id)
                    .height(230.0)
                    .x_axis_label(x_axis)
                    .y_axis_label(y_axis)
                    .show(ui, |plot| {
                        let points: PlotPoints = self.rows.iter().map(|r| [r[x], r[y]]).collect();
                        plot.line(Line::new(y_axis, points));
                    });
            }
        });
        if self.frames == 1 {
            println!(
                "first_update_ms={:.3} rows={}",
                self.started.elapsed().as_secs_f64() * 1000.0,
                self.rows.len()
            );
        }
        if self.check && self.frames >= 10 {
            assert!(
                self.switched && self.time_axis == 2,
                "Space did not select V"
            );
            if self.frames == 10 {
                ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default()));
            }
            let image = ctx.input(|i| {
                i.events.iter().find_map(|e| match e {
                    egui::Event::Screenshot { image, .. } => Some(image.clone()),
                    _ => None,
                })
            });
            if let Some(image) = image {
                let [width, height] = image.size;
                let different = image
                    .pixels
                    .iter()
                    .filter(|p| **p != image.pixels[0])
                    .count();
                assert!(different > 1000, "window capture lacks plotted content");
                if let Some(path) = &self.image_path {
                    let mut out =
                        std::io::BufWriter::new(fs::File::create(path).expect("create PPM"));
                    write!(out, "P6\n{width} {height}\n255\n").expect("write PPM header");
                    for pixel in &image.pixels {
                        out.write_all(&pixel.to_array()[..3])
                            .expect("write PPM pixel");
                    }
                    out.flush().expect("finish PPM");
                }
                println!(
                    "frames={} key=Space series=T,V phase=X,V pixels={}x{} non_background={}",
                    self.frames, width, height, different
                );
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
            assert!(self.frames < 200, "renderer failed to capture its frame");
        }
        if self.check {
            ctx.request_repaint();
        }
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let started = Instant::now();
    let mut args = env::args().skip(1);
    let first = std::env::args().nth(1);
    if first.is_none() || first.as_deref() == Some("--check-startup") {
        let path = std::env::current_exe()?.with_file_name("limit-cycle.ode");
        let mut launch = vec![path.to_string_lossy().into_owned()];
        if first.is_some() {
            args.next();
            launch.push("--check-analysis".into());
            launch.push(
                args.next()
                    .ok_or("provide an output directory for the startup check")?,
            );
        }
        return model_app::launch(launch.into_iter(), started);
    }
    if first.as_deref().is_some_and(|p| {
        std::path::Path::new(p)
            .extension()
            .is_some_and(|v| v.eq_ignore_ascii_case("ode"))
    }) {
        return model_app::launch(args, started);
    }
    if first.as_deref() == Some("--model") {
        args.next();
        return model_app::launch(args, started);
    }
    let path = args
        .next()
        .ok_or("usage: xpplab-plot-prototype CSV [--check [capture.ppm]]")?;
    let check = match args.next().as_deref() {
        None => false,
        Some("--check") => true,
        Some(_) => return Err("unknown option".into()),
    };
    let image_path = args.next();
    if args.next().is_some() {
        return Err("unexpected arguments".into());
    }
    let rows = read_trajectory(&path)?;
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([680.0, 620.0]),
        ..Default::default()
    };
    eframe::run_native(
        "XPP Lab • Rust plotting prototype",
        options,
        Box::new(move |_| {
            Ok(Box::new(Plotter {
                rows,
                time_axis: 1,
                started,
                frames: 0,
                check,
                switched: false,
                image_path,
            }))
        }),
    )?;
    Ok(())
}
