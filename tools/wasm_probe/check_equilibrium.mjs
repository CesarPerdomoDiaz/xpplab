import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
import "./check_equilibrium_contracts.mjs";

// dx and dy are key presses from the center of the actual displayed field.
// Independent roots, Jacobians and residuals are checked in Python from the
// unmodified ODE text and full-precision values in these downloads.
const cases = [
    ["harmonic", "harmonic", { omega: 2 }, 1, 0, 1, "unresolved", 16],
    ["focus", "pendulum", { damping: .2 }, 0, 0, 1, "stable"],
    ["critical", "pendulum", { damping: 2 }, 0, 0, 1, "stable", 64],
    ["saddle", "pendulum", { damping: .2 }, 8, 0, 1, "saddle"],
    ["far", "pendulum", { damping: .2 }, 3, 0, 1, "stable"],
    ["failure", "pendulum", { damping: .2 }, 4, 0, 1, "failure"],
    ["singular", "hoop", { spin: 1, drag: .8 }, 0, 0, 1, "unresolved", 8],
    ["flat", "hoop", { spin: 1, drag: .8 }, 2, 0, 3, "unresolved", 4],
    ["near", "hoop", { spin: 1.00000005, drag: .8 }, 0, 0, 1, "unresolved", 16],
    ["branch", "hoop", { spin: 2, drag: .8 }, 2, 0, 3, "stable"],
    ["clock", "clock", { rate: 1 }, 0, 0, 1, "unstable"],
    ["onset", "wilson_cowan", { drive: 0, bias: 0 }, -4, -4, 1, "unresolved", 16],
    ["active", "wilson_cowan", { drive: .08, bias: 0 }, 0, 0, 3, "unstable"],
    ["rest", "wilson_cowan", { drive: -.08, bias: 0 }, 0, 0, 3, "stable"],
];
const verdicts = {
    stable: ["Linearly stable", "Linealmente estable"],
    unstable: ["Linearly unstable", "Linealmente inestable"],
    saddle: ["Saddle", "Punto de silla"],
    unresolved: ["Stability unresolved", "Estabilidad sin determinar"],
};

export async function checkEquilibrium(context, url, artifacts, name, download, setPalette, axe) {
    for (const es of [false, true]) {
        const page = await context.newPage();
        const language = es ? "es" : "en";
        try {
            await checkLanguage(page, es, url, artifacts, name, download, setPalette, axe);
        } catch (error) {
            console.error(`${name} equilibrium check failed in ${language} at ${page.url()}`);
            await page.screenshot({path: path.join(artifacts, `${name}-root-${language}-failure.png`)}).catch(() => {});
            throw error;
        } finally {
            await page.close();
        }
    }
    console.log(`${name} verified ${cases.length} equilibrium studies per language, including explicit refinements and failed Newton.`);
}

