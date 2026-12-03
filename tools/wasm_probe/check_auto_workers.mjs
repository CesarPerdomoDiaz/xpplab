import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {createRequire} from "node:module";
import path from "node:path";
import {autoCase, checkContinuation, readDiagram, readSpectra} from "./auto_cases.mjs";

const [modulePath, modelPath, nodeArtifacts, modules, output, caseName] = process.argv.slice(2);
if (!output) throw new Error("Usage: check_auto_workers.mjs MODULE MODEL NODE_ARTIFACTS PLAYWRIGHT_DIR OUTPUT_DIR [lecar|period_doubling|torus]");
const fixture = autoCase(caseName);
const {chromium, firefox} = createRequire(path.resolve(modules, "package.json"))("playwright");
const expected = {};
for (const [field, extension] of Object.entries(fixture.files)) {
    expected[field] = await readFile(path.join(nodeArtifacts, `auto-wasm.${extension}`), "utf8");
}
const assets = new Map([
    ["/", ["text/html", "<!doctype html><title>AUTO worker test</title>"]],
    ["/worker.mjs", ["text/javascript", await readFile(new URL("./auto_worker.mjs", import.meta.url))]],
    ["/auto_probe.mjs", ["text/javascript", await readFile(modulePath)]],
    ["/auto_probe.wasm", ["application/wasm", await readFile(path.join(path.dirname(modulePath), "auto_probe.wasm"))]],
    ["/model.ode", ["text/plain", await readFile(modelPath)]],
]);
const server = createServer((request, response) => {
    const asset = assets.get(request.url);
    if (!asset) { response.writeHead(404).end(); return; }
    response.writeHead(200, {"Content-Type": asset[0]}).end(asset[1]);
});
const digest = text => createHash("sha256").update(text).digest("hex");

function summarize(diagram, spectra) {
    const points = readDiagram(diagram), values = readSpectra(spectra, points, fixture);
    const counts = checkContinuation(points, fixture);
    const unavailable = [], weakUnstable = [];
    for (let i = 0; i < points.length; ++i) {
        const [branch, point, , , current, , maximum, minimum, period] = points[i];
        if (values[i] === null) {
            unavailable.push([branch, point]);
            continue;
        }
        if (fixture.name !== "lecar" || branch >= 0 || !(current > .2614 && current < .2626 && period > 0)) continue;
        const excursion = maximum - minimum;
        if (!(excursion > 1e-9 && excursion < .04)) continue;
        // The corrected planar spectrum stores the phase mode first and the transverse mode second.
        const [transverse, imaginary] = values[i][1];
        assert.ok(transverse > 0);
        assert.equal(imaginary, 0);
        if (Math.abs(transverse - 1) <= 3e-7) continue;
        assert.equal(point < 0, transverse < 1, `near-Hopf sign at ${branch}, ${point}`);
        if (transverse > 1) weakUnstable.push([branch, point]);
    }
    if (fixture.name === "lecar") {
        assert.deepEqual(unavailable, [[1, 1], [-2, 1]]);
        assert.ok(weakUnstable.length > 0, "missing a signed unstable near-Hopf cycle");
        return {...counts, unavailable, weakUnstable};
    }
    return {...counts, unavailable};
}

await mkdir(output, {recursive: true});
const receipt = {
    fixture: fixture.name,
    modelSha256: digest(assets.get("/model.ode")[1]),
    wasmSha256: digest(assets.get("/auto_probe.wasm")[1]),
};
try {
    await new Promise((resolve, reject) => {
        server.once("error", reject);
        server.listen(0, "127.0.0.1", resolve);
    });
    for (const [name, engine, options] of [["chrome", chromium, {channel: "chrome"}], ["firefox", firefox, {}]]) {
        const browser = await engine.launch(options);
        try {
            const page = await browser.newPage();
            await page.goto(`http://127.0.0.1:${server.address().port}/`);
            const result = await page.evaluate(config => new Promise((resolve, reject) => {
                const worker = new Worker("./worker.mjs", {type: "module"});
                const timer = setTimeout(() => { worker.terminate(); reject(new Error("AUTO worker exceeded 120 s")); }, 120_000);
                worker.onerror = event => { clearTimeout(timer); worker.terminate(); reject(new Error(event.message)); };
                worker.onmessage = ({data}) => {
                    clearTimeout(timer);
                    worker.terminate();
                    if (data.error) reject(new Error(data.error));
                    else resolve(data);
                };
                worker.postMessage(config);
            }), {args: fixture.args, files: fixture.files});
            const hashes = {};
            for (const [field, extension] of Object.entries(fixture.files)) {
                await writeFile(path.join(output, `auto-${name}.${extension}`), result[field]);
                assert.ok(result[field] === expected[field], `${name} ${field} differs from Node WASM`);
                hashes[`${field}Sha256`] = digest(result[field]);
            }
            receipt[name] = {version: browser.version(), ...hashes, ...summarize(result.diagram, result.spectra)};
            console.log(`${name} matched Node WASM on ${fixture.name} for ${receipt[name].periodicRows} periodic rows`);
        } finally {
            await browser.close();
        }
    }
    await writeFile(path.join(output, "browser-auto.json"), JSON.stringify(receipt, null, 2) + "\n");
} finally {
    await new Promise(resolve => server.close(resolve));
}
