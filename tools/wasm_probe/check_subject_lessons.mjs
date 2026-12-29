// Exercise the downloadable comparisons in the generated Learn by example pages.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { checkNotebookTranslation } from "./check_notebook_translation.mjs";

const [site, modules] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const subjects = {
    neuroscience: "Neurociencia", ecology: "Ecología", genes: "Circuitos genéticos",
    chemistry: "Química", mechanics: "Mecánica", control: "Control",
    phase: "Fase y sincronización", kite: "Una cometa sujeta por un cable",
    "pendulum-builder": "Construye un péndulo no lineal",
    "numerical-convergence": "Convergencia numérica", epidemics: "Epidemiología",
};

// Static hosts can serve the models as text and the notebooks as JSON.
// A learner pressing Enter should keep the lesson open in both cases.
async function useTextResponses(page) {
    await page.route(/\.(ode|ipynb|py)$/, async route => {
        const response = await route.fetch();
        const contentType = route.request().url().endsWith(".ipynb") ? "application/json" : "text/plain";
        await route.fulfill({ response, contentType });
    });
}

// The catalogue, classroom and standalone routes are separate journeys.
// Keep the English/Spanish navigation in each journey in the same tab.
async function visit(browser, expectedDownloads, run) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, acceptDownloads: true });
    try {
        await useTextResponses(page);
        const downloads = [];
        page.on("download", file => downloads.push(file.suggestedFilename()));
        await run(page);
        assert.equal(downloads.length, expectedDownloads, downloads.join(", "));
    } finally { await page.close(); }
}

const nextActivation = new WeakMap();
const responseInfo = response => ({
    url: response.url(), status: response.status(), contentType: response.headers()["content-type"],
});
const focusInfo = page => page.evaluate(() => {
    const el = document.activeElement;
    return { tag: el?.tagName, id: el?.id, href: el?.href, download: el?.download };
});

async function downloadFile(page, link, filename) {
    const browser = page.context().browser(), chrome = browser.browserType().name() === "chromium";
    const trace = { browser: chrome ? "Chrome" : "Firefox", version: browser.version(),
        lesson: page.url(), filename, response: null };
    const response = r => { if (r.url() === trace.href) trace.response = responseInfo(r); };
    const failed = r => { if (r.url() === trace.href) trace.networkError = r.failure()?.errorText; };
    page.on("response", response);
    page.on("requestfailed", failed);
    try {
        await page.waitForLoadState("load");
        await link.waitFor({ state: "visible" });
        trace.href = await link.evaluate(a => a.href);
        assert.equal(new URL(trace.href).origin, new URL(trace.lesson).origin);
        assert.equal(path.basename(await link.getAttribute("href")), filename);
        assert.equal(await link.getAttribute("download"), filename);

        // Chrome may hand an <a download> directly to the download manager,
        // emitting no page response. Keep a separate HTTP receipt and compare
        // *all* original bytes before interpreting any model or notebook text.
        const check = await page.request.get(trace.href, { maxRedirects: 0 });
        trace.httpCheck = responseInfo(check);
        const expected = await check.body();
        await check.dispose();
        assert.equal(trace.httpCheck.status, 200);

        // As in the continuation lab, pace Chrome's rapid bursts. Keep the
        // full default download timeout and exactly one real Enter per file.
        const pause = (nextActivation.get(browser) ?? 0) - performance.now();
        if (pause > 0) await delay(pause);
        await link.focus();
        trace.focus = await focusInfo(page);
        assert.ok(await link.evaluate(a => a === document.activeElement), "Keyboard focus moved off " + filename);
        assert.equal(trace.focus.href, trace.href);
        assert.equal(trace.focus.download, filename);
        if (chrome) nextActivation.set(browser, performance.now() + 300);
        const [file] = await Promise.all([page.waitForEvent("download"), page.keyboard.press("Enter")]);
        trace.download = { url: file.url(), filename: file.suggestedFilename() };
        assert.equal(file.url(), trace.href);
        assert.equal(file.suggestedFilename(), filename);
        assert.equal(page.url(), trace.lesson);
        const bytes = await fs.readFile(await file.path());
        assert.ok(bytes.equals(expected), filename + " download differs from the served bytes");
        return bytes.toString("utf8").replace(/\r\n/g, "\n").trim();
    } catch (error) {
        trace.current = page.url();
        trace.focusAfter = await focusInfo(page).catch(() => null);
        console.error("Lesson download failed", JSON.stringify(trace));
        throw error;
    } finally {
        page.off("response", response);
        page.off("requestfailed", failed);
    }
}

