// An equilibrium branch ID need not identify a single continuous path.
// Use the separate, signed arms emitted by the corrector for all rendering.
const element = id => document.getElementById(id);
const local = (en, es) => element("switch-language").value === "es" ? es : en;
const sign = value => value < 0 ? "−" : "+";
const format = value => Number(value.toPrecision(7)).toString();

export const switchFields = {
    vary: ["Parameter", "Parámetro", "a"],
    candidate: ["Candidate value", "Valor candidato", "0"],
    radius: ["Search radius", "Radio de búsqueda", "0.01"],
    "parent-slope": ["Parent slope (optional)", "Pendiente de la rama inicial (opcional)", ""],
    amplitude: ["State displacement", "Desplazamiento del estado", "0.04"],
    ds: ["Arclength step", "Paso de longitud de arco", "0.025"],
    steps: ["Points per arm", "Puntos por lado", "10"],
    tol: ["Residual tolerance", "Tolerancia del residuo", "1e-10"]
};

export function describeSwitch() {
    const lang = element("switch-language").value;
    for (const id of ["scientific-controls", "switch-description", "switch-details", "switch-title",
                      "status", "measurement", "endpoint", "plot"]) element(id).lang = lang;
    element("switch-title").textContent = local("Switch equilibrium branches", "Cambio de rama de equilibrios");
    element("switch-description").textContent = local(
        "Use an equilibrium at the initial parameter. For a moving parent, enter dx/dp in state order, separated by commas. A blank slope means zero. Start near a simple real crossing. Each arm includes its corrected first point and can contain up to 12 points.",
        "Usa un equilibrio en el parámetro inicial. Si la rama inicial varía, escribe las componentes de dx/dp en orden, separadas por comas. Una pendiente vacía equivale a cero. Empieza cerca de un cruce real simple. Cada lado admite hasta 12 puntos, incluido el primer punto corregido."
    );
    for (const [key, [en, es]] of Object.entries(switchFields)) {
        const input = element("science-" + key);
        input.parentElement.firstChild.textContent = local(en, es);
        input.setAttribute("aria-describedby", "switch-description");
        input.required = key !== "parent-slope";
    }
}

export function resetSwitch() {
    element("download").textContent = "Trajectory CSV";
    element("download").download = "trajectory.csv";
    element("switch-details").hidden = true;
    element("switch-details").open = false;
    element("switch-rows").replaceChildren();
    for (const id of ["scientific-controls", "status", "measurement", "endpoint", "plot", "trajectory"]) {
        if (element("analysis").value === "switch-equilibrium") element(id).lang = element("switch-language").value;
        else element(id).removeAttribute("lang");
    }
}

function status(value) {
    const names = {
        completed: ["complete", "completo"],
        unresolved: ["unresolved", "sin resolver"],
        partial: ["partial", "parcial"],
        correction_failure: ["correction stopped", "corrección interrumpida"],
        work_limit: ["work limit", "límite de cálculo"],
        cancelled: ["cancelled", "cancelado"],
        stable: ["stable", "estable"],
        unstable: ["unstable", "inestable"],
        saddle: ["saddle", "silla"]
    };
    return local(...(names[value] ?? names.unresolved));
}

export function switchStatus(record) {
    const count = record.arms.reduce((n, arm) => n + arm.points.length, 0);
    return local("Switch", "Cambio de rama") + " · " + status(record.termination)
        + " · " + count + local(" corrected points.", " puntos corregidos.");
}

export function switchReady() {
    return local("Ready.", "Listo.");
}

export function switchComputing() {
    return local("Checking both daughter arms…", "Comprobando los dos lados de la rama nueva…");
}

export function switchProblem(message) {
    const help = [
        [/slope/, "Indica una pendiente finita por cada variable, separadas por comas."],
        [/unknown switch parameter/, "El parámetro indicado no está en el modelo."],
        [/smooth autonomous/, "Se necesita una EDO autónoma y suave con entre uno y ocho estados."],
        [/points per arm|candidate/, "Revisa el candidato, el radio, el paso y la amplitud. Usa de 1 a 12 puntos por lado."],
        [/finite|number/, "Introduce valores numéricos finitos."]
    ];
    const reason = help.find(([pattern]) => pattern.test(message))?.[1];
    return local(message, reason ?? "No se pudo calcular el cambio de rama. Revisa el modelo y los parámetros.");
}

function unresolved(record) {
    const help = {
        parent: ["Check the initial equilibrium, parent slope and isolated eigenvalue crossing.",
            "Revisa el equilibrio inicial, la pendiente y el cruce de un valor propio aislado."],
        kernel: ["Check the bracket and the strength of the crossing.",
            "Revisa el intervalo de búsqueda y la transversalidad del cruce."],
        reduction: ["The nonlinear terms did not resolve across three displacement scales.",
            "Los términos no lineales no se resolvieron en las tres escalas de desplazamiento."],
        daughter_correction: ["The corrected probes could not verify both sides.",
            "Los puntos de prueba corregidos no verificaron ambos lados."]
    };
    if (record.termination !== "unresolved") return switchStatus(record);
    return local(...help[record.stage]);
}

