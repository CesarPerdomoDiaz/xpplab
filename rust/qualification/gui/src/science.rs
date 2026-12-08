use eframe::egui;
use egui_plot::{Line, Plot, PlotPoints};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc,
};
use std::thread::JoinHandle;
use xpplab_core::{
    scientific_report::{self, Report},
    Experiment,
};

const OPERATIONS: &[(&str, &str, &[(&str, &str)])] = &[
    (
        "Finite-time Lyapunov spectrum",
        "spectrum",
        &[("duration", "10"), ("interval", "1"), ("dt", "0.01")],
    ),
    (
        "Parameter or initial-condition study",
        "study",
        &[
            ("kind", "parameter"),
            ("name", "mu"),
            ("values", "0.5,1,1.5"),
            ("steps", "256"),
            ("dt", "0.01"),
        ],
    ),
    (
        "Nested-grid convergence",
        "convergence",
        &[("steps", "32"), ("dt", "0.1"), ("levels", "3")],
    ),
    (
        "Trajectory statistics",
        "statistics",
        &[
            ("x", "x"),
            ("y", "y"),
            ("steps", "512"),
            ("dt", "0.02"),
            ("bins", "16"),
            ("max-lag", "32"),
            ("frequencies", "0.1,0.2"),
        ],
    ),
    (
        "Phase and amplitude recovery",
        "phase-amplitude",
        &[
            ("period", "6.28"),
            ("grid", "256"),
            ("delta", "0.01,0"),
            ("times", "0,0.1,1"),
        ],
    ),
    (
        "Isochrons",
        "isochrons",
        &[
            ("period", "6.28"),
            ("grid", "256"),
            ("phases", "4"),
            ("steps", "4"),
            ("reach", "0.1"),
        ],
    ),
    (
        "Switch at period doubling",
        "periodic-double",
        &[
            ("period", "6.28"),
            ("grid", "512"),
            ("vary", "mu"),
            ("amplitude", "0.01"),
        ],
    ),
    (
        "Periodic mesh continuation",
        "mesh-branch",
        &[
            ("method", "collocation"),
            ("vary", "mu"),
            ("period", "6.28"),
            ("ds", "0.05"),
            ("steps", "4"),
            ("segments", "16"),
            ("grid", "256"),
        ],
    ),
    (
        "Two-point boundary shooting",
        "bvp",
        &[("end", "1"), ("grid", "128"), ("tol", "1e-8")],
    ),
    (
        "Periodic adjoint",
        "phase-response",
        &[("period", "6.28"), ("grid", "256")],
    ),
    (
        "Phase interaction",
        "phase-interaction",
        &[
            ("period", "6.28"),
            ("grid", "256"),
            ("matrix", "1,0;0,1"),
            ("strength", "1"),
            ("detuning", "0"),
        ],
    ),
    (
        "Sampled phase drift",
        "phase-drift",
        &[
            ("odd", "0,1,0,-1"),
            ("period", "6.28"),
            ("phase", "0.125"),
            ("times", "0,1,2,3"),
            ("strength", "1"),
            ("detuning", "0"),
        ],
    ),
    (
        "Multiple shooting",
        "periodic-multiple",
        &[("period", "6.28"), ("segments", "4"), ("grid", "256")],
    ),
    (
        "Periodic collocation",
        "periodic-collocation",
        &[
            ("period", "6.28"),
            ("segments", "16"),
            ("refinements", "1"),
            ("grid", "256"),
        ],
    ),
    (
        "Poincaré section",
        "section",
        &[
            ("axis", "x"),
            ("level", "0"),
            ("direction", "rising"),
            ("total", "20"),
            ("dt", "0.01"),
        ],
    ),
    ("Hopf criticality", "hopf", &[("vary", "mu")]),
    (
        "Initialize Hopf orbit",
        "hopf-orbit",
        &[("vary", "mu"), ("amplitude", "0.05"), ("grid", "256")],
    ),
    (
        "MIMO frequency response",
        "mimo",
        &[("inputs", "mu"), ("outputs", "x,y"), ("omega", "0.1,1,10")],
    ),
];

