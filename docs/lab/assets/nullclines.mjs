// Native segments remain in model order. Axis swaps affect display only.
export function nullclineCSV(names, grid, curves) {
    const [, x, y] = names;
    const rows = [`component,cells,${x}1,${y}1,${x}2,${y}2,f_start,f_mid,f_end`];
    for (const [k, curve] of curves.entries()) {
        for (const line of curve.segments) rows.push([names[k + 1], grid, ...line].join(","));
    }
    return rows.join("\n") + "\n";
}

function paint(ctx, px, py, left, colors, curves) {
    ctx.save();
    ctx.lineWidth = 2;
    ctx.lineCap = "round";
    for (const [k, {segments}] of curves.entries()) {
        ctx.strokeStyle = ctx.fillStyle = colors[k];
        ctx.beginPath();
        let spacing = 0;
        for (const segment of segments) {
            const x1 = px(segment[left]), y1 = py(segment[1 - left]);
            const x2 = px(segment[left + 2]), y2 = py(segment[3 - left]);
            // Never infer continuity across cells skipped by XPPAUT.
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            spacing -= Math.hypot(x2 - x1, y2 - y1);
            if (k && spacing <= 0) {
                ctx.save();
                ctx.translate((x1 + x2) / 2, (y1 + y2) / 2);
                ctx.rotate(Math.PI / 4);
                ctx.fillRect(-2.2, -2.2, 4.4, 4.4);
                ctx.restore();
                spacing = 22;
            }
        }
        ctx.stroke();
    }
    ctx.restore();
}

function describe(name, k, curve, es) {
    const style = es ? (k ? "línea con rombos" : "línea continua") : (k ? "line with diamonds" : "plain line");
    const count = curve.segments.length;
    const title = `d${name}/dt = 0 (${style})`;
    if (!count) return title + (es ? " · Sin segmentos en esta malla." : " · No segments on this mesh.");
    const residual = curve.peak.toExponential(3);
    return es ?
        `${title} · ${count} segmentos, ${curve.boundary} en el borde · residuo ≈ ${residual}` :
        `${title} · ${count} segments, ${curve.boundary} touching the boundary · residual ≈ ${residual}`;
}

function caution(names, curves, es) {
    const notices = [];
    for (const [k, {zeroVertices, alternating, collapsed, duplicate}] of curves.entries()) {
        if (zeroVertices || alternating || collapsed || duplicate) notices.push(es ?
            `${names[k + 1]} · ${zeroVertices} vértices nulos, ${alternating} celdas con signos alternos, ${collapsed} segmentos de longitud nula y ${duplicate} repetidos.` :
            `${names[k + 1]} · ${zeroVertices} zero vertices, ${alternating} alternating-sign cells, ${collapsed} zero-length and ${duplicate} duplicate segments.`);
    }
    if (!notices.length) return "";
    return (es ? "Puede haber huecos o repeticiones. " : "Gaps or duplicates are possible. ") + notices.join(" ");
}

export function bindNullclines(root, { es, refresh, download }) {
    const toggle = root.querySelector("[data-null-toggle]");
    const panel = root.querySelector("#nullcline-inspector");
    const mesh = panel.querySelector("[data-null-grid]");
    const isolate = panel.querySelector("[data-null-isolate]");
    const status = panel.querySelector("[data-null-status]");
    const measures = panel.querySelector("[data-null-measures]");
    const warning = panel.querySelector("[data-null-caution]");
    const button = panel.querySelector("[data-null-csv]");
    let worker, timer, source, grid, curves;

    function stop() {
        clearTimeout(timer);
        worker?.terminate();
        worker = undefined;
    }

    function cancel() {
        stop();
        source = curves = undefined;
        button.disabled = true;
        measures.hidden = true;
        panel.hidden = true;
    }

    function reset() {
        cancel();
        toggle.checked = isolate.checked = false;
        mesh.value = "95";
    }

    function failed() {
        stop();
        status.textContent = es ?
            "No se pudieron evaluar las dos nulclinas. Prueba la otra malla. La trayectoria y el campo siguen disponibles." :
            "Both nullclines could not be evaluated. Try the other mesh. The field and trajectory remain available.";
    }

    function request(result, cells) {
        cancel();
        panel.hidden = false;
        source = result;
        grid = cells;
        status.textContent = es ? "Calculando nulclinas con XPPAUT…" : "Computing nullclines with XPPAUT…";
        try {
            const current = new Worker(new URL("./worker.mjs", import.meta.url), { type: "module" });
            worker = current;
            timer = setTimeout(() => { if (worker === current) failed(); }, 8000);
            current.onerror = () => { if (worker === current) failed(); };
            current.onmessage = ({ data }) => {
                if (worker !== current) return;
                if (data.error || data.curves?.length !== 2) return failed();
                stop();
                curves = data.curves;
                status.textContent = "";
                measures.hidden = false;
                measures.querySelector("[data-null-first]").textContent = describe(source.names[1], 0, curves[0], es);
                measures.querySelector("[data-null-second]").textContent = describe(source.names[2], 1, curves[1], es);
                warning.textContent = caution(source.names, curves, es);
                warning.hidden = !warning.textContent;
                button.disabled = !curves.some(c => c.segments.length);
                refresh();
            };
            const { coordinates } = result.phaseField;
            current.postMessage({ ...result.settings, nullclines: { grid, lo: coordinates[0], hi: coordinates.at(-1) } });
        } catch { failed(); }
    }

    button.addEventListener("click", () => download(`${source.model}-nullclines-${grid}.csv`,
        nullclineCSV(source.names, grid, curves), "text/csv"));

    function prepare(result) {
        if (!toggle.checked) {
            cancel();
            return;
        }
        if (source !== result || grid !== Number(mesh.value)) request(result, Number(mesh.value));
        if (!curves) return;
        const style = getComputedStyle(measures);
        const colors = ["--null-first", "--null-second"].map(key => style.getPropertyValue(key).trim());
        return {
            isolate: isolate.checked,
            draw: (ctx, px, py, left) => paint(ctx, px, py, left, colors, curves),
        };
    }
    return { prepare, reset, cancel };
}
