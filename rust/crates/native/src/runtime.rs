#![forbid(unsafe_code)]
use std::fmt::Write;
use std::sync::{atomic::AtomicBool, Arc};
use xpplab_core::{
    analysis, source_fingerprint, AdaptiveOptions, Experiment, Method, Model, Termination,
};

pub struct Reply {
    pub status: i32,
    pub metadata: String,
    pub blocks: [Vec<f64>; 3],
    pub columns: Vec<u8>,
    pub summary: String,
}

impl Reply {
    pub(crate) fn json(metadata: String) -> Self {
        Self {
            status: 0,
            metadata,
            blocks: Default::default(),
            columns: Vec::new(),
            summary: String::new(),
        }
    }

    pub fn error(msg: &str) -> Self {
        Self {
            status: -1,
            ..Self::json(format!("{{\"error\":{}}}", quoted(msg)))
        }
    }
}

fn quoted(s: &str) -> String {
    let mut out = String::from("\"");
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            c if c < ' ' => write!(out, "\\u{:04x}", c as u32).unwrap(),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn names(v: &[String]) -> String {
    v.iter().map(|s| quoted(s)).collect::<Vec<_>>().join(",")
}

fn numbers(v: &[f64]) -> String {
    v.iter().map(f64::to_string).collect::<Vec<_>>().join(",")
}

fn matrix(rows: &[Vec<f64>]) -> String {
    format!(
        "[{}]",
        rows.iter()
            .map(|r| format!("[{}]", numbers(r)))
            .collect::<Vec<_>>()
            .join(",")
    )
}

fn pairs(values: &[(f64, f64)]) -> String {
    format!(
        "[{}]",
        values
            .iter()
            .map(|(r, i)| format!("[{r},{i}]"))
            .collect::<Vec<_>>()
            .join(",")
    )
}

fn branch_point(p: &analysis::branch::BranchPoint) -> String {
    format!(
        r#"{{"parameter":{},"state":[{}],"tangent":[{}],"ds":{},"residual":{},"corrector_iterations":{},"eigenvalues":{},"stability":"{}"}}"#,
        p.parameter,
        numbers(&p.equilibrium.state),
        numbers(&p.tangent),
        p.step_size,
        p.equilibrium.residual,
        p.corrector_iterations,
        pairs(&p.equilibrium.eigenvalues),
        p.equilibrium.stability
    )
}

pub struct Compiled {
    pub model: Arc<Model>,
    pub fingerprint: String,
    dependency_json: String,
    baseline: Experiment,
    pub info: Reply,
}

impl Compiled {
    fn provenance(&self) -> String {
        format!(
            r#""backend":"rust","source_sha256":"{}","dependencies":{{{}}}"#,
            self.fingerprint, self.dependency_json
        )
    }

    pub fn load(source: &str, mode: u32, resources: &str) -> Result<Self, String> {
        let mut m = match mode & !256 {
            0 if resources.is_empty() => Model::parse(source).map_err(|e| e.to_string()),
            1 => {
                if !resources.is_empty() && !resources.ends_with('\0') {
                    return Err("resource bundle fields must be NUL terminated".into());
                }
                let mut entries = Vec::new();
                let mut fields = resources.split_terminator('\0');
                while let Some(name) = fields.next() {
                    if entries.len() >= 32 {
                        return Err("at most 32 supplied resources".into());
                    }
                    entries.push((
                        name.to_owned(),
                        fields.next().ok_or("missing resource content")?.to_owned(),
                    ));
                }
                Model::parse_with_resources(source, &entries).map_err(|e| e.to_string())
            }
            2 => xpplab_resources::parse_from_directory(source, std::path::Path::new(resources)),
            _ => return Err("unknown resource policy".into()),
        }?;
        if mode & 256 != 0 {
            m.compile_rhs().map_err(|e| e.to_string())?;
        }
        let m = Arc::new(m);
        let fingerprint = source_fingerprint(source.as_bytes());
        Ok(Self::from_experiment(
            m.clone(),
            Experiment::new(m),
            fingerprint,
        ))
    }

    fn from_experiment(m: Arc<Model>, baseline: Experiment, fingerprint: String) -> Self {
        let dependency_json = m
            .dependencies()
            .iter()
            .map(|(k, v)| format!("{}:{}", quoted(k), quoted(v)))
            .collect::<Vec<_>>()
            .join(",");
        let interactive = m
            .interactive_sets()
            .iter()
            .map(|(name, commands)| format!("{}:{}", quoted(name), quoted(commands)))
            .collect::<Vec<_>>()
            .join(",");
        let s = m.settings();
        let metadata = format!(
            concat!(
                "{{\"protocol_version\":2,\"abi_version\":1,\"source_fingerprint\":\"{}\",\"rhs_evaluator\":\"{}\",",
                "\"states\":[{}],\"parameters\":[{}],\"auxiliaries\":[{}],\"initial\":[{}],",
                "\"parameter_values\":[{}],\"method\":\"{}\",\"dt\":{},\"total\":{},\"t0\":{},",
                "\"nout\":{},\"bound\":{},\"trans\":{},\"maxstor\":{},\"atol\":{},\"rtol\":{},\"tol\":{},\"dtmin\":{},",
                "\"dynamics\":\"{}\",\"seed\":{},\"dependencies\":{{{}}},\"interactive_sets\":{{{}}},\"interactive_notes\":[{}],\"refreshes_parameter_tables\":{},\"sets\":{{{}}}}}"
            ),
            fingerprint,
            if m.register_stats().is_some() {"register"}else{"stack"},
            names(m.states()),
            names(m.parameters()),
            names(m.auxiliaries()),
            numbers(baseline.initial_values()),
            numbers(baseline.parameter_values()),
            s.method.name(),
            s.dt,
            s.total,
            s.t0,
            s.nout,
            s.bound,
            s.trans,
            s.maxstor,
            AdaptiveOptions::default().atol,
            AdaptiveOptions::default().rtol,
            s.tol, s.dtmin,
            m.dynamics().name(),
            baseline.seed(),
            dependency_json,
            interactive,names(m.interactive_notes()),m.refreshes_parameter_tables(),
            m.named_sets()
                .iter()
                .map(|(name, values)| format!(
                    "{}:{{{}}}",
                    quoted(name),
                    values
                        .iter()
                        .map(|(k, v)| format!("{}:{v}", quoted(k)))
                        .collect::<Vec<_>>()
                        .join(",")
                ))
                .collect::<Vec<_>>()
                .join(",")
        );
        let mut info = Reply::json(metadata);
        for name in
            std::iter::once("T").chain(m.states().iter().chain(m.auxiliaries()).map(String::as_str))
        {
            info.columns
                .extend(name.bytes().map(|b| b.to_ascii_uppercase()));
            info.columns.push(0);
        }
        Self {
            baseline,
            model: m,
            fingerprint,
            dependency_json,
            info,
        }
    }

    pub fn configured(&self, args: &str) -> Result<Self, String> {
        let mut exp = self.baseline.clone();
        let mut parameters = Vec::new();
        let mut tokens = args.split_terminator('\0');
        while let Some(flag) = tokens.next() {
            let v = tokens.next().ok_or("missing configuration value")?;
            let (name, v) = v.split_once('=').ok_or("expected NAME=VALUE")?;
            let value = finite(v)?;
            match flag {
                "--param" => parameters.push((name, value)),
                "--initial" => exp.set_initial(name, value).map_err(|e| e.to_string())?,
                _ => return Err("configured snapshot accepts --param and --initial".into()),
            }
        }
        exp.set_parameters(parameters).map_err(|e| e.to_string())?;
        Ok(Self::from_experiment(
            self.model.clone(),
            exp,
            self.fingerprint.clone(),
        ))
    }
}

fn finite(v: &str) -> Result<f64, String> {
    v.parse::<f64>()
        .ok()
        .filter(|n| n.is_finite())
        .ok_or_else(|| format!("invalid finite number {v}"))
}

pub fn execute(
    model: &Compiled,
    op: u32,
    args: &str,
    cancel: &AtomicBool,
) -> Result<Reply, String> {
    let mut exp = model.baseline.clone();
    let mut parameters = Vec::new();
    let mut analysis_name = None;
    let mut science_args = Vec::new();
    let mut s = model.model.settings();
    let mut method = s.method.name();
    let mut options = AdaptiveOptions::default();
    let mut supplied_tolerance = false;
    let mut qualrk_tolerance = false;
    let mut storage = "bounded";
    let mut event_mode = None;
    let mut explicit_maxstor = false;
    let mut time = if op == 6 { s.t0 } else { 0.0 };
    let mut tol = 1e-10;
    let mut shooting = analysis::periodic::ShootingOptions::default();
    let mut period = None;
    let mut input = None;
    let mut output = None;
    let mut ds = None;
    let mut steps = None;
    let mut tangent = None;
    let mut tokens = args.split_terminator('\0');
    while let Some(flag) = tokens.next() {
        let v = tokens.next().ok_or("missing argument value")?;
        match flag {
            "--initial" | "--param" => {
                let (name, value) = v.split_once('=').ok_or("expected NAME=VALUE")?;
                let value = finite(value)?;
                if flag == "--initial" {
                    exp.set_initial(name, value).map_err(|e| e.to_string())?;
                } else {
                    parameters.push((name, value));
                }
            }
            "--analysis" if op == 9 && analysis_name.is_none() => analysis_name = Some(v),
            _ if op == 9 => science_args.push((flag, v)),
            "--time" if matches!(op, 1 | 6) => time = finite(v)?,
            "--tol" if matches!(op, 3 | 5) => tol = finite(v)?,
            "--period" if matches!(op, 7 | 8) => period = Some(finite(v)?),
            "--grid" if matches!(op, 7 | 8) => {
                shooting.steps = v.parse().map_err(|_| "invalid shooting grid")?
            }
            "--tol" if matches!(op, 7 | 8) => shooting.tolerance = finite(v)?,
            "--input" if op == 4 => input = Some(v),
            "--output" if op == 4 => output = Some(v),
            "--vary" if matches!(op, 5 | 8) => input = Some(v),
            "--ds" if matches!(op, 5 | 8) => ds = Some(finite(v)?),
            "--steps" if matches!(op, 5 | 8) => {
                steps = Some(v.parse().map_err(|_| "invalid branch length")?)
            }
            "--tangent" if op == 5 => {
                tangent = Some(v.split(',').map(finite).collect::<Result<Vec<_>, _>>()?)
            }
            "--dt" if op == 2 => s.dt = finite(v)?,
            "--total" if op == 2 => s.total = finite(v)?,
            "--t0" if op == 2 => s.t0 = finite(v)?,
            "--trans" if op == 2 => s.trans = finite(v)?,
            "--bound" if op == 2 => s.bound = finite(v)?,
            "--event-mode" if op == 2 => event_mode = Some(v),
            "--storage" if op == 2 && matches!(v, "bounded" | "grow") => storage = v,
            "--maxstor" if op == 2 => {
                explicit_maxstor = true;
                s.maxstor = v.parse().map_err(|_| "invalid maxstor")?;
            }
            "--nout" if op == 2 => s.nout = v.parse().map_err(|_| "invalid nout")?,
            "--tol" | "--dtmin" if op == 2 => {
                qualrk_tolerance = true;
                if flag == "--tol" {
                    s.tol = finite(v)?;
                } else {
                    s.dtmin = finite(v)?;
                }
            }
            "--atol" | "--rtol" if op == 2 => {
                supplied_tolerance = true;
                if flag == "--atol" {
                    options.atol = finite(v)?;
                } else {
                    options.rtol = finite(v)?;
                }
            }
            "--seed" if op == 2 => exp
                .set_seed(v.parse().map_err(|_| "invalid seed")?)
                .map_err(|e| e.to_string())?,
            "--method" if op == 2 => {
                if matches!(v, "bs32" | "dopri5") {
                    if model.model.settings().method == Method::Discrete {
                        return Err("adaptive method requires an ODE".into());
                    }
                    s.method = Method::Rk4;
                    method = if v == "bs32" { "bs32" } else { "dopri5" };
                } else {
                    s.method = Method::parse(v).ok_or("unknown method")?;
                    if (model.model.settings().method == Method::Discrete)
                        != (s.method == Method::Discrete)
                    {
                        return Err("cannot change between a map and a continuous ODE".into());
                    }
                    method = s.method.name();
                }
            }
            _ => return Err(format!("unknown option {flag} for operation {op}")),
        }
    }
    exp.set_parameters(parameters).map_err(|e| e.to_string())?;
    match op {
        9 => {
            let name = analysis_name.ok_or("missing --analysis operation")?;
            let report = xpplab_core::scientific_report::compute(
                &mut exp,
                &model.fingerprint,
                name,
                &science_args,
                cancel,
            )
            .map_err(|e| e.to_string())?;
            let mut result = Reply::json(report.json);
            result.status = i32::from(!report.complete);
            result.summary = report.summary;
            for name in report.columns {
                result.columns.extend(name.bytes());
                result.columns.push(0);
            }
            for row in report.rows {
                if let Some((coordinate, values)) = row.split_first() {
                    result.blocks[0].push(*coordinate);
                    result.blocks[1].extend(values);
                }
            }
            Ok(result)
        }
        7 | 8 => {
            use xpplab_core::periodic_report::{self, Branch};
            let branch = if op == 8 {
                Some(Branch {
                    parameter: input.ok_or("--vary required")?,
                    ds: ds.ok_or("--ds required")?,
                    points: steps.ok_or("--steps required")?,
                })
            } else {
                None
            };
            let report = periodic_report::solve(
                &mut exp,
                &model.fingerprint,
                period.ok_or("--period required")?,
                shooting,
                branch,
                cancel,
            )
            .map_err(|e| e.to_string())?;
            // The desktop consumes the same result as a numeric table without parsing
            // floating-point arrays from JSON. All blocks belong to this request.
            let mut r = Reply::json(report.json);
            let mut columns = Vec::new();
            match report.solution {
                periodic_report::Solution::Orbit(o) => {
                    r.summary=format!("Period {:.10} · {} · closure {:.3e} · Floquet multipliers {:?} · neutral index {}",o.period,o.stability,o.residual,o.multipliers,o.neutral_index);
                    columns.push("T".to_owned());
                    columns.extend(model.model.states().iter().cloned());
                    r.blocks[0] = o.times;
                    r.blocks[1] = o.samples.into_iter().flatten().collect();
                }
                periodic_report::Solution::Branch(b) => {
                    r.summary = format!(
                        "{} periodic solutions · {} · fold brackets {:?} · {}",
                        b.points.len(),
                        b.termination,
                        b.fold_brackets,
                        b.message.as_deref().unwrap_or("")
                    );
                    columns.push(input.unwrap().to_owned());
                    columns.push("period".to_owned());
                    for prefix in ["min_", "max_"] {
                        columns.extend(model.model.states().iter().map(|n| format!("{prefix}{n}")));
                    }
                    for p in b.points {
                        r.blocks[0].push(p.parameter);
                        r.blocks[1].push(p.period);
                        r.blocks[1].extend(p.minima);
                        r.blocks[1].extend(p.maxima);
                    }
                }
            }
            for n in columns {
                r.columns.extend(n.bytes());
                r.columns.push(0);
            }
            Ok(r)
        }
        1 => {
            let mut r = Reply::json("{}".into());
            r.blocks[0] = exp
                .rhs(time, exp.initial_values())
                .map_err(|e| e.to_string())?;
            Ok(r)
        }
        2 => {
            if method == "qualrk" {
                s.nout = 1;
            } else if qualrk_tolerance {
                return Err("--tol and --dtmin on run require method qualrk".into());
            }
            if supplied_tolerance && !matches!(method, "bs32" | "dopri5") {
                return Err("tolerances require bs32 or dopri5".into());
            }
            if s.method == Method::Discrete && s.dt.abs() != 1.0 {
                return Err("discrete maps require a unit step".into());
            }
            if storage == "grow" {
                if explicit_maxstor {
                    return Err("--maxstor and growing storage cannot be combined".into());
                }
                s = exp.growing_storage(s).map_err(|e| e.to_string())?;
            }
            let convention =
                xpplab_core::EventMode::select(model.model.dynamics(), method, event_mode)
                    .map_err(|e| e.to_string())?;
            let event_mode = convention.map_or_else(|| "null".to_owned(), |v| quoted(v.name()));
            let (run, extra) = if convention == Some(xpplab_core::EventMode::Xppaut8) {
                let h = exp
                    .source_hybrid_xppaut8(s, cancel)
                    .map_err(|e| e.to_string())?;
                (h.outcome, format!(",\"event_count\":{}", h.hits.len()))
            } else if matches!(method, "bs32" | "dopri5") {
                let a = if method == "bs32" {
                    exp.adaptive(s, options, cancel)
                } else {
                    exp.dopri5(s, options, cancel)
                }
                .map_err(|e| e.to_string())?;
                (
                    a.outcome,
                    format!(
                        ",\"atol\":{},\"rtol\":{},\"accepted_steps\":{},\"rejected_steps\":{},\"event_count\":{}",
                        options.atol, options.rtol, a.accepted, a.rejected,a.hits.len()
                    ),
                )
            } else {
                (
                    exp.run(s, cancel).map_err(|e| e.to_string())?,
                    if method == "qualrk" {
                        format!(",\"tol\":{},\"dtmin\":{}", s.tol, s.dtmin)
                    } else {
                        String::new()
                    },
                )
            };
            let completed = run.termination == Termination::Completed;
            let reason = match run.termination {
                Termination::Completed => "completed",
                Termination::Cancelled => "cancelled",
                Termination::Bound => "bound",
                Termination::NumericalFailure => "numerical_failure",
                Termination::Event(_) => "event",
                Termination::StorageLimit => "storage_limit",
            };
            let tr = run.trajectory;
            let event = match run.termination {
                Termination::Event(index) => index.to_string(),
                _ => "null".to_owned(),
            };
            let last = tr
                .times
                .last()
                .map_or_else(|| "null".into(), f64::to_string);
            let message = run.message.as_deref().map_or_else(|| "null".into(), quoted);
            let metadata=format!(concat!("{{\"protocol_version\":2,\"abi_version\":1,\"transport\":\"native\",",
                "\"source_fingerprint\":\"{}\",\"dependencies\":{{{}}},\"dynamics\":\"{}\",\"seed\":{},\"status\":\"{}\",\"message\":{},\"selected_backend\":\"rust\",",
                "\"executed_backend\":\"rust\",\"output_precision\":\"binary64\",\"evaluator\":\"{}\",\"storage\":\"{}\",\"event_mode\":{},\"method\":\"{}\",\"dt\":{},",
                "\"t0\":{},\"trans\":{},\"nout\":{},\"bound\":{},\"maxstor\":{},\"requested_endpoint\":{},",
                "\"achieved_time\":{},\"last_stored_time\":{},\"steps\":{},\"rhs_evaluations\":{},\"rows\":{},\"event\":{}{} }}"),
                model.fingerprint,model.dependency_json,model.model.dynamics().name(),exp.seed(),reason,message,if model.model.register_stats().is_some() {"register"}else{"stack"},storage,event_mode,method,s.dt,s.t0,s.trans,s.nout,s.bound,s.maxstor,run.requested_end,
                run.solver_time,last,tr.steps,tr.rhs_evaluations,tr.times.len(),event,extra);
            Ok(Reply {
                status: i32::from(!completed),
                metadata,
                blocks: [tr.times, tr.values, tr.auxiliary_values],
                summary: String::new(),
                columns: Vec::new(),
            })
        }
        3 => {
            let eq = analysis::equilibrium(&exp, exp.initial_values(), tol)
                .map_err(|e| e.to_string())?;
            let eig = eq
                .eigenvalues
                .iter()
                .map(|(r, i)| format!("[{r},{i}]"))
                .collect::<Vec<_>>()
                .join(",");
            let jac = eq
                .jacobian
                .iter()
                .map(|row| format!("[{}]", numbers(row)))
                .collect::<Vec<_>>()
                .join(",");
            Ok(Reply::json(format!("{{{},\"state\":[{}],\"iterations\":{},\"residual\":{},\"jacobian\":[{jac}],\"eigenvalues\":[{eig}],\"stability\":\"{}\"}}",
                model.provenance(),numbers(&eq.state),eq.iterations,eq.residual,eq.stability)))
        }
        4 => {
            let sys = analysis::control::linearize(
                &mut exp,
                input.ok_or("input parameter required")?,
                output.unwrap_or(&model.model.states()[0]),
            )
            .map_err(|e| e.to_string())?;
            let modes = analysis::schur::modes(&sys.a)
                .map_err(|e| e.to_string())?
                .into_iter()
                .map(|m| {
                    let vector = m.vector.as_deref().map_or_else(|| "null".into(), pairs);
                    let residual = m
                        .relative_residual
                        .map_or_else(|| "null".into(), |x| x.to_string());
                    format!(
                        r#"{{"value":[{},{}],"vector":{},"relative_residual":{}}}"#,
                        m.value.0, m.value.1, vector, residual
                    )
                })
                .collect::<Vec<_>>()
                .join(",");
            let sensitivity = sys
                .steady_sensitivity
                .as_deref()
                .map_or_else(|| "null".into(), |v| format!("[{}]", numbers(v)));
            Ok(Reply::json(format!(
                r#"{{{},"a":{},"b":[{}],"output_index":{},"controllability_rank":{},"observability_rank":{},"steady_sensitivity":{},"modes":[{}]}}"#,
                model.provenance(),
                matrix(&sys.a),
                numbers(&sys.b),
                sys.output,
                sys.controllability_rank,
                sys.observability_rank,
                sensitivity,
                modes
            )))
        }
        5 => {
            let b = analysis::branch::trace_branch(
                &mut exp,
                input.ok_or("continuation parameter required")?,
                ds.ok_or("ds required")?,
                steps.ok_or("steps required")?,
                tol,
                true,
                tangent.as_deref(),
            )
            .map_err(|e| e.to_string())?;
            let points = b
                .points
                .iter()
                .map(branch_point)
                .collect::<Vec<_>>()
                .join(",");
            let special = b
                .special
                .iter()
                .map(|p| {
                    format!(
                        r#"{{"kind":"{}","after_step":{},"bracket_width":{},"point":{}}}"#,
                        p.kind,
                        p.after_step,
                        p.bracket_width,
                        branch_point(&p.point)
                    )
                })
                .collect::<Vec<_>>()
                .join(",");
            Ok(Reply::json(format!(
                r#"{{{},"points":[{}],"special":[{}]}}"#,
                model.provenance(),
                points,
                special
            )))
        }
        6 => {
            let finite =
                analysis::jacobian(&exp, time, exp.initial_values()).map_err(|e| e.to_string())?;
            let dual = analysis::dual::jacobian(&exp, time, exp.initial_values())
                .map_err(|e| e.to_string())?;
            Ok(Reply::json(format!(
                r#"{{{},"automatic":{},"finite_difference":{}}}"#,
                model.provenance(),
                matrix(&dual),
                matrix(&finite)
            )))
        }
        _ => Err("unknown native operation".into()),
    }
}