export function showSwitch(record) {
    const lang = element("switch-language").value;
    element("download").textContent = local("Arm data CSV", "Ramas CSV");
    element("download").download = "equilibrium-arms.csv";
    element("trajectory").lang = lang;
    element("trajectory").textContent = element("switch-title").textContent;
    if (!record.arms.length) {
        element("endpoint").textContent = local("No daughter points published.", "No se publicaron puntos de las ramas nuevas.");
        return unresolved(record) + " " + local(record.message, "El informe JSON contiene el diagnóstico completo.");
    }
    const kind = record.family === "pitchfork_like"
        ? local("Pitchfork-like crossing", "Cruce de tipo horquilla")
        : local("Transcritical-like crossing", "Cruce de tipo transcrítico");
    const messages = [kind + " · " + record.parameter + " ≈ " + format(record.critical.point.parameter) + ".",
        local("Numerical evidence at three scales. Arm sign measures departure from the parent.",
              "Evidencia numérica en tres escalas. El signo indica la separación respecto a la rama inicial.")];
    const head = element("switch-head"), body = element("switch-rows");
    element("switch-details").hidden = false;
    element("switch-summary").textContent = local("Inspect the corrected points", "Ver los puntos corregidos");
    element("switch-caption").textContent = local("Signed arms, parameter tangent and local stability",
        "Lados, componente paramétrica de la tangente y estabilidad local");
    element("switch-region").setAttribute("aria-label", element("switch-caption").textContent);
    head.replaceChildren();
    body.replaceChildren();
    for (const label of [local("Arm", "Lado"), local("Point", "Punto"), record.parameter, ...record.states,
        "d" + record.parameter + "/ds", local("Stability", "Estabilidad"), local("Residual", "Residuo")]) {
        const th = document.createElement("th");
        th.scope = "col";
        th.textContent = label;
        head.append(th);
    }
    for (const arm of record.arms) {
        messages.push(local("Arm ", "Lado ") + sign(arm.sign) + " · " +
            local("initial parameter change ", "variación inicial del parámetro ") + sign(arm.parameter_direction)
            + " · " + status(arm.termination) + ".");
        if (arm.message) messages.push(local(arm.message,
            arm.message.includes("unstable dimension")
                ? "Cambió la dimensión inestable. Se conservan los puntos válidos."
                : "Se conservan los puntos válidos. Consulta el diagnóstico en el informe JSON."));
        for (const [i, p] of arm.points.entries()) {
            const row = body.insertRow();
            for (const value of [sign(arm.sign), i + 1, format(p.parameter), ...p.state.map(format),
                format(p.tangent.at(-1)), status(p.stability), p.residual.toExponential(2)]) row.insertCell().textContent = value;
        }
    }
    return messages.join(" ");
}

export function switchGeometry(record, points, horizontal, vertical) {
    const physical = Math.max(horizontal, vertical) <= record.states.length;
    const project = p => [horizontal, vertical].map(i => i ? p.state[i-1] : p.parameter);
    const parent = physical ? record.parent.samples.map(project) : [];
    const critical = physical ? [project(record.critical.point)] : [];
    let offset = 0;
    const arms = record.arms.map(arm => {
        const start = offset;
        offset += arm.points.length;
        return {sign:arm.sign, samples:points.slice(start, offset)};
    });
    return {parent, critical, arms, extent:[...points, ...parent, ...critical]};
}

export function drawSwitch(ctx, px, py, geometry) {
    ctx.save();
    const line = (samples, color, dash) => {
        ctx.strokeStyle = ctx.fillStyle = color;
        ctx.setLineDash(dash);
        ctx.beginPath();
        samples.forEach(([x, y], i) => i ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y)));
        ctx.stroke();
        ctx.setLineDash([]);
    };
    line(geometry.parent, "#526964", [2, 4]);
    for (const [x, y] of geometry.critical) {
        ctx.beginPath();
        ctx.arc(px(x), py(y), 4, 0, 2*Math.PI);
        ctx.stroke();
    }
    for (const {sign, samples} of geometry.arms) {
        line(samples, sign < 0 ? "#934512" : "#086f63", sign < 0 ? [6, 4] : []);
        for (const [x, y] of samples) {
            if (sign < 0) ctx.fillRect(px(x)-2.5, py(y)-2.5, 5, 5);
            else {
                ctx.beginPath();
                ctx.arc(px(x), py(y), 2.8, 0, 2*Math.PI);
                ctx.fill();
            }
        }
    }
    ctx.restore();
    const caption = local("Squares mark arm − and filled circles arm +.",
        "Los cuadrados indican el lado − y los círculos llenos el lado +.");
    return caption + (geometry.parent.length ? local(" The dotted line shows the sampled parent. The open circle marks the crossing.",
        " La línea de puntos muestra la rama inicial muestreada. El círculo vacío señala el cruce.") : "");
}