async function checkLanguage(page, es, url, artifacts, name, download, setPalette, axe) {
    const errors = [];
    page.on("requestfailed", request => {
        if (request.url().includes("/lab/assets/"))
            console.error(`Failed lab asset ${request.url()} (${request.failure().errorText})`);
    });
    page.on("pageerror", error => {
        console.error(error);
        errors.push(error.message);
    });
    const panel = page.locator("#xpplab-browser");
    const result = panel.locator("#equilibrium-result");
    const solve = panel.locator("[data-root-check]");
    const refine = panel.locator("[data-root-refine]");
    const use = panel.locator("[data-root-use]");
    const json = panel.locator("[data-root-json]");
    const controls = panel.locator("[data-field]");
    const canvas = panel.locator("[data-orbit]");
    const setting = key => panel.locator(`[name=${key}]`);
    const step = async (delta, left, right) => {
        for (let i = 0; i < Math.abs(delta); ++i) await canvas.press(delta < 0 ? left : right);
    };

    await page.goto(new URL(es ? "../learn/es/laboratorio/" : "", url).href);
    await panel.waitFor();
    await page.addScriptTag({ content: axe });
    const wasm = await page.request.get(new URL("assets/lab_engine.wasm", url).href);
    assert.ok(wasm.ok());
    const engineSha256 = createHash("sha256").update(await wasm.body()).digest("hex");
    for (const [label, model, parameters, dx, dy, count, expected, bit] of cases) {
        await setting("model").selectOption(model);
        await setting("total").fill("1");
        await setting("dt").fill("0.05");
        for (const [key, value] of Object.entries(parameters))
            await setting("par_" + key).fill(String(value));
        await panel.locator("button[type=submit]").click();
        await panel.locator("[data-plots]").waitFor();
        await panel.locator("[data-field-toggle]").check();
        assert.ok(await result.isHidden() && await json.isHidden());
        await canvas.press("Home");
        await step(dx, "ArrowLeft", "ArrowRight");
        await step(dy, "ArrowDown", "ArrowUp");

        const before = label === "active" ? await download(page, setting("csv")) : null;
        await solve.press("Enter");
        await json.waitFor();
        let first;
        if (count > 1) {
            first = JSON.parse(await download(page, json)).attempts[0];
            assert.equal(first.stability, "unresolved", label);
            for (let i = 1; i < count; ++i) {
                await refine.click();
                await json.waitFor();
            }
            assert.ok(await refine.isHidden(), label);
        }
        const raw = await download(page, json);
        const file = path.join(artifacts, `${name}-root-${label}.json`);
        if (es) assert.equal(await fs.readFile(file, "utf8"), raw, label);
        else await fs.writeFile(file, raw);
        const study = JSON.parse(raw);
        assert.equal(study.schema, "xpplab.browser-equilibrium");
        assert.equal(study.version, 1);
        assert.equal(study.engineSha256, engineSha256);
        assert.deepEqual(study.verification, { api: "xppe_equilibrium_check", evidenceLength: 12,
            refinement: "manual", maxSolves: 3 });
        assert.equal(study.model, model);
        const { attempts, failure } = study;
        const verdict = await result.locator("[data-root-verdict]").textContent();
        if (expected === "failure") {
            assert.match(verdict, es ? /No se pudo verificar/ : /could not be verified/);
            assert.equal(failure.code, "equilibrium");
            assert.match(failure.diagnostic, /Newton/);
            assert.equal(attempts.length, 0);
            assert.ok(await refine.isHidden() && await use.isHidden());
            continue;
        }

        assert.equal(failure, null, label);
        assert.equal(attempts.length, count, label);
        assert.equal(verdict, verdicts[expected][Number(es)], label);
        assert.deepEqual(attempts[0].guess, study.sample, label);
        if (first) assert.deepEqual(attempts[0], first, label);
        const last = attempts.at(-1);
        assert.equal(last.stability, expected, label);
        if (bit) assert.ok(last.checks.flags & bit, `${label} flags ${last.checks.flags}`);
        if (expected === "unresolved") {
            assert.equal(last.checks.stableCount, null);
            assert.equal(last.checks.unstableCount, null);
            assert.ok(await use.isHidden());
        } else {
            assert.equal(last.checks.stableCount + last.checks.unstableCount, 2);
        }
        for (let n = 1; n < count; ++n) {
            assert.deepEqual(attempts[n].guess, attempts[n - 1].state);
            assert.ok(attempts[n].driftFromFirst > 0);
        }
        if (label === "critical") assert.equal(last.type, "unresolved");
        if (label === "flat") {
            assert.ok(last.checks.residualInf < 1e-9);
            assert.ok(last.checks.scaledCorrection > 1e-5);
        }
        if (label === "far") {
            assert.ok(await use.isHidden());
            assert.match(await result.innerText(), es ? /fuera del campo/ : /outside the visible field/);
        }
        if (label === "active") {
            assert.equal(study.source, await download(page, setting("ode")));
            assert.equal(before, await download(page, setting("csv")));
            await panel.locator("[data-horizontal]").selectOption("2");
            await panel.locator("[data-vertical]").selectOption("1");
            assert.equal(raw, await download(page, json));
            await panel.locator("[data-horizontal]").selectOption("1");
            await panel.locator("[data-vertical]").selectOption("2");
            await result.locator("[data-root-details] summary").click();
            assert.equal(await result.locator("[data-root-history] li").count(), 3);
            for (const scheme of ["default", "slate"]) {
                await setPalette(page, scheme);
                const issues = await controls.evaluate(async el =>
                    (await window.axe.run(el, {
                        runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
                    })).violations.map(v => [v.id, v.nodes.map(n => n.target)]));
                assert.deepEqual(issues, []);
                assert.ok(await controls.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
                await canvas.locator("..").screenshot({
                    path: path.join(artifacts, `${name}-root-${es ? "es" : "en"}-${scheme}.png`),
                    style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
                });
            }
            await setPalette(page, "default");
            await canvas.press("ArrowRight");
            assert.ok(await result.isHidden());
        }
        if (label === "rest") {
            await use.click();
            assert.ok(await panel.locator("[data-plots]").isHidden());
            assert.ok(await setting("csv").isDisabled());
            assert.equal(Number(await setting("init_U").inputValue()), last.state[0]);
            assert.equal(Number(await setting("init_V").inputValue()), last.state[1]);
            const source = await download(page, setting("ode"));
            assert.ok(source.includes(`init U=${last.state[0]},V=${last.state[1]}\n`));
            await panel.locator("button[type=submit]").click();
            await panel.locator("[data-plots]").waitFor();
            const row = (await download(page, setting("csv"))).split("\n")[1].split(",").map(Number);
            assert.deepEqual(row, [0, ...last.state.map(Math.fround)]);
        }
    }
    assert.deepEqual(errors, []);
}
