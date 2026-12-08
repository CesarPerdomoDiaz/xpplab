use super::{numbers, CliResult, Options};
use std::io::Write;
use xpplab_core::{
    analysis::{branch, equilibrium, field},
    Experiment,
};

pub(super) fn execute(
    cmd: &str,
    mut exp: Experiment,
    opt: &Options,
    out: &mut impl Write,
) -> CliResult<()> {
    let tol = opt.tolerance.unwrap_or(1e-10);
    let io = |e: std::io::Error| e.to_string();
    let err = |e: xpplab_core::Error| e.to_string();
    match cmd {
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
            writeln!(out,"{{\"backend\":\"rust\",\"state\":[{}],\"iterations\":{},\"residual\":{},\"jacobian\":[{matrix}],\"eigenvalues\":[{eigen}],\"stability\":\"{}\"}}",numbers(&eq.state),eq.iterations,eq.residual,eq.stability).map_err(io)?;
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
                let roots =
                    field::scalar_nullcline(&exp, settings.t0, x, cells, tol).map_err(err)?;
                writeln!(out, "x").map_err(io)?;
                for x in roots {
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
