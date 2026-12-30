// A bounded, independent exercise. Never read or replace the learner's
// editable equations, simulation results, model selection or downloads.
export function bindSaddle(panel, es, download) {
    if (!panel) return;
    const find = id => panel.querySelector(id);
    const select = find("#saddle-case"), trace = find("[data-trace]");
    const side = find("#saddle-side"), slider = find("#saddle-index");
    const results = find("[data-results]"), verdict = find("[data-verdict]");
    const diagnostic = find("[data-error]"), explorer = find("[data-explorer]");
    const pick = (en, spanish) => es ? spanish : en;
    const kind = branch => branch.kind === "stable" ? pick("Stable", "Estable") : pick("Unstable", "Inestable");
    const predictions = {
        tilted: pick("Which line through the origin will the growing branch follow?",
            "¿Qué recta que pasa por el origen seguirá la rama que crece?"),
        flip: pick("Will the sign of Y change on every iteration? Which direction grows?",
            "¿Cambiará de signo Y en cada iteración? ¿En qué dirección aumenta la distancia al origen?"),
        bounded: pick("With BOUND = 0.00045, which branches will stop first?",
            "Con BOUND igual a 0,00045, ¿qué ramas se detendrán primero?"),
        neutral: pick("Can a pair of purely imaginary eigenvalues give the two directions of a saddle?",
            "¿Pueden dos valores propios imaginarios puros dar las dos direcciones de un punto de silla?"),
    };
    const number = x => Number.isFinite(x) ? String(+x.toPrecision(8)).replace(".", es ? "," : ".") : "—";
    const paths = {
        tilted: pick("Y = 0 grows forwards. The two traces along 3X + 4Y = 0 use negative time.",
            "En Y = 0 la distancia crece hacia el futuro. Las dos ramas en 3X + 4Y = 0 usan tiempo negativo."),
        flip: pick("Each step doubles |Y| and reverses its sign. Only the two forward branches are available. Tracing the stable direction outwards needs an inverse map.",
            "Cada paso duplica |Y| y cambia su signo. Solo se calculan las dos ramas hacia el futuro. Para seguir la dirección estable hacia afuera hace falta la aplicación inversa."),
        bounded: pick("Only the stored prefix of each branch is shown. BOUND stops a run before storing the first point outside the limit.",
            "Solo se muestra el tramo guardado de cada rama. BOUND detiene la integración antes de guardar el primer punto que supera el límite."),
        neutral: pick("Both real parts are zero. The test leaves stability unresolved and returns no saddle directions.",
            "Las dos partes reales son cero. El criterio deja la estabilidad sin determinar y no devuelve direcciones de silla."),
    };
    let worker, timer, study;
    const coordinate = () => study.discrete ? "n" : "t";
    const branchName = branch => kind(branch) + " " + branch.side + " · " +
        (branch.kind === "stable" ? pick("backward", "hacia el pasado") : pick("forward", "hacia el futuro"));

    function reset() {
        clearTimeout(timer);
        worker?.terminate();
        worker = study = null;
        results.hidden = diagnostic.hidden = true;
        diagnostic.open = find("[data-details]").open = false;
        trace.removeAttribute("aria-disabled");
        verdict.textContent = "";
        delete verdict.dataset.warning;
        find("[data-prediction]").textContent = predictions[select.value];
    }

    function fail(message) {
        reset();
        verdict.dataset.warning = "";
        verdict.textContent = pick("The trace failed. Try again or choose another experiment.",
            "No se pudieron calcular las ramas. Vuelve a intentarlo o elige otro experimento.");
        diagnostic.hidden = false;
        find("[data-error] pre").textContent = message;
    }

    function traceBranches() {
        if (worker) return;
        reset();
        trace.setAttribute("aria-disabled", "true");
        verdict.textContent = pick("Checking the equilibrium…", "Comprobando el equilibrio…");
        try {
            const active = new Worker(new URL("./worker.mjs", import.meta.url), { type: "module" });
            worker = active;
            timer = setTimeout(() => fail("Saddle worker timed out."), 12000);
            active.onerror = event => {
                if (active === worker) fail(event.message || "Worker could not start.");
            };
            active.onmessage = ({ data }) => {
                if (active !== worker) return;
                clearTimeout(timer);
                active.terminate();
                worker = null;
                trace.removeAttribute("aria-disabled");
                if (data.error || data.scenario !== select.value) return fail(data.error || "Unexpected model.");
                study = data;
                render();
            };
            active.postMessage({ saddle: select.value });
        } catch (error) { fail(error.message); }
    }

    function stop(branch) {
        const d = branch.diagnostics, label = d.status === "bound" ? pick("Stopped at BOUND", "Límite BOUND") :
            d.status === "completed" ? pick("Completed", "Completa") : pick("Stopped early", "Se detuvo antes del final");
        return label + " · " + d.samples + pick(" samples. ", " muestras. ") +
            pick("Last saved ", "Última muestra ") + coordinate() + " = " + number(d.last_sample_time) +
            pick(", solver stop ", ", parada del integrador ") + number(d.solver_time) +
            pick(", requested end ", ", final solicitado ") + number(d.requested_end_time) + ".";
    }

    function render() {
        const { scenario, discrete, equilibrium: eq, branches, outcome } = study;
        const { checks, checked } = eq;
        if (outcome !== "completed") verdict.dataset.warning = "";
        verdict.textContent = outcome === "completed" ? pick("Completed", "Cálculo completo") :
            outcome === "partial" ? pick("Partial result", "Resultado parcial") : pick("Unresolved", "Sin determinar");
        verdict.textContent += " · " + branches.length + pick(" branches", " ramas");
        const values = checked.real.map((v, i) => checked.imag[i] ?
            number(v) + (checked.imag[i] > 0 ? " + " : " − ") + number(Math.abs(checked.imag[i])) + "i" : number(v));
        find("[data-spectrum]").textContent = pick("Origin ", "Origen ") + "(0, 0) · " +
            (discrete ? pick("multipliers ", "multiplicadores ") : pick("eigenvalues ", "valores propios ")) +
            values.join(pick(" and ", " y ")) + ".";
        find("[data-meaning]").textContent = outcome === "unresolved" && scenario !== "neutral" ?
            pick("At least one starting pair or direction could not be resolved. Check the diagnostics.",
                "No se pudo distinguir algún par de puntos iniciales o alguna dirección. Consulta el diagnóstico.") :
            paths[scenario];
        find("[data-evidence]").textContent = "API " + eq.apiVersion + " · " +
            pick("residual ", "residuo ") + number(checks.residualInf) + pick(" · margin ", " · margen ") +
            number(checks.minimumMargin) + pick(" · uncertainty band ", " · banda de incertidumbre ") +
            number(checks.neutralBand) + pick(" · flags ", " · indicadores ") + checks.flags;
        find("[data-branches]").replaceChildren(...branches.map(branch => {
            const li = document.createElement("li");
            li.textContent = branchName(branch) + ". " + stop(branch);
            if (!branch.diagnostics.pair_visible)
                li.textContent += pick(" The starting offsets are unresolved at output precision.",
                    " La precisión de salida no permite distinguir los desplazamientos iniciales.");
            return li;
        }));
        find("[data-command]").textContent = "python saddle.py saddle-" + scenario + ".json";
        find('[data-download="csv"]').disabled = !branches.length;
        explorer.hidden = !branches.length;
        if (branches.length) {
            side.replaceChildren(...branches.map((b, i) => new Option(branchName(b), i)));
            selectBranch();
        }
        results.hidden = false;
    }

    function selectBranch() {
        const { rows } = study.branches[+side.value];
        slider.max = rows.length - 1;
        slider.value = 0;
        showPoint();
    }

    function showPoint() {
        const branch = study.branches[+side.value], i = +slider.value;
        const [t, x, y] = branch.rows[i];
        const description = (i + 1) + "/" + branch.rows.length + " · " + coordinate() + " = " + number(t) +
            " · X = " + number(x) + " · Y = " + number(y);
        find("#saddle-point").textContent = description;
        slider.setAttribute("aria-valuetext", description);
        find("[data-stop]").textContent = stop(branch);
        draw(find("svg"), study.branches, study.discrete, branch, i, number);
        find("#saddle-legend").textContent = (study.discrete ?
            pick("Isolated dots show iterates. ", "Los puntos separados indican iteraciones. ") :
            pick("Solid lines grow forwards. Dashed lines grow backwards. ",
                "Las líneas continuas crecen hacia el futuro y las discontinuas hacia el pasado. ")) +
            pick("Squares mark starts. The ring marks the selected sample.",
                "Los cuadrados marcan el inicio y el círculo señala la muestra elegida.");
    }

    select.onchange = reset;
    trace.onclick = traceBranches;
    side.onchange = selectBranch;
    slider.oninput = showPoint;
    find('[data-download="json"]').onclick = () => download(
        "saddle-" + study.scenario + ".json", JSON.stringify(study, null, 2) + "\n", "application/json");
    find('[data-download="ode"]').onclick = () => download("saddle-" + study.scenario + ".ode", study.source, "text/plain");
    find('[data-download="csv"]').onclick = () => {
        const rows = ["kind,side,status,T,X,Y"];
        for (const b of study.branches)
            for (const row of b.rows) rows.push([b.kind, b.side, b.diagnostics.status, ...row].join(","));
        download("saddle-" + study.scenario + ".csv", rows.join("\n") + "\n", "text/csv");
    };
    reset();
    panel.hidden = false;
}

