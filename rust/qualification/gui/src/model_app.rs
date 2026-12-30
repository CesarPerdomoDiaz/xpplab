use eframe::egui;
use egui_plot::{Line, Plot, PlotBounds, PlotPoints};
use std::fs::{self, File};
use std::io::{BufWriter, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};
use std::thread::JoinHandle;
use std::time::Instant;
use xpplab_core::{
    source_fingerprint, AdaptiveOptions, Experiment, Method, Model, RunOutcome, Termination,
};

struct Job {
    thread: JoinHandle<Result<RunOutcome, String>>,
    cancel: Arc<AtomicBool>,
    started: Instant,
}

mod tabs;
struct Lab {
    view_id: u64,
    saved_revision: u64,
    path: String,
    fingerprint: String,
    document: xpplab_core::source::SourceDocument,
    compiled_revision: u64,
    draft_path: String,
    edit_name: String,
    edit_value: String,
    edit_kind: usize,
    model: Arc<Model>,
    pars: Vec<f64>,
    initial: Vec<f64>,
    names: Vec<String>,
    method: String,
    dt: f64,
    total: f64,
    job: Option<Job>,
    result: Option<RunOutcome>,
    science: crate::science::Science,
    analysis_view: bool,
    check_analysis: bool,
    registers: bool,
    status: String,
    output: String,
    script: String,
    y: usize,
    phase_x: usize,
    zoom: bool,
    check: Option<PathBuf>,
    check_editor: bool,
    trials: usize,
    durations: Vec<f64>,
}

fn load(path: &Path) -> Result<Lab, String> {
    let path = path.canonicalize().map_err(|e| e.to_string())?;
    let mut source = String::new();
    File::open(&path)
        .map_err(|e| e.to_string())?
        .take(65537)
        .read_to_string(&mut source)
        .map_err(|e| e.to_string())?;
    let model = Arc::new(Model::parse(&source).map_err(|e| e.to_string())?);
    let s = model.settings();
    let names = std::iter::once("T".to_owned())
        .chain(
            model
                .states()
                .iter()
                .chain(model.auxiliaries())
                .map(|n| n.to_uppercase()),
        )
        .collect::<Vec<_>>();
    Ok(Lab {
        view_id: {
            static COUNTER: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
            COUNTER.fetch_add(1, Ordering::Relaxed)
        },
        saved_revision: 0,
        path: path.to_string_lossy().into(),
        fingerprint: source_fingerprint(source.as_bytes()),
        compiled_revision: 0,
        document: xpplab_core::source::SourceDocument::read(source.as_bytes())
            .map_err(|e| e.to_string())?,
        draft_path: path.with_extension("edited.ode").to_string_lossy().into(),
        edit_name: model.states()[0].clone(),
        edit_value: String::new(),
        edit_kind: 0,
        pars: model.parameter_values().to_vec(),
        initial: model.initial_values().to_vec(),
        method: s.method.name().into(),
        dt: s.dt,
        total: s.total,
        y: if names.len() > 2 { 2 } else { 1 },
        phase_x: if names.len() > 2 { 1 } else { 0 },
        names,
        model,
        job: None,
        result: None,
        science: Default::default(),
        analysis_view: false,
        check_analysis: false,
        registers: false,
        status: "Ready".into(),
        output: "rust-trajectory.csv".into(),
        script: "rust-session.py".into(),
        zoom: false,
        check: None,
        check_editor: false,
        trials: 0,
        durations: Vec::new(),
    })
}

pub(super) fn py_str(text: &str) -> String {
    let mut result = String::from("'");
    for ch in text.chars() {
        match ch {
            '\\' => result.push_str("\\\\"),
            '\'' => result.push_str("\\'"),
            c if c.is_control() => result.push_str(&format!("\\u{:04x}", c as u32)),
            c => result.push(c),
        }
    }
    result.push('\'');
    result
}

fn cell(v: f64) -> String {
    let s = format!("{v:?}");
    match s.split_once('e') {
        Some((m, e)) => format!("{m}e{:+03}", e.parse::<i32>().expect("floating exponent")),
        None => s,
    }
}

