import { orbit } from "./continuation-plot.mjs";

const number = x => String(Number(x.toPrecision(10)));

export function showTrial(get, attempt, es, accepted) {
    const { trial, trace, refusal } = attempt;
    const { run, start, end, seed } = trial;
    get("[data-trial]").hidden = false;
    get("[data-trial-info]").textContent = "RK4 · μ = 1 · Δt = " + run.dt + " · " + run.samples +
        (es ? " muestras. Tiempo final solicitado " : " samples. Requested end time ") +
        run.requested_end_time + (es ? ", último tiempo guardado " : ", last stored time ") + number(end[0]) + ".";
    const coordinates = row => "X = " + number(row[1]) + ", Y = " + number(row[2]);
    get("[data-trial-endpoints]").textContent = (es ? "Inicio · " : "Start · ") + coordinates(start) +
        (es ? ". Final · " : ". End · ") + coordinates(end) + ".";
    orbit(get("[data-trace]"), trace, 0, true);
    const check = get("[data-trial-check]");
    if (seed) {
        check.textContent = (es ? "Mayor diferencia entre extremos · " : "Largest endpoint gap · ") +
            number(seed.closure * 100) + (es ? "% del rango de " : "% of the range of ") + seed.variable +
            (es ? ". Error máximo relativo de la malla temporal · " : ". Largest relative time grid error · ") +
            number(seed.time_error) + (es ? ". AUTO acepta esta trayectoria como estimación inicial." :
                ". AUTO accepts this trajectory as an initial guess.");
        return;
    }
    const log = get("[data-engine-log]");
    log.hidden = false;
    log.querySelector("pre").textContent = attempt.error;
    const reason = {
        open: ["The endpoint gap exceeds 10% of the range. Try one full turn.",
            "La diferencia entre extremos supera el 10% del rango. Prueba con una vuelta completa."],
        stationary: ["The origin is stationary. Start at x = 2.00862 instead.",
            "El origen está en reposo. Empieza en x = 2.00862."],
        other: ["Inspect the original diagnostic.", "Examina el diagnóstico original."],
    };
    check.textContent = reason[refusal][es ? 1 : 0];
    get("[role=status]").textContent = (es ? "AUTO no se inició. " : "AUTO did not start. ") + check.textContent +
        (accepted ? (es ? " Se conserva el último diagrama aceptado." : " The last accepted diagram is still shown.") : "");
}

export function branchOrigin({ trial, numerics }, es) {
    return (es ? "Último diagrama aceptado · una vuelta de duración " :
        "Last accepted diagram · one turn of duration ") + number(trial.seed.period) +
        " · NTST = " + numerics.NTST + " · NCOL = " + numerics.NCOL +
        (es ? ". La primera muestra es una estimación inicial. Examina la estabilidad a partir de la segunda." :
            ". The first sample is an initial guess. Check stability from the second sample onward.");
}

export function cycleWorkflows(get, { model, settings }, point) {
    const pairs = options => Object.entries(options).map(([key, value]) => key.toLowerCase() + "=" + value);
    const initial = pairs(model.start), options = pairs(model.integration);
    const { DS, DSMAX, PARMIN, PARMAX, NPR, ...mesh } = model.numerics;
    const steps = pairs({ DS, DSMAX, PARMIN, PARMAX, NMAX: settings.limit, NPR });
    const collocation = pairs(mesh);
    const desktop = ["set " + initial.join(" "), "set option " + options.join(" "),
        "auto set " + steps.join(" "), "auto set " + collocation.join(" "),
        "auto cycle mu", "auto view " + Math.abs(point.point), "export diagram.csv auto-evidence"];
    const python = ["import xpplab as xs", "", 'with xs.load("vanderpol.ode") as m:',
        "    m.set(" + initial.join(", ") + ")", "    m.set_options(" + options.join(", ") + ")",
        "    trajectory = m.run()", '    trajectory.to_csv("trial.csv")',
        "    seed = m.auto.cycle_seed()", "    print(seed)",
        '    primary = m.auto.start("periodic", "mu",', "        " + steps.join(", ") + ",",
        "        " + collocation.join(", ") + ")",
        '    primary.to_csv("diagram.csv", evidence=True)'];
    if (point.label && !point.guess && point.type !== "MX") {
        desktop.push("auto orbit " + point.label);
        python.push("    cycle = m.auto.orbit(primary.label(" + point.label + "))", '    cycle.to_csv("orbit.csv")');
    }
    get("[data-desktop]").textContent = desktop.join("\n");
    get("[data-python]").textContent = python.join("\n");
}
