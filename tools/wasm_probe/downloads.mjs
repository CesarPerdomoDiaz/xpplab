// Read actual Playwright downloads. Do not generate a click in page code,
// retry a lost event, or override the timeout set by the calling test.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";

export function countDownloads(page) {
    const names = [];
    const record = file => names.push(file.suggestedFilename());
    page.on("download", record);
    return expected => {
        page.off("download", record);
        assert.equal(names.length, expected, page.url() + " · " + names.join(", "));
    };
}

const nextActivation = new WeakMap();
const responseInfo = response => ({
    url: response.url(), status: response.status(), contentType: response.headers()["content-type"],
});
const focusInfo = page => page.evaluate(() => {
    const el = document.activeElement;
    return { tag: el?.tagName, id: el?.id, name: el?.name, href: el?.href,
        download: el?.download ?? el?.dataset.download };
});

async function servedFile(page, trace) {
    // Chrome can route a download straight to its download manager without
    // emitting a page response. Identify the independent HTTP check separately.
    const { href, filename, lesson } = trace;
    assert.equal(new URL(href).origin, new URL(lesson).origin);
    assert.equal(path.basename(trace.target.link), filename);
    assert.equal(trace.target.download, filename);
    const check = await page.request.get(href, { maxRedirects: 0 });
    try {
        trace.httpCheck = responseInfo(check);
        assert.equal(check.status(), 200);
        return await check.body();
    } finally { await check.dispose(); }
}

export async function receiveDownload(page, control, { action, artifact, filename, mark = () => {} }) {
    assert.ok(action === "click" || action === "Enter");
    const browser = page.context().browser(), chrome = browser.browserType().name() === "chromium";
    const trace = { browser: chrome ? "Chrome" : "Firefox", version: browser.version(), action,
        lesson: page.url(), artifact, filename, response: null };
    const response = r => { if (r.url() === trace.href) trace.response = responseInfo(r); };
    const failed = r => { if (r.url() === trace.href) trace.networkError = r.failure()?.errorText; };
    page.on("response", response);
    page.on("requestfailed", failed);
    try {
        if (filename) await page.waitForLoadState("load");
        trace.target = await control.evaluate(el => ({
            tag: el.tagName, name: el.name, label: el.innerText.trim(), disabled: el.disabled,
            download: el.download ?? el.dataset.download, link: el.getAttribute("href"),
        }));
        if (trace.target.link) trace.href = new URL(trace.target.link, trace.lesson).href;
        if (trace.href?.startsWith("http") && !filename) trace.filename = trace.target.download;
        const expected = trace.filename ? await servedFile(page, trace) : null;

        // A 12-link Chrome burst (609 ms) lost the last two events. Space
        // activations across the browser, including transitions between pages.
        const pause = (nextActivation.get(browser) ?? 0) - performance.now();
        if (pause > 0) await delay(pause);
        if (action === "Enter") {
            await control.waitFor({ state: "visible" });
            await control.focus();
            trace.focus = await focusInfo(page);
            assert.ok(await control.evaluate(el => el === document.activeElement), "Download lost keyboard focus");
            if (trace.filename) {
                assert.equal(trace.focus.href, trace.href);
                assert.equal(trace.focus.download, trace.filename);
            }
        }
        if (chrome) nextActivation.set(browser, performance.now() + 300);
        const [file] = await Promise.all([
            page.waitForEvent("download").then(item => {
                trace.download = { url: item.url(), filename: item.suggestedFilename() };
                mark("download", item.suggestedFilename());
                return item;
            }),
            (action === "Enter" ? page.keyboard.press("Enter") : control.click()).then(() => mark(action)),
        ]);
        if (trace.filename) {
            assert.equal(file.url(), trace.href);
            assert.equal(file.suggestedFilename(), trace.filename);
        }
        assert.equal(page.url(), trace.lesson);
        const local = await file.path();
        mark("saved");
        const bytes = await fs.readFile(local);
        if (expected) assert.ok(bytes.equals(expected), trace.filename + " download differs from the served bytes");
        return { bytes, name: file.suggestedFilename() };
    } catch (error) {
        trace.current = page.url();
        trace.focusAfter = await focusInfo(page).catch(() => null);
        trace.status = await page.locator('[role="status"]:visible').allTextContents().catch(() => []);
        console.error("Lesson download failed", JSON.stringify(trace));
        throw error;
    } finally {
        page.off("response", response);
        page.off("requestfailed", failed);
    }
}

// Bilingual exports must agree before decoding CSV, JSON, ODE or Python text.
export function pairedDownloads(page, panel, prefix, es, action) {
    return async (control, file) => {
        const button = typeof control === "string" ? panel.locator('[data-download="' + control + '"]') : control;
        const { bytes } = await receiveDownload(page, button, { action, artifact: file });
        if (es) assert.ok(bytes.equals(await fs.readFile(prefix + file)), file + " differs between languages");
        else await fs.writeFile(prefix + file, bytes);
        return bytes.toString("utf8");
    };
}