impl Lab {
    fn configured_experiment(&self) -> Result<Experiment, String> {
        let mut exp = Experiment::new(self.model.clone());
        exp.set_parameters(
            self.model
                .parameters()
                .iter()
                .zip(&self.pars)
                .map(|(name, value)| (name.as_str(), *value)),
        )
        .map_err(|e| e.to_string())?;
        for (n, v) in self.model.states().iter().zip(&self.initial) {
            exp.set_initial(n, *v).map_err(|e| e.to_string())?;
        }
        Ok(exp)
    }

    fn start_analysis(&mut self) -> Result<(), String> {
        if self.compiled_revision != self.document.revision() {
            return Err("Compile the current source first".into());
        }
        let exp = self.configured_experiment()?;
        self.science
            .run(exp, self.fingerprint.clone(), self.document.bytes())
    }
    fn select_evaluator(&mut self, register: bool) -> Result<(), String> {
        let source = std::str::from_utf8(self.document.bytes()).map_err(|e| e.to_string())?;
        let mut model = Model::parse(source).map_err(|e| e.to_string())?;
        if register {
            model.compile_rhs().map_err(|e| e.to_string())?;
        }
        self.model = Arc::new(model);
        self.registers = register;
        self.science.result = None;
        self.result = None;
        Ok(())
    }
    fn run(&mut self) -> Result<(), String> {
        if self.compiled_revision != self.document.revision() {
            return Err("Compile the current source successfully before running".into());
        }
        if self.job.is_some() {
            return Err("Integration already running".into());
        }
        let started = Instant::now();
        let exp = self.configured_experiment()?;
        let mut settings = self.model.settings();
        settings.dt = self.dt;
        settings.total = self.total;
        let method = self.method.clone();
        if let Some(m) = Method::parse(&method) {
            settings.method = m;
        }
        let cancel = Arc::new(AtomicBool::new(false));
        let token = cancel.clone();
        let thread = std::thread::Builder::new()
            .name("Rust desktop integration".into())
            .spawn(move || {
                match method.as_str() {
                    "bs32" => exp
                        .adaptive(settings, AdaptiveOptions::default(), &token)
                        .map(|a| a.outcome),
                    "dopri5" => exp
                        .dopri5(settings, AdaptiveOptions::default(), &token)
                        .map(|a| a.outcome),
                    _ => exp.run(settings, &token),
                }
                .map_err(|e| e.to_string())
            })
            .map_err(|e| e.to_string())?;
        self.result = None;
        self.status = "Running Rust integration".into();
        self.job = Some(Job {
            thread,
            cancel,
            started,
        });
        Ok(())
    }

    fn poll(&mut self, wait: bool) {
        if !self
            .job
            .as_ref()
            .is_some_and(|j| wait || j.thread.is_finished())
        {
            return;
        }
        let job = self.job.take().unwrap();
        match job
            .thread
            .join()
            .unwrap_or_else(|_| Err("Rust integration thread panicked".into()))
        {
            Ok(r) => {
                self.status = format!(
                    "{:?} · {} rows · {} RHS evaluations · solver time {:.9}",
                    r.termination,
                    r.trajectory.times.len(),
                    r.trajectory.rhs_evaluations,
                    r.solver_time
                );
                self.durations
                    .push(job.started.elapsed().as_secs_f64() * 1000.);
                self.result = Some(r);
            }
            Err(message) => self.status = message,
        }
    }

    fn value(&self, out: &RunOutcome, row: usize, col: usize) -> f64 {
        let n = self.model.states().len();
        if col == 0 {
            out.trajectory.times[row]
        } else if col <= n {
            out.trajectory.values[row * n + col - 1]
        } else {
            out.trajectory.auxiliary_values[row * self.model.auxiliaries().len() + col - 1 - n]
        }
    }

    fn export(&self) -> Result<(), String> {
        let r = self.result.as_ref().ok_or("Run the model first")?;
        if !matches!(
            r.termination,
            Termination::Completed | Termination::Event(_)
        ) {
            return Err("Export requires completion or a declared terminal event".into());
        }
        let mut out = BufWriter::new(File::create(&self.output).map_err(|e| e.to_string())?);
        writeln!(out, "{}", self.names.join(",")).map_err(|e| e.to_string())?;
        for i in 0..r.trajectory.times.len() {
            for j in 0..self.names.len() {
                if j > 0 {
                    out.write_all(b",").map_err(|e| e.to_string())?;
                }
                out.write_all(cell(self.value(r, i, j)).as_bytes())
                    .map_err(|e| e.to_string())?;
            }
            out.write_all(b"\n").map_err(|e| e.to_string())?;
        }
        out.flush().map_err(|e| e.to_string())
    }

