use super::{numbers, CliResult, Options};
use std::io::Write;
use xpplab_core::{
    analysis::{branch, control, equilibrium, field, schur},
    Experiment,
};

pub(super) fn execute(
    cmd: &str,
    mut exp: Experiment,
    opt: &Options,
    fingerprint: &str,
    out: &mut impl Write,
) -> CliResult<()> {
    let tol = opt.tolerance.unwrap_or(1e-10);
    let io = |e: std::io::Error| e.to_string();
    let err = |e: xpplab_core::Error| e.to_string();
    let dependencies = super::dependency_json(exp.model());
    let provenance = format!(
        r#""backend":"rust","source_sha256":"{fingerprint}","dependencies":{{{dependencies}}}"#
    );
    match cmd {
        "branch-report" => {
            let b = branch::trace_branch(
                &mut exp,
                opt.vary.as_deref().ok_or("--vary PARAMETER required")?,
                opt.ds.ok_or("--ds required")?,
                opt.steps.ok_or("--steps required")?,
                tol,
                true,
                opt.tangent.as_deref(),
            )
            .map_err(err)?;
            let records = b
                .points
                .iter()
                .map(point_json)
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
                        point_json(&p.point)
                    )
                })
                .collect::<Vec<_>>()
                .join(",");
            writeln!(
                out,
                r#"{{{provenance},"points":[{records}],"special":[{special}]}}"#
            )
            .map_err(io)?;
        }
        "linearize" | "place-poles" | "lqr" | "root-locus" => {
            let output = opt
                .output
                .clone()
                .unwrap_or_else(|| exp.model().states()[0].clone());
            let sys = control::linearize(
                &mut exp,
                opt.input.as_deref().ok_or("--input PARAMETER required")?,
                &output,
            )
            .map_err(err)?;
            let values = opt.values.as_deref().unwrap_or(&[]);
            let modes_json = |m: &[Vec<f64>]| -> CliResult<String> {
                let modes = schur::modes(m).map_err(err)?;
                Ok(format!(
                    "[{}]",
                    modes
                        .into_iter()
                        .map(|v| {
                            let vector = v.vector.as_deref().map_or_else(|| "null".into(), pairs);
                            let residual = v
                                .relative_residual
                                .map_or_else(|| "null".into(), |x| x.to_string());
                            format!(
                                r#"{{"value":[{},{}],"vector":{},"relative_residual":{}}}"#,
                                v.value.0, v.value.1, vector, residual
                            )
                        })
                        .collect::<Vec<_>>()
                        .join(",")
                ))
            };
            let extra = match cmd {
                "linearize" => String::new(),
                "place-poles" => {
                    let k = sys.place_poles(values).map_err(err)?;
                    format!(
                        r#","gain":[{}],"closed_loop":{}"#,
                        numbers(&k),
                        modes_json(&sys.closed_loop(&k).map_err(err)?)?
                    )
                }
                "lqr" => {
                    let q = if values.is_empty() {
                        vec![1.; sys.b.len()]
                    } else {
                        values.to_vec()
                    };
                    let (k, p, residual) = sys.lqr(&q, opt.weight.unwrap_or(1.)).map_err(err)?;
                    format!(
                        r#","gain":[{}],"riccati":{},"residual":{},"closed_loop":{}"#,
                        numbers(&k),
                        matrix(&p),
                        residual,
                        modes_json(&sys.closed_loop(&k).map_err(err)?)?
                    )
                }
                _ => {
                    if values.is_empty() || values.len() > 256 {
                        return Err("root-locus needs 1 to 256 gains".into());
                    }
                    let mut rows = Vec::new();
                    for gain in values {
                        let mut k = vec![0.; sys.b.len()];
                        k[sys.output] = *gain;
                        rows.push(format!(
                            r#"{{"gain":{gain},"modes":{}}}"#,
                            modes_json(&sys.closed_loop(&k).map_err(err)?)?
                        ));
                    }
                    format!(r#","locus":[{}]"#, rows.join(","))
                }
            };
            let sensitivity = sys
                .steady_sensitivity
                .as_ref()
                .map_or_else(|| "null".into(), |v| format!("[{}]", numbers(v)));
            writeln!(out,r#"{{{provenance},"a":{},"b":[{}],"output_index":{},"controllability_rank":{},"observability_rank":{},"steady_sensitivity":{sensitivity},"modes":{}{extra}}}"#,
                matrix(&sys.a),numbers(&sys.b),sys.output,sys.controllability_rank,sys.observability_rank,modes_json(&sys.a)?).map_err(io)?;
        }
        "jacobian" => {
            let time = opt.time.unwrap_or(exp.model().settings().t0);
            let finite =
                xpplab_core::analysis::jacobian(&exp, time, exp.initial_values()).map_err(err)?;
            let automatic = xpplab_core::analysis::dual::jacobian(&exp, time, exp.initial_values())
                .map_err(err)?;
            writeln!(
                out,
                r#"{{{provenance},"automatic":{},"finite_difference":{}}}"#,
                matrix(&automatic),
                matrix(&finite)
            )
            .map_err(io)?;
        }
        "equilibrium" => {
            let eq = equilibrium(&exp, exp.initial_values(), tol).map_err(err)?;
            let matrix = eq
                .jacobian
                .iter()
                .map(|r| format!("[{}]", numbers(r)))
                .collect::<Vec<_>>()
                .join(",");
            let eigen = eq
                .eigenvalues
                .iter()
                .map(|(r, i)| format!("[{r},{i}]"))
                .collect::<Vec<_>>()
                .join(",");
            writeln!(out,"{{{provenance},\"state\":[{}],\"iterations\":{},\"residual\":{},\"jacobian\":[{matrix}],\"eigenvalues\":[{eigen}],\"stability\":\"{}\"}}",numbers(&eq.state),eq.iterations,eq.residual,eq.stability).map_err(io)?;
        }
        "branch" => {
            let parameter = opt.vary.as_deref().ok_or("--vary PARAMETER required")?;
            let points = branch::continue_equilibria(
                &mut exp,
                parameter,
                opt.ds.ok_or("--ds required")?,
                opt.steps.ok_or("--steps required")?,
                tol,
            )
            .map_err(err)?;
            writeln!(
                out,
                "step,parameter,{},residual,corrector_iterations,stability",
                exp.model().states().join(",")
            )
            .map_err(io)?;
            for (i, p) in points.iter().enumerate() {
                writeln!(
                    out,
                    "{i},{},{},{},{},{}",
                    p.parameter,
                    numbers(&p.equilibrium.state),
                    p.equilibrium.residual,
                    p.corrector_iterations,
                    p.equilibrium.stability
                )
                .map_err(io)?;
            }
        }
        _ => {
            let settings = exp.model().settings();
            if settings.method == xpplab_core::Method::Discrete {
                return Err(
                    "direction fields and nullclines require a continuous vector field".into(),
                );
            }
            let x = opt.x.ok_or("--x MIN,MAX required")?;
            let cells = opt.cells.unwrap_or(32);
            if cmd == "nullclines" && exp.initial_values().len() == 1 {
                let scan = field::scan_scalar(&exp, settings.t0, x, cells, tol).map_err(err)?;
                writeln!(out, "x").map_err(io)?;
                for [lo, hi] in scan.unresolved_crossings {
                    eprintln!("unresolved sign change in [{lo}, {hi}]");
                }
                for x in scan.unresolved_zeros {
                    eprintln!("zero sample at {x} lacks evidence of an isolated continuous root");
                }
                for (x, f) in scan.possible_contacts {
                    eprintln!("unconfirmed contact near {x} with residual {f}");
                }
                for x in scan.roots {
                    writeln!(out, "{x}").map_err(io)?;
                }
            } else {
                let field = field::planar_field(
                    &exp,
                    settings.t0,
                    x,
                    opt.y.ok_or("--y MIN,MAX required")?,
                    cells,
                )
                .map_err(err)?;
                if cmd == "field" {
                    writeln!(out, "x,y,dx,dy").map_err(io)?;
                    for ([x, y], [dx, dy]) in field.vectors {
                        writeln!(out, "{x},{y},{dx},{dy}").map_err(io)?;
                    }
                } else {
                    writeln!(out, "component,kind,x1,y1,x2,y2,x3,y3").map_err(io)?;
                    for (i, [x, y], [u, v]) in field.segments {
                        writeln!(out, "{},segment,{x},{y},{u},{v},,", exp.model().states()[i])
                            .map_err(io)?;
                    }
                    for (i, [[x, y], [u, v], [p, q]]) in field.flat_triangles {
                        writeln!(
                            out,
                            "{},flat_triangle,{x},{y},{u},{v},{p},{q}",
                            exp.model().states()[i]
                        )
                        .map_err(io)?;
                    }
                }
            }
        }
    }
    Ok(())
}
fn matrix(v: &[Vec<f64>]) -> String {
    format!(
        "[{}]",
        v.iter()
            .map(|r| format!("[{}]", numbers(r)))
            .collect::<Vec<_>>()
            .join(",")
    )
}
fn pairs(v: &[(f64, f64)]) -> String {
    format!(
        "[{}]",
        v.iter()
            .map(|(r, i)| format!("[{r},{i}]"))
            .collect::<Vec<_>>()
            .join(",")
    )
}
fn point_json(p: &branch::BranchPoint) -> String {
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
