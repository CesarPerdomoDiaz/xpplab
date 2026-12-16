import { bindEquilibrium } from "./equilibrium.mjs";
import { bindNullclines } from "./nullclines.mjs";

// Field samples and downloads remain in model order. Only the displayed
// coordinates and vector components change when the user swaps the axes.
export function phaseCSV({ phaseField: { coordinates, vectors }, names }) {
    const n = coordinates.length;
    return [
        [names[1], names[2], `d${names[1]}_dt`, `d${names[2]}_dt`].join(","),
        ...vectors.map(([u, v], i) => [coordinates[i % n], coordinates[Math.floor(i / n)], u, v].join(",")),
    ].join("\n") + "\n";
}

const number = value => String(Number(value.toPrecision(6)));
const nearZero = (u, v, threshold) => Math.max(Math.abs(u), Math.abs(v)) <= threshold;
const directions = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };

function glyph(ctx, x, y, u, v, threshold, length) {
    ctx.beginPath();
    if (nearZero(u, v, threshold)) {
        ctx.arc(x, y, 3.5, 0, Math.PI * 2);
    } else {
        const size = Math.hypot(u, v), a = u / size, b = -v / size;
        const tipX = x + a * length, tipY = y + b * length;
        ctx.moveTo(x - a * length, y - b * length);
        ctx.lineTo(tipX, tipY);
        ctx.moveTo(tipX - a * 4 - b * 2.7, tipY - b * 4 + a * 2.7);
        ctx.lineTo(tipX, tipY);
        ctx.lineTo(tipX - a * 4 + b * 2.7, tipY - b * 4 - a * 2.7);
    }
    ctx.stroke();
}

function cue(es, u, v, { threshold, relativeSpan }) {
    const notes = [];
    if (!u && !v) notes.push(es ? "Derivada nula en este punto." : "Zero derivative at this sample.");
    else if (nearZero(u, v, threshold)) notes.push(es ? "Derivada casi nula en este punto." : "Near-zero derivative at this sample.");
    if (!relativeSpan) notes.push(es ? "La trayectoria guardada es constante." : "All saved states are identical.");
    else if (relativeSpan < 1e-6) notes.push(es ? "La trayectoria guardada es casi constante." : "The saved trajectory is nearly constant.");
    return notes.join(" ");
}