async function checkLessonDownloads(page, notebooks) {
    const article = page.getByRole("article");
    async function download(filename) {
        // The separate video library card for the budworm has its own links.
        const link = article.locator('a[download="' + filename + '"]:not(.xl-companion a)');
        const name = await link.innerText();
        assert.equal(await article.getByRole("link", { name, exact: true }).count(), 1, name);
        return downloadFile(page, link, filename);
    }
    await page.goto(new URL("learn/ecology/", site).href, { waitUntil: "domcontentloaded" });
    const budworm = await download("budworm.ode");
    notebooks.set("budworm.ipynb", await download("budworm.ipynb"));

    await page.goto(new URL("learn/es/practicas/", site).href, { waitUntil: "domcontentloaded" });
    const index = page.url();
    const cobweb = JSON.parse(await download("05_map_cobweb.ipynb"));
    assert.ok(cobweb.cells.some(c => c.cell_type === "code" && c.source.join("").includes("logistic_map.ode")));
    for (const [label, models] of [["Ecología", ["fish", "lv", "rm", "comp", "budworm"]],
        ["Neurociencia", ["leak", "theta", "fhn"]]]) {
        const route = article.getByRole("link", { name: label, exact: true });
        const lesson = await route.evaluate(a => a.href);
        await route.press("Enter");
        await page.waitForURL(lesson);
        await article.getByRole("heading", { name: new RegExp(label), level: 1 }).waitFor();
        const examples = await article.locator("pre code").allTextContents();
        for (const model of models) {
            const source = await download(model + ".ode");
            assert.match(source, /^\s*done\s*$/im);
            const raw = await download(model + ".ipynb");
            const filename = model + ".ipynb";
            checkNotebookTranslation(notebooks.get(filename), raw, filename);
            if (model === "budworm") assert.equal(source, budworm);
            else assert.ok(examples.some(code => code.trim() === source), model);
            const notebook = JSON.parse(raw);
            assert.ok(notebook.cells.some(c => c.cell_type === "code" && c.source.join("").includes(source)), model);
        }
        await page.goto(index, { waitUntil: "domcontentloaded" });
    }
}

async function checkClocks(page, es) {
    const clock = page.locator("[data-phase-clock]");
    const lock = page.locator("[data-phase-lock]");
    const slider = name => page.getByRole("slider", { name, exact: true });
    const output = async (demo, text) => {
        const readout = demo.locator("output");
        assert.equal(await readout.getAttribute("aria-live"), "polite");
        assert.equal(await readout.innerText(), text);
    };
    for (const demo of [clock, lock]) {
        await demo.waitFor();
        assert.equal(await demo.getByRole("img").count(), 1);
        assert.ok(await demo.evaluate(d => d.scrollWidth <= d.clientWidth));
    }
    await output(clock, es ? "Radio 1.500 · Ángulo del estado 90.0° · Fase asintótica 0.153 ciclos"
        : "Radius 1.500 · State angle 90.0° · Asymptotic phase 0.153 cycles");
    const shear = slider(es ? "Cizallamiento q" : "Shear q");
    for (let i = 0; i < 15; i++) await shear.press("ArrowLeft");
    assert.equal(Number(await shear.inputValue()), 0);
    await output(clock, es ? "Radio 1.500 · Ángulo del estado 90.0° · Fase asintótica 0.250 ciclos"
        : "Radius 1.500 · State angle 90.0° · Asymptotic phase 0.250 cycles");
    await slider(es ? "Radio inicial" : "Initial radius").press("ArrowLeft");
    await slider(es ? "Ángulo inicial (grados)" : "Initial angle (degrees)").press("ArrowRight");
    await slider(es ? "Tiempo transcurrido (periodos)" : "Elapsed time (periods)").press("ArrowRight");
    // With no shear an extra 0.02 turns adds 7.2 degrees to the chosen 95.
    assert.match(await clock.locator("output").innerText(), es
        ? /102\.2° · Fase asintótica 0\.284 ciclos$/ : /102\.2° · Asymptotic phase 0\.284 cycles$/);
    const detuning = slider(es ? "Diferencia de frecuencias" : "Frequency difference");
    await output(lock, es ? "Desfase estable de 0.102 ciclos. Desfase inestable de 0.398 ciclos."
        : "Stable lock 0.102 cycles. Unstable lock 0.398 cycles.");
    for (let i = 0; i < 12; i++) await detuning.press("ArrowRight");
    assert.equal(Number(await detuning.inputValue()), 0.030);
    await output(lock, es ? "En el umbral de sincronización, los dos ceros coinciden en 0.250 ciclos."
        : "At the locking threshold, the two zeros meet at 0.250 cycles.");
    await detuning.press("ArrowRight");
    await output(lock, es ? "No hay un desfase constante. El reloj más rápido se adelanta en cada vuelta."
        : "No phase-locked solution. The faster clock gains phase on each cycle.");
    await slider(es ? "Intensidad del acoplamiento" : "Coupling strength").press("ArrowRight");
    assert.match(await lock.locator("output").innerText(), es ? /^Desfase estable de / : /^Stable lock /);
}