pub(crate) struct Science {
    op: usize,
    args: Vec<String>,
    column: usize,
    x: usize,
    pub result: Option<Report>,
    job: Option<(Arc<AtomicBool>, JoinHandle<Result<Report, String>>)>,
    pub file: String,
    pub script: String,
    pub status: String,
    replay: String,
}
impl Default for Science {
    fn default() -> Self {
        let mut s = Self {
            op: 0,
            args: vec![],
            column: 1,
            x: 0,
            result: None,
            job: None,
            file: "rust-science.json".into(),
            script: "rust-science.py".into(),
            status: String::new(),
            replay: String::new(),
        };
        s.select(0);
        s
    }
}
impl Science {
    fn select(&mut self, op: usize) {
        self.op = op;
        self.args = OPERATIONS[op]
            .2
            .iter()
            .map(|(_, v)| v.to_string())
            .collect();
        self.result = None;
        self.status.clear();
    }
    pub fn busy(&self) -> bool {
        self.job.is_some()
    }
    pub fn cancel(&self) {
        if let Some((flag, _)) = &self.job {
            flag.store(true, Ordering::Release);
        }
    }
    pub fn run(&mut self, mut exp: Experiment, hash: String, source: &[u8]) -> Result<(), String> {
        if self.busy() {
            return Err("Analysis is already running".into());
        }
        let (_, op, defs) = OPERATIONS[self.op];
        let options = defs
            .iter()
            .zip(&self.args)
            .map(|((k, _), v)| (format!("--{k}"), v.clone()))
            .collect::<Vec<_>>();
        let hex = source
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>();
        let values = exp
            .model()
            .parameters()
            .iter()
            .zip(exp.parameter_values())
            .chain(exp.model().states().iter().zip(exp.initial_values()))
            .map(|(k, v)| format!("{}: {v:?}", super::model_app::py_str(k)))
            .collect::<Vec<_>>()
            .join(", ");
        let args = options
            .iter()
            .map(|(k, v)| {
                format!(
                    "{}: {}",
                    super::model_app::py_str(k),
                    super::model_app::py_str(v)
                )
            })
            .collect::<Vec<_>>()
            .join(", ");
        let evaluator = if exp.model().register_stats().is_some() {
            "register"
        } else {
            "stack"
        };
        self.replay=format!("import xpplab as xs\nwith xs.Model.from_text(bytes.fromhex('{hex}').decode('utf-8'), backend='rust', evaluator='{evaluator}') as m:\n    assert m.source_sha256 == '{hash}'\n    m.set(**{{{values}}})\n    report = m.scientific_report('{op}', {{{args}}})\n");
        let flag = Arc::new(AtomicBool::new(false));
        let token = flag.clone();
        let thread = std::thread::Builder::new()
            .name("scientific analysis".into())
            .spawn(move || {
                let args = options
                    .iter()
                    .map(|(k, v)| (k.as_str(), v.as_str()))
                    .collect::<Vec<_>>();
                scientific_report::compute(&mut exp, &hash, op, &args, &token)
                    .map_err(|e| e.to_string())
            })
            .map_err(|e| e.to_string())?;
        self.result = None;
        self.status = "Computing…".into();
        self.job = Some((flag, thread));
        Ok(())
    }
    pub fn poll(&mut self, wait: bool) {
        if !self
            .job
            .as_ref()
            .is_some_and(|(_, j)| wait || j.is_finished())
        {
            return;
        }
        let (_, j) = self.job.take().unwrap();
        match j
            .join()
            .unwrap_or_else(|_| Err("Analysis thread failed".into()))
        {
            Ok(r) => {
                self.status = r.summary.clone();
                self.x = 0;
                self.column = 1;
                self.result = Some(r);
            }
            Err(e) => self.status = e,
        }
    }
    pub fn controls(&mut self, ui: &mut egui::Ui) -> bool {
        let mut op = self.op;
        egui::ComboBox::from_label("Analysis")
            .selected_text(OPERATIONS[op].0)
            .show_ui(ui, |ui| {
                for (i, (name, _, _)) in OPERATIONS.iter().enumerate() {
                    ui.selectable_value(&mut op, i, *name);
                }
            });
        if op != self.op {
            self.select(op);
        }
        for ((key, _), v) in OPERATIONS[self.op].2.iter().zip(&mut self.args) {
            ui.horizontal(|ui| {
                ui.label(*key);
                if ui.text_edit_singleline(v).changed() {
                    self.result = None;
                    self.status.clear();
                }
            });
        }
        ui.button("Compute analysis").clicked()
    }
    pub fn save(&self) -> Result<(), String> {
        let report = self.result.as_ref().ok_or("Compute an analysis first")?;
        if self.file == self.script {
            return Err("Choose separate report and replay paths".into());
        }
        std::fs::write(&self.file, &report.json).map_err(|e| e.to_string())?;
        std::fs::write(&self.script, &self.replay).map_err(|e| e.to_string())
    }
    pub fn inspect(&mut self, ui: &mut egui::Ui, view_id: u64) {
        let Some(r) = &self.result else {
            return;
        };
        ui.heading(OPERATIONS[self.op].0);
        ui.label(&r.summary);
        if r.columns.len() > 1 && !r.rows.is_empty() {
            for (label, selected) in [
                ("Horizontal axis", &mut self.x),
                ("Vertical axis", &mut self.column),
            ] {
                egui::ComboBox::from_label(label)
                    .selected_text(&r.columns[*selected])
                    .show_ui(ui, |ui| {
                        for (i, col) in r.columns.iter().enumerate() {
                            ui.selectable_value(selected, i, col);
                        }
                    });
            }
            Plot::new(("scientific plot", view_id))
                .height(280.)
                .x_axis_label(&r.columns[self.x])
                .y_axis_label(&r.columns[self.column])
                .show(ui, |p| {
                    let points: PlotPoints = r
                        .rows
                        .iter()
                        .map(|row| [row[self.x], row[self.column]])
                        .collect();
                    p.line(Line::new(&r.columns[self.column], points));
                });
            ui.label(format!("{} numerical rows", r.rows.len()));
        }
        ui.horizontal(|ui| {
            ui.label("Report JSON");
            ui.text_edit_singleline(&mut self.file);
        });
        ui.horizontal(|ui| {
            ui.label("Python replay");
            ui.text_edit_singleline(&mut self.script);
        });
        if ui.button("Save report and replay").clicked() {
            self.status = self
                .save()
                .err()
                .unwrap_or_else(|| "Saved report and replay".into());
        }
    }
}
impl Drop for Science {
    fn drop(&mut self) {
        self.cancel();
        if let Some((_, j)) = self.job.take() {
            let _ = j.join();
        }
    }
}
