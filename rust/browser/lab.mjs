const byId = id => document.getElementById(id);
let active = null, timer = null, rows = [], columns = [], downloadUrl = null;

function finish(message) {
    active?.terminate();
    active = null;
    clearTimeout(timer);
    byId("run").disabled = false;
    byId("cancel").disabled = true;
    byId("status").textContent = message;
}

function clearResult() {
    byId("result").hidden = true;
    rows = [];
    columns = [];
    if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    downloadUrl = null;
    byId("download").removeAttribute("href");
}

function draw() {
    if (!rows.length) return;
    const i = Number(byId("state").value);
    const canvas = byId("plot"), ratio = devicePixelRatio || 1;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext("2d");
    ctx.scale(ratio, ratio);
    const values = rows.map(row => row[i]), lo = Math.min(...values), hi = Math.max(...values);
    const t0 = rows[0][0], t1 = rows.at(-1)[0], left = 58, right = w - 12, top = 16, bottom = h - 36;
    ctx.strokeStyle = "#99afab";
    ctx.beginPath(); ctx.moveTo(left, top); ctx.lineTo(left, bottom); ctx.lineTo(right, bottom); ctx.stroke();
    ctx.font = "12px system-ui"; ctx.fillStyle = "#27443f"; ctx.textAlign = "right";
    ctx.fillText(hi.toPrecision(4), left - 5, hi === lo ? (top + bottom) / 2 : top + 5);
    if (lo !== hi) ctx.fillText(lo.toPrecision(4), left - 5, bottom);
    ctx.fillText(t1.toPrecision(4), right, bottom + 16); ctx.textAlign = "left";
    ctx.fillText(t0.toPrecision(4), left, bottom + 16); ctx.textAlign = "center"; ctx.fillText("Time", (left + right) / 2, h - 2);
    ctx.strokeStyle = "#086f63"; ctx.lineWidth = 2; ctx.beginPath();
    function fraction(value, low, high) {
        if (low === high) return .5;
        const width = high - low;
        if (Number.isFinite(width)) return (value - low) / width;
        return (value / 2 - low / 2) / (high / 2 - low / 2);
    }
    rows.forEach(([t], j) => {
        const x = left + fraction(t, t0, t1) * (right - left);
        const y = bottom - fraction(values[j], lo, hi) * (bottom - top);
        if (j === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    const summary = `${columns[i]} at time ${t1.toPrecision(6)} = ${values.at(-1).toPrecision(8)}.`;
    byId("endpoint").textContent = summary;
    canvas.setAttribute("aria-label", `Time series of ${columns[i]}. ${summary}`);
}

const form = document.querySelector("form");
form.addEventListener("input", () => {
    clearResult();
    finish("Ready.");
});
form.addEventListener("submit", event => {
    event.preventDefault();
    if (active) return;
    clearResult();
    const source = byId("source").value, dt = byId("dt").valueAsNumber, steps = byId("steps").valueAsNumber;
    if (new TextEncoder().encode(source).length > 16384) return finish("Source exceeds 16 KiB.");
    const worker = new Worker("./worker.mjs", { type: "module" });
    active = worker;
    byId("run").disabled = true; byId("cancel").disabled = false;
    byId("status").textContent = "Integrating…";
    timer = setTimeout(() => finish("The simulation reached its 10-second time limit."), 10000);
    worker.onerror = event => { if (active === worker) finish(event.message || "Worker failed."); };
    worker.onmessage = ({ data }) => {
        if (active !== worker) return;
        if (data.error) return finish(data.error);
        const [header, ...records] = data.csv.trimEnd().split("\n");
        rows = records.map(line => line.split(",").map(Number));
        columns = header.split(",");
        byId("state").replaceChildren(...columns.slice(1).map((name, i) => new Option(name, String(i + 1))));
        downloadUrl = URL.createObjectURL(new Blob([data.csv], { type: "text/csv" }));
        byId("download").href = downloadUrl;
        byId("result").hidden = false;
        draw();
        finish(`${rows.length} samples · ${data.rhsEvaluations} equation evaluations.`);
    };
    worker.postMessage({ source, dt, steps });
});
byId("cancel").onclick = () => finish("Cancelled.");
byId("state").onchange = draw;
window.addEventListener("resize", draw);