async function checkComparison(exercise, es) {
    const model = await exercise.getAttribute("data-model");
    const summary = exercise.locator("summary");
    if (es) {
        assert.match(await summary.innerText(), /^¿.+\?$/);
        await summary.press("Enter");
        await summary.press("Tab");
        assert.ok(await exercise.locator('input[type="radio"]:checked').evaluate(input =>
            document.activeElement === input), model);
    } else await summary.click();
    const tabs = es ? ["En la aplicación", "Comandos", "Python"] : ["In the app", "Command", "Python"];
    const labels = exercise.locator(".tabbed-labels label");
    assert.deepEqual(await labels.allTextContents(), tabs, model);
    for (const [i, signature] of [[1, "export second.csv"], [2, "model.run(**changes)"], [0, "Workspace >"]]) {
        if (es) await exercise.locator('input[type="radio"]:checked').press("ArrowRight");
        else await labels.nth(i).click();
        const active = exercise.locator(".tabbed-block:visible").filter({ hasText: signature });
        await active.waitFor();
        if (i !== 0) {
            const buttons = active.locator("[data-clipboard-target]");
            assert.ok(await buttons.count());
            for (const button of await buttons.all()) {
                assert.ok(await button.evaluate(item => {
                    const target = document.querySelectorAll(item.dataset.clipboardTarget);
                    return target.length === 1 && target[0] === item.closest("pre").querySelector("code");
                }), model + " " + tabs[i] + " copy target");
            }
        }
    }
    assert.equal(await exercise.locator("tbody tr").count(), 2);
    assert.equal(await exercise.locator("thead th").first().innerText(), es ? "Ajustes" : "Settings");
    return {
        cells: await exercise.locator("tbody td").allTextContents(),
        commands: await exercise.locator("pre code").allTextContents(),
    };
}