// Equal scales on the two axes preserve slopes. A line between successive
// map samples would suggest a trajectory that crosses the equilibrium.
function draw(svg, branches, discrete, selected, index, number) {
    const radius = Math.max(...branches.flatMap(b => b.rows.flatMap(([, x, y]) => [Math.abs(x), Math.abs(y)]))) || 1;
    const project = ([, x, y]) => [150 + 118 * x / radius, 150 - 118 * y / radius];
    const add = (tag, cls, attrs) => {
        const node = document.createElementNS(svg.namespaceURI, tag);
        node.setAttribute("class", cls);
        for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
        svg.append(node);
        return node;
    };
    svg.replaceChildren();
    add("path", "axis", { d: "M20 150H280M150 20V280M32 146v8M268 146v8M146 32h8M146 268h8" });
    add("text", "", { x: 284, y: 154 }).textContent = "X";
    add("text", "", { x: 146, y: 15 }).textContent = "Y";
    add("text", "", { x: 271, y: 169, "text-anchor": "end" }).textContent = number(radius);
    add("text", "", { x: 159, y: 35 }).textContent = number(radius);
    for (const b of branches) {
        const points = b.rows.map(project);
        if (discrete) {
            for (const [cx, cy] of points) add("circle", "iterate", { cx, cy, r: 4 });
        } else {
            add("polyline", "flow " + b.kind, { points: points.join(" ") });
        }
        const [x, y] = points[0];
        add("rect", "start", { x: x - 4, y: y - 4, width: 8, height: 8 });
    }
    const [cx, cy] = project(selected.rows[index]);
    add("circle", "point", { cx, cy, r: 8 });
}