    fn session(&self) -> Result<(), String> {
        let out = std::path::absolute(&self.output).map_err(|e| e.to_string())?;
        let evaluator = if self.registers {
            ", evaluator='register'"
        } else {
            ""
        };
        let opened = if self.document.revision() == 0 {
            format!(
                "xs.load({}, backend='rust', transport='native'{evaluator})",
                py_str(&self.path)
            )
        } else {
            let hex: String = self
                .document
                .bytes()
                .iter()
                .map(|b| format!("{b:02x}"))
                .collect();
            format!("xs.Model.from_text(bytes.fromhex('{hex}').decode('utf-8'), backend='rust'{evaluator})")
        };
        let mut s = format!(
            "import xpplab as xs\nwith {opened} as m:\n    assert m.source_sha256 == '{}'\n",
            self.fingerprint
        );
        let values = self
            .model
            .parameters()
            .iter()
            .zip(&self.pars)
            .chain(self.model.states().iter().zip(&self.initial))
            .map(|(name, value)| format!("{}: {}", py_str(name), cell(*value)))
            .collect::<Vec<_>>()
            .join(", ");
        s.push_str(&format!("    m.set(**{{{values}}})\n"));
        s.push_str(&format!(
            "    sol=m.run(method={}, dt={}, total={})\n    sol.to_csv({})\n",
            py_str(&self.method),
            cell(self.dt),
            cell(self.total),
            py_str(&out.to_string_lossy())
        ));
        fs::write(&self.script, s).map_err(|e| e.to_string())
    }

    fn draft_edit(&mut self, action: &str) -> Result<(), String> {
        use xpplab_core::source::Kind;
        let rev = self.document.revision();
        let change = match action {
            "undo" => self.document.undo(rev),
            "redo" => self.document.redo(rev),
            "insert" => self.document.insert(rev, &self.edit_value),
            _ if self.edit_kind == 0 => {
                self.document
                    .set_expression(rev, &self.edit_name, &self.edit_value)
            }
            _ => {
                let kind =
                    [Kind::State, Kind::Parameter, Kind::Initial, Kind::Setting][self.edit_kind];
                self.document.set_number(
                    rev,
                    kind,
                    &self.edit_name,
                    self.edit_value
                        .parse()
                        .map_err(|_| "Expected a numerical value")?,
                )
            }
        };
        change.map_err(|e| e.to_string())?;
        self.result = None;
        self.science.result = None;
        // Draft and executable are distinct. Publish a new executable only
        // after compiling all declarations; reject runs if the draft diverges.
        let source = std::str::from_utf8(self.document.bytes()).map_err(|e| e.to_string())?;
        let mut model = Model::parse(source).map_err(|e| e.to_string())?;
        if self.registers {
            model.compile_rhs().map_err(|e| e.to_string())?;
        }
        let model = Arc::new(model);
        self.pars = model.parameter_values().to_vec();
        self.initial = model.initial_values().to_vec();
        self.names = std::iter::once("T".into())
            .chain(
                model
                    .states()
                    .iter()
                    .chain(model.auxiliaries())
                    .map(|n| n.to_uppercase()),
            )
            .collect();
        self.y = self.y.min(self.names.len() - 1);
        self.phase_x = self.phase_x.min(self.names.len() - 1);
        let s = model.settings();
        self.dt = s.dt;
        self.total = s.total;
        self.method = s.method.name().into();
        self.fingerprint = source_fingerprint(self.document.bytes());
        self.model = model;
        self.compiled_revision = self.document.revision();
        Ok(())
    }

    fn save_draft(&mut self) -> Result<(), String> {
        let mut file = File::create_new(&self.draft_path).map_err(|e| e.to_string())?;
        file.write_all(self.document.bytes())
            .map_err(|e| e.to_string())?;
        self.saved_revision = self.document.revision();
        Ok(())
    }

    fn action(&mut self, result: Result<(), String>, success: &str) {
        self.status = result.err().unwrap_or_else(|| success.into())
    }

