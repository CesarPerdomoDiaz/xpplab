import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const playwright = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const engine = process.env.BROWSER_ENGINE || "chromium";
const bytes = await readFile(process.argv[2]);
const browser = await playwright[engine].launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE });
let timer;
try {
    const page = await browser.newPage();
    const results = await Promise.race([
        page.evaluate(async encoded => {
            const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
            const { instance } = await WebAssembly.instantiate(bytes, {});
            const run = instance.exports.xpplab_diffsol_control;
            const cases = ["forced", "Robertson", "cancelled prefix", "invalid RHS", "64-state diffusion", "512-state sparse diffusion", "512-state sparse source with AD"];
            return cases.map((name, i) => {
                const start = performance.now();
                const error = run(i);
                return { name, error, milliseconds: performance.now() - start };
            });
        }, bytes.toString("base64")),
        new Promise((_, reject) => {timer = setTimeout(() => reject(Error("stiff controls exceeded 60 s")), 60000);}),
    ]);
    const limits = [1e-6, 1e-6, 0, 0, 2e-6, 2e-6, 2e-6];
    for (const [i, trial] of results.entries()) {
        assert.ok(Number.isFinite(trial.error) && trial.error >= 0 && trial.error <= limits[i], JSON.stringify(trial));
    }
    console.log(JSON.stringify({ engine, version: browser.version(), sha256: createHash("sha256").update(bytes).digest("hex"),
        wasm_bytes: bytes.length, results }, null, 2));
} finally {
    clearTimeout(timer);
    await browser.close();
}
