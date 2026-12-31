// Test a physical prediction against the browser C engine, including exports.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs/promises";
import { modelSource } from "../../docs/lab/assets/classroom.mjs";
import { compareRun } from "../../docs/learn/files/research.mjs";

// A corrupted, incomplete or stale run must never be offered as a verified CSV.
const columns = [[], [], []];
for (let i = 0; i <= 768; ++i) {
    const t = i / 64;
    columns[0].push(t);
    columns[1].push((1 + t) * Math.exp(-t));
    columns[2].push(-t * Math.exp(-t));
}
const sample = { names: ["T", "X", "V"], columns,
    diagnostics: { status: "completed", solver_time: 12, method: "rungekutta", dt: 1 / 64 } };
assert.ok(compareRun(sample, 1));
const missingVelocity = structuredClone(sample);
missingVelocity.columns[2][0] = null;
assert.equal(compareRun(missingVelocity, 1), null);
assert.equal(compareRun(sample, 0), null);
assert.equal(compareRun({ ...sample, diagnostics: { ...sample.diagnostics, status: "event" } }, 1), null);
for (const [j, value] of [[0, 0], [1, NaN], [2, 1]]) {
    const bad = structuredClone(sample);
    bad.columns[j][75] = value;
    assert.equal(compareRun(bad, 1), null);
}
columns[0].pop();
assert.equal(compareRun(sample, 1), null);

async function download(page, link, name) {
    const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    assert.equal(file.suggestedFilename(), name);
    return (await fs.readFile(await file.path(), "utf8")).replaceAll("\r\n", "\n");
}

async function checkCopies(page) {
    const box = page.locator("[data-copies]");
    const input = box.locator('[type="file"]');
    assert.ok(await input.evaluate(el => getComputedStyle(el).color === getComputedStyle(el.closest("section")).color),
        "File selection count must remain readable in both themes");
    const status = box.getByRole("status");
    const file = (name, data) => ({ name, buffer: Buffer.from(data), mimeType: "application/octet-stream" });
    const members = ["research.py", "damping.ode", "sweep.csv", "trajectories.csv", "spring.pdf"]
        .map(name => file(name, "Example " + name));
    const sha256 = Object.fromEntries(members.map(({ name, buffer }) =>
        [name, createHash("sha256").update(buffer).digest("hex")]));
    const manifest = file("manifest.json", JSON.stringify({ sha256 }));
    const files = [manifest, ...members];
    const matches = /five checksums match|cinco sumas coinciden/;
    const rejected = /Could not check|No se pudo verificar/;
    async function check(selection, expected) {
        await input.setInputFiles(selection);
        await status.filter({ hasText: expected }).waitFor();
    }
    await check(files, matches);
    await check([manifest, file("research.py", "changed"), ...members.slice(1)], /research\.py/);
    for (const bad of [members, files.slice(0, -1), [...files, file("extra.csv", "x")],
        [manifest, members[1], ...members.slice(1)], [file("manifest.json", "{"), ...members],
        [file("manifest.json", JSON.stringify({ sha256 }) + " ".repeat(65536)), ...members],
        [manifest, file("research.py", Buffer.alloc(8 * 1024 ** 2 + 1)), ...members.slice(1)]]) {
        await check(bad, rejected);
        await check(files, matches);
    }
}

export async function checkResearch(browser, home) {
    const route = es => new URL(es ? "learn/es/investiga/" : "learn/research/", home);
    const original = (await fs.readFile(new URL("../../docs/learn/files/research.py", import.meta.url), "utf8"))
        .replaceAll("\r\n", "\n");
    for (const es of [false, true]) {
        const viewport = es ? { width: 360, height: 800 } : { width: 1280, height: 900 };
        const page = await browser.newPage({ viewport, hasTouch: es, colorScheme: es ? "dark" : "light" });
        page.setDefaultTimeout(20000);
        const box = page.locator("[data-research]");
        const status = box.getByRole("status");
        const zeta = box.locator('[name="zeta"]');
        const csv = box.locator("[data-csv]");
        try {
            await page.goto(route(es).href + "?zeta=0.95&time=4");
            await box.waitFor();
            assert.equal(await zeta.inputValue(), "0.95");
            await zeta.press("ArrowRight");
            assert.match(await box.locator("[data-roots]").innerText(), /doble|double/);
            const test = box.getByRole("button");
            if (es) await test.tap();
            else await test.press("Enter");
            await status.filter({ hasText: /769 (samples|muestras)/ }).waitFor();
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
            const [, ...rows] = (await download(page, csv, "spring.csv")).trim().split("\n");
            assert.equal(rows.length, 769);
            for (const [i, line] of rows.entries()) {
                const [ratio, t, x, v] = line.split(",").map(Number);
                assert.equal(ratio, 1);
                assert.equal(t, i / 64);
                assert.ok(Math.abs(x - (1 + t) * Math.exp(-t)) <= 1e-6);
                assert.ok(Math.abs(v + t * Math.exp(-t)) <= 1e-6);
            }
            await zeta.press("End");
            await box.locator('[name="time"]').press("ArrowLeft");
            assert.ok(await csv.isHidden());
            assert.equal(await csv.getAttribute("href"), null);
            assert.equal(await download(page, box.locator("[data-model]"), "damping.ode"),
                modelSource("damping", { zeta: 2 }));
            const py = page.locator('[data-replay][href^="data:"]');
            assert.equal(await download(page, py, "research.py"), original.replace("0.25, 4.00, False",
                "2.00, 3.75, " + (es ? "True" : "False")));
            for (const link of await page.locator("[data-spring-link], .xl-language a[hreflang]").all()) {
                const query = new URL(await link.evaluate(a => a.href)).searchParams;
                assert.equal(query.get("zeta"), "2.00");
                assert.equal(query.get("time"), "3.75");
            }
            const shared = page.url();
            await checkCopies(page);
            await page.locator(".xl-language a[hreflang]").press("Enter");
            await page.waitForURL(url => url.pathname === route(!es).pathname);
            await box.waitFor();
            assert.equal(await zeta.inputValue(), "2");
            await page.goto(shared);
            await box.waitFor();
            assert.equal(await box.locator('[name="time"]').inputValue(), "3.75");
            await page.goto(route(es).href + "?zeta=0.01");
            await box.waitFor();
            assert.equal(await zeta.inputValue(), "0.25");
            assert.match(await status.innerText(), /Invalid|no válido/);
        } finally {
            await page.close();
        }
    }
}