    fn check(&mut self, ctx: &egui::Context, dir: &Path) {
        if self.job.is_some() {
            return;
        }
        if self.check_analysis && self.trials == 0 {
            self.analysis_view = true;
            self.start_analysis().expect("start scientific analysis");
            self.science.poll(true);
            self.science.file = dir.join("analysis.json").to_string_lossy().into();
            self.science.script = dir.join("analysis.py").to_string_lossy().into();
            self.science.save().expect("save analysis and replay");
            self.trials = 7;
        }
        if self.trials == 0 {
            if self.check_editor {
                self.edit_name = "x".into();
                self.edit_value = "-2*x".into();
                let original = self.document.bytes().to_vec();
                self.draft_edit("edit").expect("apply source edit");
                let edited = self.document.bytes().to_vec();
                self.draft_edit("undo").expect("undo source edit");
                assert_eq!(self.document.bytes(), original);
                self.draft_edit("redo").expect("redo source edit");
                assert_eq!(self.document.bytes(), edited);
                self.draft_path = dir.join("edited.ode").to_string_lossy().into();
                self.save_draft().expect("save edited model");
            }
            let k = self
                .model
                .parameters()
                .iter()
                .position(|k| k == "k")
                .expect("oscillator k");
            let x = self
                .model
                .states()
                .iter()
                .position(|k| k == "x")
                .expect("oscillator x");
            self.pars[k] = 4.;
            self.initial[x] = 0.5;
            self.output = dir.join("run.csv").to_string_lossy().into();
            self.script = dir.join("replay.py").to_string_lossy().into();
        }
        if self.trials > 0 && !self.check_analysis {
            assert!(
                self.result
                    .as_ref()
                    .is_some_and(|r| r.termination == Termination::Completed),
                "{}",
                self.status
            );
        }
        if self.trials < 6 {
            self.trials += 1;
            self.run().expect("check run");
            self.poll(true);
        } else if self.trials == 6 {
            self.zoom = true;
            self.export().expect("check CSV");
            self.session().expect("check session");
            println!(
                "rows={} calls={} submit_to_collection_ms={:?}",
                self.result.as_ref().unwrap().trajectory.times.len(),
                self.trials,
                self.durations
            );
            self.trials += 1;
        } else if self.trials < 10 {
            self.trials += 1;
        } else if self.trials == 10 {
            ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default()));
            self.trials += 1;
        } else if let Some(image) = ctx.input(|i| {
            i.events.iter().find_map(|e| match e {
                egui::Event::Screenshot { image, .. } => Some(image.clone()),
                _ => None,
            })
        }) {
            assert!(
                image
                    .pixels
                    .iter()
                    .filter(|p| **p != image.pixels[0])
                    .count()
                    > 5_000
            );
            let mut out =
                BufWriter::new(File::create(dir.join("frame.ppm")).expect("create capture"));
            writeln!(out, "P6\n{} {}\n255", image.size[0], image.size[1])
                .expect("write capture header");
            for pixel in &image.pixels {
                out.write_all(&pixel.to_array()[..3]).expect("write pixel");
            }
            out.flush().expect("finish capture");
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
    }
}

impl Drop for Lab {
    fn drop(&mut self) {
        if let Some(j) = self.job.take() {
            j.cancel.store(true, Ordering::Release);
            let _ = j.thread.join();
        }
    }
}

