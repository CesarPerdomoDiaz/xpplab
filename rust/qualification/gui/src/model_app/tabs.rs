use super::*;
use eframe::egui::{self, Key, Modifiers};

pub(super) struct Workspace {
    docs: Vec<Lab>,
    active: usize,
    path: String,
    path_open: bool,
    focus_path: bool,
    confirm: Option<usize>,
    status: String,
    check: Option<PathBuf>,
    frame: u8,
}
impl Workspace {
    pub fn new(lab: Lab, check: Option<PathBuf>) -> Self {
        Self {
            path: lab.path.clone(),
            docs: vec![lab],
            active: 0,
            path_open: false,
            focus_path: false,
            confirm: None,
            status: String::new(),
            check,
            frame: 0,
        }
    }
    fn open(&mut self, path: &Path) -> Result<(), String> {
        if self.docs.len() >= 16 {
            return Err("Close a model before opening another (16 document limit)".into());
        }
        let doc = load(path)?;
        self.docs.push(doc);
        self.active = self.docs.len() - 1;
        self.path_open = false;
        self.status.clear();
        Ok(())
    }
    fn close(&mut self, index: usize) {
        if index >= self.docs.len() {
            return;
        }
        self.docs.remove(index);
        if index < self.active {
            self.active -= 1;
        }
        self.active = self.active.min(self.docs.len().saturating_sub(1));
        self.confirm = None;
    }
    fn request_close(&mut self) {
        if let Some(doc) = self.docs.get(self.active) {
            if doc.saved_revision != doc.document.revision() {
                self.confirm = Some(self.active);
            } else {
                self.close(self.active);
            }
        }
    }
    fn switch(&mut self) {
        if !self.docs.is_empty() {
            self.active = (self.active + 1) % self.docs.len();
        }
    }
    fn toolbar(&mut self, ctx: &egui::Context) {
        let command = Modifiers::COMMAND;
        if self.confirm.is_none() {
            if ctx.input_mut(|i| i.consume_key(command, Key::O)) {
                self.path_open = true;
                self.focus_path = true;
            }
            if ctx.input_mut(|i| i.consume_key(Modifiers::CTRL, Key::Tab)) {
                self.switch();
            }
            if ctx.input_mut(|i| i.consume_key(command, Key::W)) {
                self.request_close();
            }
        }
        egui::TopBottomPanel::top("documents").show(ctx, |ui| {
            ui.add_enabled_ui(self.confirm.is_none(), |ui| {
                ui.horizontal_wrapped(|ui| {
                    for (i, d) in self.docs.iter().enumerate() {
                        let name = Path::new(&d.path)
                            .file_name()
                            .unwrap_or_default()
                            .to_string_lossy();
                        let dirty = if d.saved_revision == d.document.revision() {
                            ""
                        } else {
                            " *"
                        };
                        let label = format!("{name}{dirty}");
                        if ui
                            .selectable_label(i == self.active, label)
                            .on_hover_text(&d.path)
                            .clicked()
                        {
                            self.active = i;
                        }
                    }
                    if ui
                        .button("Open another model…")
                        .on_hover_text("Ctrl/Cmd+O")
                        .clicked()
                    {
                        self.path_open = true;
                        self.focus_path = true;
                    }
                    if !self.docs.is_empty()
                        && ui.button("Close tab").on_hover_text("Ctrl/Cmd+W").clicked()
                    {
                        self.request_close();
                    }
                });
                if self.path_open {
                    ui.horizontal(|ui| {
                        ui.label("Model path");
                        let input = ui.text_edit_singleline(&mut self.path);
                        if self.focus_path {
                            input.request_focus();
                            self.focus_path = false;
                        }
                        if ui.button("Open").clicked()
                            || (input.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)))
                        {
                            let path = PathBuf::from(&self.path);
                            if let Err(e) = self.open(&path) {
                                self.status = e;
                            }
                        }
                        if ui.button("Cancel").clicked() {
                            self.path_open = false;
                            self.status.clear();
                        }
                    });
                }
                if !self.status.is_empty() {
                    ui.label(&self.status);
                }
            });
        });
        if let Some(index) = self.confirm {
            egui::Window::new("Close edited model?")
                .collapsible(false)
                .resizable(false)
                .show(ctx, |ui| {
                    ui.label("This tab contains unsaved source edits.");
                    ui.horizontal(|ui| {
                        if ui.button("Keep editing").clicked() {
                            self.confirm = None;
                        }
                        if ui.button("Discard and close").clicked() {
                            self.close(index);
                        }
                    });
                });
        }
    }
    fn acceptance(&mut self, ctx: &egui::Context, dir: &Path) {
        match self.frame {
            0 => {
                let other = Path::new(&self.docs[0].path).with_file_name("oscillator.ode");
                self.docs[0].pars[0] = 0.75;
                self.docs[0].run().expect("start first document");
                self.open(&other).expect("open second document");
                self.docs[1].pars[0] = 4.;
                self.docs[1].analysis_view = true;
                self.docs[1]
                    .start_analysis()
                    .expect("start second document");
            }
            1 => {
                assert_eq!(self.active, 1);
                self.docs[0].poll(true);
                self.docs[1].science.poll(true);
                self.docs[0].output = dir.join("first.csv").to_string_lossy().into();
                self.docs[0].script = dir.join("first.py").to_string_lossy().into();
                self.docs[0].export().expect("first trajectory");
                self.docs[0].session().expect("first replay");
                self.docs[1].science.file = dir.join("second.json").to_string_lossy().into();
                self.docs[1].science.script = dir.join("second.py").to_string_lossy().into();
                self.docs[1].science.save().expect("second science");
                assert_ne!(self.docs[0].fingerprint, self.docs[1].fingerprint);
            }
            2 => {
                assert_eq!(self.active, 0, "Ctrl+Tab must select the other document");
                assert_eq!(self.docs[0].pars[0], 0.75);
            }
            3 => {
                assert_eq!(self.active, 1);
                assert_eq!(self.docs[1].pars[0], 4.);
            }
            6 => ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default())),
            7..=64 => {
                if let Some(image) = ctx.input(|i| {
                    i.events.iter().find_map(|e| {
                        if let egui::Event::Screenshot { image, .. } = e {
                            Some(image.clone())
                        } else {
                            None
                        }
                    })
                }) {
                    assert!(
                        image
                            .pixels
                            .iter()
                            .filter(|p| **p != image.pixels[0])
                            .count()
                            > 5000
                    );
                    let mut out = BufWriter::new(File::create(dir.join("tabs.ppm")).unwrap());
                    writeln!(out, "P6\n{} {}\n255", image.size[0], image.size[1]).unwrap();
                    for px in &image.pixels {
                        out.write_all(&px.to_array()[..3]).unwrap();
                    }
                    out.flush().unwrap();
                    self.frame = 65;
                    ctx.request_repaint();
                    return;
                }
                assert!(self.frame < 64, "missing scientific workspace framebuffer");
            }
            65 => {
                assert_eq!(self.docs.len(), 1, "Ctrl+W closes only the active tab");
                assert_eq!(self.docs[0].pars[0], 0.75);
                let path = self.docs[0].path.clone();
                self.open(Path::new(&path)).unwrap();
                self.docs[1].edit_kind = 0;
                self.docs[1].edit_name = "x".into();
                self.docs[1].edit_value = "-x".into();
                self.docs[1].draft_edit("edit").unwrap();
                self.request_close();
                assert_eq!(self.confirm, Some(1));
                assert_eq!(self.docs.len(), 2);
                self.confirm = None;
                assert_eq!(self.docs[0].document.revision(), 0);
                assert!(self.docs[0].result.is_some());
                self.close(1);
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
            _ => {}
        }
        self.frame += 1;
        ctx.request_repaint();
    }
}
impl eframe::App for Workspace {
    fn raw_input_hook(&mut self, _: &egui::Context, input: &mut egui::RawInput) {
        if self.check.is_none() {
            return;
        }
        let (key, modifiers) = match self.frame {
            2 | 3 => (Key::Tab, Modifiers::CTRL),
            65 => (Key::W, Modifiers::COMMAND),
            _ => return,
        };
        input.events.push(egui::Event::Key {
            key,
            physical_key: None,
            pressed: true,
            repeat: false,
            modifiers,
        });
        input.events.push(egui::Event::Key {
            key,
            physical_key: None,
            pressed: false,
            repeat: false,
            modifiers,
        });
    }
    fn update(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {
        self.toolbar(ctx);
        // Background documents finish into their own result slots while the user
        // inspects or edits another model.
        for (i, doc) in self.docs.iter_mut().enumerate() {
            if i != self.active {
                doc.poll(false);
                doc.science.poll(false);
            }
        }
        if let Some(check) = self.check.clone() {
            self.acceptance(ctx, &check);
        }
        if let Some(doc) = self.docs.get_mut(self.active) {
            doc.update(ctx, frame);
        } else {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.label("Open a model to begin.");
            });
        }
        if self
            .docs
            .iter()
            .any(|d| d.job.is_some() || d.science.busy())
        {
            ctx.request_repaint();
        }
    }
}