export function bindPhaseField(panel, { es, refresh, download, useStart }) {
    const canvas = panel.querySelector("[data-orbit]");
    const root = panel.querySelector("[data-field]");
    const toggle = root.querySelector("[data-field-toggle]");
    const nullclines = bindNullclines(root, { es, refresh, download });
    const equilibrium = bindEquilibrium(root, { es, refresh, download, useStart });
    const inspector = root.querySelector("#field-inspector");
    const error = root.querySelector("[data-field-error]");
    const useButton = root.querySelector("[data-field-use]");
    const steps = root.querySelectorAll("[data-field-key]");
    let data, selected, hit, left, bottom;

    function select(i, j) {
        const last = data.phaseField.coordinates.length - 1;
        const clamp = index => Math.min(last, Math.max(0, Math.round(index)));
        selected[left] = clamp(i);
        selected[bottom] = clamp(j);
        refresh();
    }
    function step(key) {
        if (key === "Home") {
            const center = (data.phaseField.coordinates.length - 1) / 2;
            select(center, center);
        } else {
            const [dx, dy] = directions[key];
            select(selected[left] + dx, selected[bottom] + dy);
        }
    }

    canvas.addEventListener("keydown", event => {
        if (inspector.hidden || (!Object.hasOwn(directions, event.key) && event.key !== "Home")) return;
        event.preventDefault();
        event.stopPropagation();
        step(event.key);
    });
    canvas.addEventListener("click", event => {
        if (inspector.hidden || !hit) return;
        const box = canvas.getBoundingClientRect();
        // Click also handles touch taps without interfering with normal scrolling.
        select((event.clientX - box.left - hit.x0) / hit.step,
            (hit.y0 - (event.clientY - box.top)) / hit.step);
    });
    for (const button of steps) button.addEventListener("click", () => step(button.dataset.fieldKey));
    useButton.addEventListener("click", () => useStart(selected.map(i => data.phaseField.coordinates[i])));
    root.querySelector("[data-field-csv]").addEventListener("click", () =>
        download(`${data.model}-field.csv`, phaseCSV(data), "text/csv"));

    function prepare(result, horizontal, vertical) {
        const { phaseField: field } = result;
        root.hidden = !field;
        if (data !== result) {
            if (data && data.model !== result.model) {
                toggle.checked = false;
                nullclines.reset();
            }
            data = result;
            if (field && !field.failed) selected = [0, 0].map(() => (field.coordinates.length - 1) / 2);
        }
        const same = horizontal === vertical;
        toggle.disabled = Boolean(field?.failed || same);
        error.hidden = !toggle.disabled;
        error.textContent = !toggle.disabled ? "" : field?.failed ?
            (es ? "No se pudo evaluar todo el campo. La trayectoria sigue disponible. Revisa los parámetros." :
                "The full field could not be evaluated. The trajectory is available. Check the parameters.") :
            (es ? "Elige dos ejes distintos para ver el campo." : "Choose two different axes to view the field.");
        inspector.hidden = root.hidden || !toggle.checked || toggle.disabled;
        canvas.classList.toggle("field-active", !inspector.hidden);
        if (inspector.hidden) {
            canvas.setAttribute("aria-describedby", "lab-phase");
            // Choosing the reversed axis pair temporarily gives two equal
            // axes. Preserve the completed check of this same model sample.
            nullclines.cancel();
            if (!same || root.hidden || !toggle.checked) equilibrium.cancel();
            canvas.removeAttribute("tabindex");
            return;
        }
        const curves = nullclines.prepare(result);
        const description = curves ? "lab-phase field-guide nullcline-readout" : "lab-phase field-guide";
        for (const note of root.querySelectorAll("[data-field-arrow-help], [data-field-scale]"))
            note.hidden = Boolean(curves?.isolate);
        canvas.tabIndex = 0;
        left = horizontal - 1;
        bottom = vertical - 1;
        const { coordinates, vectors, threshold } = field;
        const n = coordinates.length, last = n - 1;
        const [x, y] = [result.names[horizontal], result.names[vertical]];
        const state = selected.map(i => coordinates[i]);
        const candidate = equilibrium.prepare(result, state);
        canvas.setAttribute("aria-describedby", candidate ? description + " equilibrium-summary" : description);
        const vector = vectors[n * selected[1] + selected[0]];
        const point = [state[left], state[bottom]];
        const u = vector[left], v = vector[bottom];
        const describe = (target, text) => {
            const element = root.querySelector(`[data-field-${target}]`);
            if (element.textContent !== text) element.textContent = text;
        };
        describe("point", `${x} = ${number(point[0])} · ${y} = ${number(point[1])}`);
        describe("derivative", `d${x}/dt = ${number(u)} · d${y}/dt = ${number(v)}`);
        describe("cue", cue(es, u, v, field));
        const bound = threshold.toExponential(3);
        describe("scale", es ? `Los círculos indican que ambas derivadas tienen valor absoluto ≤ ${bound}. No determinan la estabilidad.` :
            `Circles mark samples with both absolute derivatives ≤ ${bound}. They do not determine stability.`);
        useButton.disabled = state.some(value => Math.abs(value) > 10);
        root.querySelector("[data-field-range]").hidden = !useButton.disabled;

        return {
            bounds: [coordinates[0], coordinates[last]],
            background(ctx, px, py, dark) {
                const spacing = px(coordinates[1]) - px(coordinates[0]);
                hit = { x0: px(coordinates[0]), y0: py(coordinates[0]), step: spacing };
                const resolution = root.querySelector("[data-field-resolution]");
                if (curves?.isolate) {
                    resolution.hidden = true;
                    curves.draw(ctx, px, py, left);
                    return;
                }
                let stride = 1;
                while (stride < last && spacing * stride < 23) stride *= 2;
                const visible = 1 + last / stride;
                resolution.hidden = stride === 1;
                describe("resolution", es ?
                    `Se muestran ${visible} × ${visible} flechas o círculos para evitar solapamientos. Los controles y el CSV incluyen los ${n * n} puntos.` :
                    `Showing ${visible} × ${visible} arrows or circles to avoid crowding. Controls and CSV include all ${n * n} samples.`);
                ctx.save();
                ctx.strokeStyle = dark ? "#8cbfb4" : "#44746f";
                ctx.lineWidth = 1.4;
                ctx.lineCap = "round";
                const length = Math.min(9, spacing * stride * 0.32);
                for (let j = 0; j < n; j += stride) for (let i = 0; i < n; i += stride) {
                    const d = vectors[j * n + i];
                    glyph(ctx, px(coordinates[left ? j : i]), py(coordinates[left ? i : j]),
                        d[left], d[bottom], threshold, length);
                }
                ctx.restore();
                curves?.draw(ctx, px, py, left);
            },
            foreground(ctx, px, py, dark) {
                candidate?.draw(ctx, px, py, left, dark);
                const [cx, cy] = [px(point[0]), py(point[1])];
                ctx.save();
                ctx.beginPath();
                ctx.roundRect(cx - 10.5, cy - 10.5, 21, 21, 3);
                ctx.lineWidth = 4;
                ctx.strokeStyle = dark ? "#202332" : "#ffffff";
                ctx.stroke();
                ctx.lineWidth = 2;
                ctx.strokeStyle = dark ? "#ffb386" : "#a23b00";
                ctx.stroke();
                ctx.restore();
            },
        };
    }
    function cancel() {
        nullclines.cancel();
        equilibrium.cancel();
    }
    return { prepare, cancel };
}