impl eframe::App for Lab {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        self.poll(false);
        self.science.poll(false);
        if let Some(dir) = self.check.clone() {
            self.check(ctx, &dir);
        }
        let busy = self.job.is_some() || self.science.busy();
        egui::SidePanel::left(egui::Id::new(("controls", self.view_id)))
            .default_width(260.)
            .show(ctx, |ui| {
                ui.heading("Rust experiment");
                ui.add_enabled_ui(!busy, |ui| {
                    ui.horizontal(|ui| {
                        ui.selectable_value(&mut self.analysis_view, false, "Simulation");
                        ui.selectable_value(&mut self.analysis_view, true, "Scientific analysis");
                    });
                    ui.label(&self.path);
                    egui::CollapsingHeader::new("Edit model source")
                        .default_open(self.check_editor)
                        .show(ui, |ui| {
                            egui::ComboBox::from_label("Declaration")
                                .selected_text(
                                    [
                                        "Expression",
                                        "Parameter",
                                        "Initial value",
                                        "Setting",
                                        "Insert line",
                                    ][self.edit_kind],
                                )
                                .show_ui(ui, |ui| {
                                    for (i, name) in [
                                        "Expression",
                                        "Parameter",
                                        "Initial value",
                                        "Setting",
                                        "Insert line",
                                    ]
                                    .into_iter()
                                    .enumerate()
                                    {
                                        ui.selectable_value(&mut self.edit_kind, i, name);
                                    }
                                });
                            if self.edit_kind != 4 {
                                ui.label("Name");
                                ui.text_edit_singleline(&mut self.edit_name);
                            }
                            ui.label(if self.edit_kind == 4 {
                                "Declaration to insert"
                            } else {
                                "New value or expression"
                            });
                            ui.text_edit_singleline(&mut self.edit_value);
                            ui.horizontal(|ui| {
                                for (label, action) in [
                                    (
                                        "Apply",
                                        if self.edit_kind == 4 {
                                            "insert"
                                        } else {
                                            "edit"
                                        },
                                    ),
                                    ("Undo", "undo"),
                                    ("Redo", "redo"),
                                ] {
                                    if ui.button(label).clicked() {
                                        let r = self.draft_edit(action);
                                        self.action(r, "Compiled edited model");
                                    }
                                }
                            });
                            ui.label("New source file");
                            ui.text_edit_singleline(&mut self.draft_path);
                            if ui.button("Save new .ode copy").clicked() {
                                let r = self.save_draft();
                                self.action(r, "Saved source copy");
                            }
                        });
                    let mut register = self.registers;
                    if ui.checkbox(&mut register, "Checked register RHS").changed() {
                        if let Err(e) = self.select_evaluator(register) {
                            self.status = e;
                        }
                    }
                    let mut changed = false;
                    for (title, names, values) in [
                        ("Parameters", self.model.parameters(), &mut self.pars),
                        ("Initial conditions", self.model.states(), &mut self.initial),
                    ] {
                        if !names.is_empty() {
                            ui.heading(title);
                        }
                        for (n, v) in names.iter().zip(values.iter_mut()) {
                            ui.horizontal(|ui| {
                                ui.label(n);
                                changed |= ui.add(egui::DragValue::new(v).speed(0.01)).changed();
                            });
                        }
                    }
                    if self.analysis_view {
                        if changed {
                            self.science.result = None;
                            self.result = None;
                        }
                        if self.science.controls(ui) {
                            if let Err(e) = self.start_analysis() {
                                self.science.status = e;
                            }
                        }
                        return;
                    }
                    egui::ComboBox::from_label("Method")
                        .selected_text(&self.method)
                        .show_ui(ui, |ui| {
                            let methods: &[&str] =
                                if self.model.settings().method == Method::Discrete {
                                    &["discrete"]
                                } else {
                                    &["rk4", "euler", "modeuler", "bs32", "dopri5", "qualrk"]
                                };
                            for &m in methods {
                                changed |=
                                    ui.selectable_value(&mut self.method, m.into(), m).changed();
                            }
                        });
                    ui.horizontal(|ui| {
                        ui.label("Step");
                        changed |= ui
                            .add(egui::DragValue::new(&mut self.dt).speed(0.001))
                            .changed();
                    });
                    ui.horizontal(|ui| {
                        ui.label("Duration");
                        changed |= ui.add(egui::DragValue::new(&mut self.total)).changed();
                    });
                    if changed {
                        self.result = None;
                        self.science.result = None;
                        self.status = "Parameters changed".into();
                    }
                    if ui.button("Run").clicked() {
                        if let Err(e) = self.run() {
                            self.status = e;
                        }
                    }
                });
                if busy && ui.button("Cancel").clicked() {
                    self.science.cancel();
                    if let Some(job) = &self.job {
                        job.cancel.store(true, Ordering::Release);
                    }
                }
                ui.label(&self.status);
                if self.analysis_view {
                    ui.label(&self.science.status);
                    return;
                }
                if self.result.is_some() {
                    ui.label("CSV file");
                    ui.text_edit_singleline(&mut self.output);
                    if ui.button("Export CSV").clicked() {
                        let r = self.export();
                        self.action(r, "CSV exported");
                    }
                    ui.label("Python session");
                    ui.text_edit_singleline(&mut self.script);
                    if ui.button("Save session").clicked() {
                        let r = self.session();
                        self.action(r, "Python session saved");
                    }
                }
            });
        egui::CentralPanel::default().show(ctx, |ui| {
            if self.analysis_view {
                self.science.inspect(ui, self.view_id);
                return;
            }
            if let Some(r) = &self.result {
                for (tag, axis) in [
                    ("Time-series column", &mut self.y),
                    ("Phase-plane horizontal axis", &mut self.phase_x),
                ] {
                    egui::ComboBox::from_label(tag)
                        .selected_text(&self.names[*axis])
                        .show_ui(ui, |ui| {
                            for (i, n) in self.names.iter().enumerate() {
                                ui.selectable_value(axis, i, n);
                            }
                        });
                }
                for (id, x) in [("Time series", 0), ("Phase plane", self.phase_x)] {
                    ui.heading(id);
                    Plot::new((id, self.view_id))
                        .height(205.)
                        .x_axis_label(&self.names[x])
                        .y_axis_label(&self.names[self.y])
                        .show(ui, |plot| {
                            if self.zoom && id == "Time series" {
                                plot.set_plot_bounds(PlotBounds::from_min_max(
                                    [0.5, -1.],
                                    [1.5, 1.],
                                ));
                            }
                            let points: PlotPoints = (0..r.trajectory.times.len())
                                .map(|i| [self.value(r, i, x), self.value(r, i, self.y)])
                                .collect();
                            plot.line(Line::new(&self.names[self.y], points));
                        });
                }
                self.zoom = false;
            }
        });
        if self.job.is_some() || self.science.busy() || self.check.is_some() {
            ctx.request_repaint();
        }
    }
}

