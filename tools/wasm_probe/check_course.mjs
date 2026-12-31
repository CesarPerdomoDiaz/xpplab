// Follow one learner from the first prediction into the other language.
// Keep the marking guide tied to the exact solution used in the fish lesson.
import assert from "node:assert/strict";
import { forecast } from "../../docs/learn/files/harvest.mjs";

const answers = [1, 2, 0, 0, 2, 1, 0, 2, 1, 1, 0, 2];
const key = "xpplab.course.v1";
const route = (home, es) => new URL(es ? "learn/es/curso/" : "learn/course/", home).href;

async function visit(page, home, es) {
    await page.goto(route(home, es), { waitUntil: "domcontentloaded" });
    await page.locator(".course-progress").waitFor();
}

export async function checkCourse(browser, home) {
    for (const es of [false, true]) {
        const page = await browser.newPage({
            viewport: es ? { width: 360, height: 800 } : { width: 1280, height: 900 },
            hasTouch: es, reducedMotion: "reduce", colorScheme: es ? "dark" : "light",
        });
        page.setDefaultTimeout(15000);
        const activate = locator => es ? locator.tap() : locator.press("Enter");
        const panel = page.locator(".course-progress");
        const resume = panel.locator("[data-resume]");
        const save = panel.locator("input");
        const groups = page.locator(".course-choices");
        const count = () => panel.locator("progress").evaluate(p => p.value);
        const stored = () => page.evaluate(k => localStorage.getItem(k), key);
        try {
            await visit(page, home, es);
            assert.equal(await groups.count(), answers.length);
            assert.equal(await groups.evaluateAll(nodes => nodes.every(node =>
                document.getElementById(node.getAttribute("aria-labelledby"))?.textContent.includes("?"))), true);
            assert.equal(await count(), 0);
            assert.equal(await stored(), null);
            const first = groups.first().locator("button");
            await activate(first.nth(0));
            assert.equal(await count(), 0);
            assert.match(await groups.first().getByRole("status").innerText(), es ? /Revisa/ : /Try again/);
            await activate(first.nth(answers[0]));
            assert.equal(await count(), 1);
            assert.equal(await stored(), null);
            await save.check();
            assert.equal(await stored(), "[1]");
            await activate(resume);
            await page.waitForURL(route(home, es) + "#module-2");
            await activate(page.locator(".xl-language a[hreflang]"));
            await page.waitForURL(route(home, !es) + "#module-2");
            await panel.waitFor();
            assert.equal(await count(), 1);
            assert.ok(await save.isChecked());
            for (const [i, correct] of answers.entries()) {
                const group = groups.nth(i);
                const choices = group.getByRole("button");
                assert.equal(await choices.count(), 3);
                const hints = new Set();
                for (const offset of [1, 2, 0]) {
                    await activate(choices.nth((correct + offset) % 3));
                    const hint = await group.getByRole("status").innerText();
                    hints.add(hint);
                    assert.match(hint, offset ? (es ? /^Try again/ : /^Revisa/) : /^Correct/);
                }
                assert.equal(hints.size, 3);
                assert.equal(await count(), i + 1);
            }
            assert.equal(await resume.getAttribute("href"), "#assignment");
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
            const guide = await page.locator("article details.success").last().textContent();
            for (const stock of [29, 31]) {
                const fish = forecast(stock, 21);
                for (const number of [fish.rate.toFixed(4), fish.at(5).toFixed(3)]) {
                    assert.ok(guide.includes(number.replace("-", "−").replace(".", es ? "." : ",")), number);
                }
            }
            page.once("dialog", dialog => dialog.dismiss());
            await activate(panel.locator("[data-clear]"));
            assert.equal(await count(), 12);
            page.once("dialog", dialog => dialog.accept());
            await activate(panel.locator("[data-clear]"));
            assert.equal(await count(), 0);
            assert.equal(await stored(), "[]");
            await save.uncheck();
            assert.equal(await stored(), null);
            // Exercise the page's actual print control without opening a native dialog.
            await page.evaluate(() => { window.print = () => {}; });
            await activate(page.locator("[data-sheet]"));
            await page.emulateMedia({ media: "print" });
            assert.ok(await page.locator(".course-sheet table").isVisible());
            assert.equal(await page.locator(".course-sheet code").first().evaluate(
                node => getComputedStyle(node).color), "rgb(0, 0, 0)");
            assert.ok(!await page.locator("#teaching").isVisible());
            assert.ok(!await groups.first().isVisible());
            await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
            assert.ok(await page.locator("#teaching").isVisible());
        } finally { await page.close(); }
    }

    const blocked = await browser.newPage();
    try {
        await blocked.addInitScript(() => Object.defineProperty(window, "localStorage", {
            get() { throw new DOMException("Blocked", "SecurityError"); },
        }));
        await visit(blocked, home, true);
        await blocked.locator(".course-progress input").click();
        assert.match(await blocked.locator(".course-progress [role=status]").innerText(), /almacenamiento/);
        await blocked.locator(".course-choices").first().locator("button").nth(1).press("Enter");
        assert.match(await blocked.locator("#course-count").innerText(), /^1 de 12/);
    } finally { await blocked.close(); }

    const basic = await browser.newPage({ javaScriptEnabled: false });
    try {
        await basic.goto(route(home, false), { waitUntil: "domcontentloaded" });
        assert.equal(await basic.locator(".course-choices details").count(), 36);
        const choice = basic.locator(".course-choices details").nth(1);
        await choice.locator("summary").press("Enter");
        assert.ok(await choice.locator("p").isVisible());
        assert.ok(!await basic.locator("[data-sheet]").isVisible());
    } finally { await basic.close(); }
    console.log("Verified twelve bilingual predictions, progress, print and storage/script fallbacks.");
}
