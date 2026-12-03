import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {createRequire} from "node:module";
import path from "node:path";

const [modulePath, modelPath, nodeArtifacts, modules, output] = process.argv.slice(2);
if (!output) throw new Error("Usage: check_auto_workers.mjs AUTO_PROBE_MJS LECAR_ODE NODE_ARTIFACTS PLAYWRIGHT_DIR OUTPUT_DIR");
const {chromium, firefox} = createRequire(path.resolve(modules, "package.json"))("playwright");
const expected = {
    diagram: await readFile(path.join(nodeArtifacts, "auto-wasm.dat"), "utf8"),
    spectra: await readFile(path.join(nodeArtifacts, "auto-wasm.spectra"), "utf8"),
};
const assets = new Map([
    ["/", ["text/html", "<!doctype html><title>AUTO worker test</title>"]],
    ["/worker.mjs", ["text/javascript", await readFile(new URL("./auto_worker.mjs", import.meta.url))]],
    ["/auto_probe.mjs", ["text/javascript", await readFile(modulePath)]],
    ["/auto_probe.wasm", ["application/wasm", await readFile(path.join(path.dirname(modulePath), "auto_probe.wasm"))]],
    ["/lecar.ode", ["text/plain", await readFile(modelPath)]],
]);
const server = createServer((request, response) => {
    const asset = assets.get(request.url);
    if (!asset) { response.writeHead(404).end(); return; }
    response.writeHead(200, {"Content-Type": asset[0]}).end(asset[1]);
});
const digest = text => createHash("sha256").update(text).digest("hex");

function summarize(diagram, spectra) {
    const rows = text => text.trim().split("\n").map(line => line.trim().split(/\s+/).map(Number));
    const points = rows(diagram), values = rows(spectra);
    assert.equal(points.length, values.length);
    const unavailable = [], weakUnstable = [];
    for (let i = 0; i < points.length; ++i) {
        const [branch, point, , , current, , maximum, minimum, period] = points[i];
        const [spectrumBranch, spectrumPoint, ...multipliers] = values[i];
        assert.deepEqual([spectrumBranch, spectrumPoint], [branch, point]);
        assert.equal(multipliers.length, 4);
        if (multipliers.some(Number.isNaN)) {
            assert.ok(multipliers.every(Number.isNaN));
            unavailable.push([branch, point]);
            continue;
        }
        assert.ok(multipliers.every(Number.isFinite));
        if (branch >= 0 || !(current > .2614 && current < .2626 && period > 0)) continue;
        const excursion = maximum - minimum;
        if (!(excursion > 1e-9 && excursion < .04)) continue;
        // The corrected planar spectrum stores the phase mode first and the transverse mode second.
        const [transverse, imaginary] = multipliers.slice(2);
        assert.ok(transverse > 0);
        assert.equal(imaginary, 0);
        if (Math.abs(transverse - 1) <= 3e-7) continue;
        assert.equal(point < 0, transverse < 1, `near-Hopf sign at ${branch}, ${point}`);
        if (transverse > 1) weakUnstable.push([branch, point]);
    }
    // At the start of each continuation the spectrum has not yet been calculated.
    assert.deepEqual(unavailable, [[1, 1], [-2, 1]]);
    assert.ok(weakUnstable.length > 0, "missing a signed unstable near-Hopf cycle");
    const periodic = points.filter(([branch]) => branch < 0).length;
    assert.equal(periodic, 2000);
    assert.equal(points.length - periodic, 49);
    return {steadyRows: points.length - periodic, periodicRows: periodic, unavailable, weakUnstable};
}

await mkdir(output, {recursive: true});
const receipt = {
    modelSha256: digest(assets.get("/lecar.ode")[1]),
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
            const result = await page.evaluate(() => new Promise((resolve, reject) => {
                const worker = new Worker("./worker.mjs", {type: "module"});
                const timer = setTimeout(() => { worker.terminate(); reject(new Error("AUTO worker exceeded 120 s")); }, 120_000);
                worker.onerror = event => { clearTimeout(timer); worker.terminate(); reject(new Error(event.message)); };
                worker.onmessage = ({data}) => {
                    clearTimeout(timer);
                    worker.terminate();
                    if (data.error) reject(new Error(data.error));
                    else resolve(data);
                };
                worker.postMessage(null);
            }));
            for (const [field, extension] of [["diagram", "dat"], ["spectra", "spectra"]]) {
                await writeFile(path.join(output, `auto-${name}.${extension}`), result[field]);
                assert.ok(result[field] === expected[field], `${name} ${field} differs from Node WASM`);
            }
            receipt[name] = {version: browser.version(), diagramSha256: digest(result.diagram),
                spectraSha256: digest(result.spectra), ...summarize(result.diagram, result.spectra)};
            console.log(`${name} matched the Node WASM diagram and spectra for ${receipt[name].periodicRows} periodic rows`);
        } finally {
            await browser.close();
        }
    }
    await writeFile(path.join(output, "browser-auto.json"), JSON.stringify(receipt, null, 2) + "\n");
} finally {
    await new Promise(resolve => server.close(resolve));
}