pub fn launch(
    mut args: impl Iterator<Item = String>,
) -> Result<(), Box<dyn std::error::Error>> {
    let path = args
        .next()
        .ok_or("provide --model FILE.ode [--check-model OUTPUT_DIRECTORY]")?;
    let mut lab = load(Path::new(&path))?;
    let mut project_check = None;
    if let Some(flag) = args.next() {
        if flag != "--check-model"
            && flag != "--check-science"
            && flag != "--check-editor"
            && flag != "--check-project-ui"
            && flag != "--check-analysis-ui"
            && flag != "--check-analysis"
            && flag != "--check-editor-ui"
        {
            return Err("unknown model window option".into());
        }
        let dir = PathBuf::from(args.next().ok_or("missing output directory")?);
        fs::create_dir_all(&dir)?;
        if flag == "--check-analysis" {
            lab.start_analysis()?;
            lab.science.poll(true);
            lab.science.file = dir.join("analysis.json").to_string_lossy().into();
            lab.science.script = dir.join("analysis.py").to_string_lossy().into();
            lab.science.save()?;
            return Ok(());
        }
        lab.check_analysis = flag == "--check-analysis-ui";
        if flag == "--check-editor" {
            lab.edit_kind = 0;
            lab.edit_name = "x".into();
            lab.edit_value = "-2*x".into();
            let original = lab.document.bytes().to_vec();
            lab.draft_edit("edit")?;
            let expected = lab.document.bytes().to_vec();
            assert_ne!(original, expected);
            lab.draft_edit("undo")?;
            assert_eq!(original, lab.document.bytes());
            lab.draft_edit("redo")?;
            assert_eq!(expected, lab.document.bytes());
            lab.draft_path = dir.join("edited.ode").to_string_lossy().into();
            lab.save_draft()?;
            lab.run()?;
            lab.poll(true);
            lab.output = dir.join("edited.csv").to_string_lossy().into();
            lab.export()?;
            lab.script = dir.join("edited.py").to_string_lossy().into();
            lab.session()?;
            return Ok(());
        }
        if flag == "--check-science" {
            lab.run()?;
            lab.poll(true);
            lab.output = dir.join("run.csv").to_string_lossy().into();
            lab.export()?;
            return Ok(());
        }
        lab.check_editor = flag == "--check-editor-ui";
        if flag == "--check-project-ui" {
            project_check = Some(dir);
        } else {
            lab.check = Some(dir);
        }
    }
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default().with_inner_size([900., 650.]),
        ..Default::default()
    };
    eframe::run_native(
        "XPP Lab · Rust native model experiment",
        options,
        Box::new(move |_| Ok(Box::new(tabs::Workspace::new(lab, project_check)))),
    )?;
    Ok(())
}