// The two previously translated subjects expose their own buttons outside the panels.
// Their original keyboard checks remain in checkLessonDownloads.
async function checkSubject(page, subject, title, models, notebooks) {
    const article = page.getByRole("article");
    const source = new URL("learn/" + subject + "/", site).href;
    await page.goto(source, { waitUntil: "domcontentloaded" });
    const translation = await page.locator(".xl-language a[hreflang=es]").evaluate(a => a.href);
    const english = await article.locator("pre code").allTextContents();
    const comparisons = new Map(), files = new Map();
    for (const exercise of await article.locator("details.subject-comparison").all()) {
        const model = await exercise.getAttribute("data-model");
        assert.ok(!models.has(model));
        models.add(model);
        comparisons.set(model, await checkComparison(exercise, false));
        for (const link of await exercise.locator("a[download]").all()) {
            const filename = await link.getAttribute("download");
            const response = await page.request.get(await link.evaluate(a => a.href));
            assert.equal(response.status(), 200);
            if (filename.endsWith(".ipynb")) {
                assert.ok((await response.json()).cells.length >= 5);
                notebooks.set(filename, await response.text());
            } else {
                assert.match(await response.text(), /^\s*done\s*$/im);
                files.set(filename, (await response.text()).replace(/\r\n/g, "\n").trim());
            }
        }
    }
    if (subject === "phase") await checkClocks(page, false);

    await page.goto(new URL("learn/es/practicas/", site).href, { waitUntil: "domcontentloaded" });
    const route = article.getByRole("link", { name: title, exact: true });
    assert.equal(await route.evaluate(a => a.href), translation);
    await route.press("Enter");
    await page.waitForURL(translation);
    assert.equal(await page.locator("html").getAttribute("lang"), "es");
    const ownButtons = ["neuroscience", "ecology"].includes(subject);
    if (!ownButtons) assert.deepEqual(await article.locator("pre code").allTextContents(), english, subject);
    const lessons = article.locator("details.subject-comparison");
    assert.equal(await lessons.count(), comparisons.size);
    for (const exercise of await lessons.all()) {
        const model = await exercise.getAttribute("data-model");
        assert.deepEqual(await checkComparison(exercise, true), comparisons.get(model), model);
        comparisons.delete(model);
        if (ownButtons) continue;
        const links = exercise.locator("a[download]");
        assert.ok(await links.count() >= 2, model);
        for (const link of await links.all()) {
            const filename = await link.getAttribute("download");
            const text = await downloadFile(page, link, filename);
            if (filename.endsWith(".ipynb")) {
                assert.equal(filename, model + ".ipynb");
                checkNotebookTranslation(notebooks.get(filename), text, filename);
            } else {
                assert.equal(text, files.get(filename), filename);
                files.delete(filename);
            }
        }
    }
    assert.equal(comparisons.size, 0);
    if (!ownButtons) assert.equal(files.size, 0);
    if (subject === "phase") await checkClocks(page, true);
}

async function checkStandaloneDownloads(page) {
    const article = page.getByRole("article");
    for (const [uri, names] of [["learn/", ["01_first_steps.ipynb", "02_bifurcations.ipynb",
        "03_control.ipynb", "04_phase.ipynb"]], ["learn/epidemics/", ["sir_demography.ode", "sir_demography.ipynb"]],
        ["learn/numerical-convergence/", ["oscillator.ode", "06_step_refinement.ipynb"]]]) {
        const originals = new Map();
        await page.goto(new URL(uri, site).href);
        const translation = await page.locator(".xl-language a[hreflang=es]").evaluate(a => a.href);
        for (const es of [false, true]) {
            if (es) await page.goto(translation);
            for (const filename of names) {
                const link = article.locator('a[download="' + filename + '"]');
                const text = await downloadFile(page, link, filename);
                if (!es) originals.set(filename, text);
                else if (filename.endsWith(".ipynb")) checkNotebookTranslation(originals.get(filename), text, filename);
                else assert.equal(text, originals.get(filename), filename);
            }
        }
        if (uri === "learn/epidemics/") {
            const model = originals.get("sir_demography.ode");
            assert.ok((await article.locator("pre code").allTextContents()).some(t => t.trim() === model));
            const book = JSON.parse(originals.get("sir_demography.ipynb"));
            assert.ok(book.cells.some(c => c.cell_type === "code" && c.source.join("").includes(model)));
        }
    }
}

for (const [name, engine, options] of [["Chrome", chromium, { channel: "chrome" }], ["Firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const models = new Set(), notebooks = new Map();
        await visit(browser, 34, async page => {
            for (const [subject, title] of Object.entries(subjects)) {
                await checkSubject(page, subject, title, models, notebooks);
            }
        });
        assert.equal(models.size, 23);
        assert.equal(notebooks.size, 23);
        await visit(browser, 19, page => checkLessonDownloads(page, notebooks));
        await visit(browser, 16, checkStandaloneDownloads);
        console.log(name + " passed 23 bilingual teaching comparisons, 69 byte-checked keyboard downloads (19 classroom),"
            + " the classroom sequence, SIR, step refinement and both interactive phase demonstrations.");
    } finally {
        await browser.close();
    }
}
