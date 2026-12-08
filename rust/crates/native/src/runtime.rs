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
}

impl Reply {
    fn json(metadata: String) -> Self {
        Self {
            status: 0,
            metadata,
            blocks: Default::default(),
            columns: Vec::new(),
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
        let m = Arc::new(
            match mode {
                0 if resources.is_empty() => Model::parse(source),
                1 => {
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
                    Model::parse_with_resources(source, &entries)
                }
                2 => {
                    use std::io::Read;
                    let root = std::path::Path::new(resources)
                        .canonicalize()
                        .map_err(|e| e.to_string())?;
                    if !root.is_dir() {
                        return Err("authorized resource root must be a directory".into());
                    }
                    Model::parse_with_resolver(source, |name| {
                        let path = root.join(name).canonicalize().map_err(|e| e.to_string())?;
                        if !path.starts_with(&root) || !path.is_file() {
                            return Err("resource outside authorized root or not a file".into());
                        }
                        let mut text = String::new();
                        std::fs::File::open(path)
                            .map_err(|e| e.to_string())?
                            .take(65537)
                            .read_to_string(&mut text)
                            .map_err(|e| e.to_string())?;
                        Ok(text)
                    })
                }
                _ => return Err("unknown resource policy".into()),
            }
            .map_err(|e| e.to_string())?,
        );
        let fingerprint = source_fingerprint(source.as_bytes());
        let dependency_json = m
            .dependencies()
            .iter()
            .map(|(k, v)| format!("{}:{}", quoted(k), quoted(v)))
            .collect::<Vec<_>>()
            .join(",");
        let s = m.settings();
        let metadata = format!(
            concat!(
                "{{\"protocol_version\":2,\"abi_version\":1,\"source_fingerprint\":\"{}\",",
                "\"states\":[{}],\"parameters\":[{}],\"auxiliaries\":[{}],\"initial\":[{}],",
                "\"parameter_values\":[{}],\"method\":\"{}\",\"dt\":{},\"total\":{},\"t0\":{},",
                "\"nout\":{},\"bound\":{},\"trans\":{},\"maxstor\":{},\"atol\":{},\"rtol\":{},",
                "\"dynamics\":\"{}\",\"seed\":{},\"dependencies\":{{{}}},\"sets\":{{{}}}}}"
            ),
            fingerprint,
            names(m.states()),
            names(m.parameters()),
            names(m.auxiliaries()),
            numbers(m.initial_values()),
            numbers(m.parameter_values()),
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
            m.dynamics().name(),
            Experiment::new(m.clone()).seed(),
            dependency_json,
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
        Ok(Self {
            model: m,
            fingerprint,
            dependency_json,
            info,
        })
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
    let mut exp = Experiment::new(model.model.clone());
    let mut s = model.model.settings();
    let mut method = s.method.name();
    let mut options = AdaptiveOptions::default();
    let mut time = if op == 6 { s.t0 } else { 0.0 };
    let mut tol = 1e-10;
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
                    exp.set_initial(name, value)
                } else {
                    exp.set_parameter(name, value)
                }
                .map_err(|e| e.to_string())?;
            }
            "--time" if matches!(op, 1 | 6) => time = finite(v)?,
            "--tol" if matches!(op, 3 | 5) => tol = finite(v)?,
            "--input" if op == 4 => input = Some(v),
            "--output" if op == 4 => output = Some(v),
            "--vary" if op == 5 => input = Some(v),
            "--ds" if op == 5 => ds = Some(finite(v)?),
            "--steps" if op == 5 => steps = Some(v.parse().map_err(|_| "invalid branch length")?),
            "--tangent" if op == 5 => {
                tangent = Some(v.split(',').map(finite).collect::<Result<Vec<_>, _>>()?)
            }
            "--dt" if op == 2 => s.dt = finite(v)?,
            "--total" if op == 2 => s.total = finite(v)?,
            "--t0" if op == 2 => s.t0 = finite(v)?,
            "--trans" if op == 2 => s.trans = finite(v)?,
            "--bound" if op == 2 => s.bound = finite(v)?,
            "--maxstor" if op == 2 => s.maxstor = v.parse().map_err(|_| "invalid maxstor")?,
            "--nout" if op == 2 => s.nout = v.parse().map_err(|_| "invalid nout")?,
            "--atol" if op == 2 => options.atol = finite(v)?,
            "--rtol" if op == 2 => options.rtol = finite(v)?,
            "--seed" if op == 2 => exp
                .set_seed(v.parse().map_err(|_| "invalid seed")?)
                .map_err(|e| e.to_string())?,
            "--method" if op == 2 => {
                if matches!(v, "bs32" | "dopri5") {
                    if model.model.settings().method == Method::Discrete {
                        return Err("adaptive method requires an ODE".into());
                    }
                    method = if v == "bs32" { "bs32" } else { "dopri5" };
                } else {
                    s.method = Method::parse(v).ok_or("unknown method")?;
                    method = s.method.name();
                }
            }
            _ => return Err(format!("unknown option {flag} for operation {op}")),
        }
    }
    match op {
        1 => {
            let mut r = Reply::json("{}".into());
            r.blocks[0] = exp
                .rhs(time, exp.initial_values())
                .map_err(|e| e.to_string())?;
            Ok(r)
        }
        2 => {
            let (run, extra) = if matches!(method, "bs32" | "dopri5") {
                let a = if method == "bs32" {
                    exp.adaptive(s, options, cancel)
                } else {
                    exp.dopri5(s, options, cancel)
                }
                .map_err(|e| e.to_string())?;
                (
                    a.outcome,
                    format!(
                        ",\"atol\":{},\"rtol\":{},\"accepted_steps\":{},\"rejected_steps\":{}",
                        options.atol, options.rtol, a.accepted, a.rejected
                    ),
                )
            } else {
                (
                    exp.run(s, cancel).map_err(|e| e.to_string())?,
                    String::new(),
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
                "\"executed_backend\":\"rust\",\"output_precision\":\"binary64\",\"method\":\"{}\",\"dt\":{},",
                "\"t0\":{},\"trans\":{},\"nout\":{},\"bound\":{},\"maxstor\":{},\"requested_endpoint\":{},",
                "\"achieved_time\":{},\"last_stored_time\":{},\"steps\":{},\"rhs_evaluations\":{},\"rows\":{},\"event\":{}{} }}"),
                model.fingerprint,model.dependency_json,model.model.dynamics().name(),exp.seed(),reason,message,method,s.dt,s.t0,s.trans,s.nout,s.bound,s.maxstor,run.requested_end,
                run.solver_time,last,tr.steps,tr.rhs_evaluations,tr.times.len(),event,extra);
            Ok(Reply {
                status: i32::from(!completed),
                metadata,
                blocks: [tr.times, tr.values, tr.auxiliary_values],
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
