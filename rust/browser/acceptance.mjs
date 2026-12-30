// node acceptance.mjs <compiled Rust wasm> [C lab engine dir [C worker source dir]]
import assert from "node:assert/strict";
import { checkCycleII } from "./cycle-ii-check.mjs";
import { createServer } from "node:http";
import { copyFile, mkdir, readFile, stat } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const [binary, cAssets, cSources = cAssets] = process.argv.slice(2);
const trials = Number(process.env.BROWSER_BENCH_TRIALS || 0);
if (!Number.isInteger(trials) || trials < 0 || trials > 100 || (trials && !cAssets)) {
    throw Error("Set BROWSER_BENCH_TRIALS to 1–100 with a C browser assets directory.");
}
const require = createRequire(import.meta.url);
const browserName = process.env.BROWSER_ENGINE || "chromium";
const playwright = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const dir = path.dirname(fileURLToPath(import.meta.url));
const files = new Map(["index.html", "lab.css", "lab.mjs", "worker.mjs", "engine.mjs", "equilibrium-switch.mjs"]
    .map(name => ["/" + name, path.join(dir, name)]));
files.set("/xpplab_web.wasm", binary);
// Pages must serve exactly the files the browsers exercise. Copy only
// the Rust site, before registering the separate C comparison endpoints.
const stage = process.env.XPPLAB_STAGE_RUST_LAB;
if (stage) {
    await mkdir(stage);
    for (const [url, source] of files) {
        const target = path.join(stage, path.basename(url));
        await copyFile(source, target);
        files.set(url, target);
    }
}
if (cAssets) {
    // A built site keeps these together. CI can use the checkout's modules
    // directly alongside the generated C engine without a second copy list.
    const sources = ["worker.mjs", "models.mjs", "diagnostics.mjs", "saddle-engine.mjs", "equilibrium.mjs"];
    for (const name of [...sources, "lab_engine.mjs", "lab_engine.wasm"]) {
        // A module import failure otherwise arrives from a worker as a
        // location-free error. Name the absent artifact before launch.
        const file = path.join(sources.includes(name) ? cSources : cAssets, name);
        const info = await stat(file);
        assert.ok(info.isFile() && info.size > 0, "Empty or invalid staged asset: " + name);
        files.set("/baseline/" + name, file);
        files.set("/lab/assets/" + name, file);
    }
}
const types = { ".wasm": "application/wasm", ".mjs": "text/javascript", ".html": "text/html", ".css": "text/css" };
const server = createServer(async (req, res) => {
    try {
        const file = files.get(req.url);
        if (!file) { res.writeHead(404).end(); return; }
        const body = await readFile(file);
        res.writeHead(200, { "Content-Type": types[path.extname(file)], "Cache-Control": "public, max-age=3600" }).end(body);
    } catch { res.writeHead(500).end(); }
});
await new Promise((resolve, reject) => server.once("error", reject).listen(0, "127.0.0.1", resolve));
let browser;
try {
    browser = await playwright[browserName].launch({ executablePath: process.env.BROWSER_EXECUTABLE, headless: true });
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
    const source = await page.locator("#source").inputValue();
    const results = [];
    for (const [rate, initial] of [[.5, 1], [1.25, .75]]) {
        const model = source.replace("rate=0.5", `rate=${rate}`).replace("init x=1", `init x=${initial}`);
        await page.locator("#source").fill(model);
        assert.equal(await page.locator("#result").isHidden(), true);
        await page.locator("#run").click();
        await page.waitForFunction(() => document.querySelector("#status").textContent === "201 samples · 800 equation evaluations.");
        const csv = await page.locator("#download").evaluate(async a => (await fetch(a.href)).text());
        const [header, ...lines] = csv.trim().split("\n");
        assert.equal(header, "time,x");
        assert.equal(lines.length, 201);
        const rows = lines.map(line => line.split(",").map(Number));
        let maxAnalytical = 0, maxTimeError = 0;
        for (const [i, [t, x]] of rows.entries()) {
            maxTimeError = Math.max(maxTimeError, Math.abs(t - .01 * i));
            const exact = 3 / (1 + (3 / initial - 1) * Math.exp(-rate * t));
            maxAnalytical = Math.max(maxAnalytical, Math.abs(x - exact));
        }
        assert.ok(maxTimeError < 1e-13 && maxAnalytical < 1e-10);
        let maxC = null;
        if (cAssets) {
            // Same source, duration and RK4 settings through the production worker.
            const columns = await page.evaluate(source => new Promise((resolve, reject) => {
                const worker = new Worker("/baseline/worker.mjs", { type: "module" });
                const timeout = setTimeout(() => { worker.terminate(); reject(Error("baseline timed out")); }, 10000);
                worker.onerror = event => { clearTimeout(timeout); worker.terminate(); reject(Error(event.message)); };
                worker.onmessage = ({ data }) => {
                    clearTimeout(timeout); worker.terminate();
                    if (data.error) reject(Error(data.error)); else resolve(data.columns.map(c => Array.from(c)));
                };
                worker.postMessage({ model: "custom", source, total: "2", dt: "0.01", method: "rungekutta" });
            }), model);
            assert.equal(columns.length, 2);
            assert.equal(columns[0].length, rows.length);
            assert.equal(columns[1].length, rows.length);
            maxC = Math.max(...rows.flatMap((row, i) => row.map((v, j) => Math.abs(v - columns[j][i]))));
            // C stores every output cell as float. Require exact agreement at
            // that storage precision, independent of the analytic tolerance.
            for (const [i, row] of rows.entries()) {
                row.forEach((v, j) => assert.equal(Math.fround(v), columns[j][i]));
            }
        }
        results.push({ rate, initial, rows: rows.length, maxAnalytical, maxTimeError, maxC });
    }
    const cycleII = await checkCycleII(page, Boolean(cAssets));
    // Cancel in the same event-loop turn, before a result from the worker can arrive.
    await page.evaluate(() => { document.querySelector("#run").click(); document.querySelector("#cancel").click(); });
    assert.equal(await page.locator("#status").textContent(), "Cancelled.");
    assert.equal(await page.locator("#result").isHidden(), true);
    await page.locator("#source").fill("wiener noise\n" + source);
    await page.locator("#run").click();
    await page.waitForFunction(() => document.querySelector("#run").disabled === false);
    assert.match(await page.locator("#status").textContent(), /Wiener equations require Euler/i);
    await page.locator("#source").fill("unknown declaration\n" + source);
    await page.locator("#run").click();
    await page.waitForFunction(() => !document.querySelector("#run").disabled);
    assert.match(await page.locator("#status").textContent(), /line 1/i);
    assert.equal(await page.locator("#result").isHidden(), true);
    assert.deepEqual(errors, []);
    let timings = null;
    if (trials) {
        const fresh = await browser.newContext();
        const bench = await fresh.newPage();
        await bench.goto(page.url().replace("index.html", "lab.css"));
        timings = await bench.evaluate(async ({ source, trials }) => {
            const measurements = { rust: [], c: [] };
            const run = name => new Promise((resolve, reject) => {
                const start = performance.now();
                const worker = new Worker(name === "rust" ? "/worker.mjs" : "/baseline/worker.mjs", { type: "module" });
                const timeout = setTimeout(() => { worker.terminate(); reject(Error("benchmark timed out")); }, 10000);
                worker.onerror = event => { clearTimeout(timeout); worker.terminate(); reject(Error(event.message)); };
                worker.onmessage = ({ data }) => {
                    const elapsed = performance.now() - start;
                    clearTimeout(timeout); worker.terminate();
                    if (data.error) return reject(Error(data.error));
                    const rows = name === "rust" ? data.csv.trim().split("\n").length - 1 : data.columns[0].length;
                    if (rows !== 201) return reject(Error("incomplete trajectory"));
                    resolve(elapsed);
                };
                worker.postMessage(name === "rust" ? { source, dt: 0.01, steps: 200 } :
                    { model: "custom", source, total: "2", dt: "0.01", method: "rungekutta" });
            });
            for (let i = 0; i <= trials; i++) {
                for (const name of (i % 2 ? ["c", "rust"] : ["rust", "c"])) measurements[name].push(await run(name));
            }
            const median = values => {
                const sorted = values.slice().sort((a, b) => a - b);
                const mid = Math.floor(sorted.length / 2);
                return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
            };
            return Object.fromEntries(Object.entries(measurements).map(([name, [firstMs, ...warmMs]]) => {
                const medianMs = median(warmMs);
                return [name, { firstMs, medianMs, madMs: median(warmMs.map(x => Math.abs(x - medianMs))), warmMs }];
            }));
        }, { source, trials });
        await fresh.close();
    }
    console.log(JSON.stringify({ browser: browser.version(), results, cycleII, timings }));
} finally {
    await browser?.close();
    await new Promise(resolve => server.close(resolve));
}
