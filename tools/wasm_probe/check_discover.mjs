// Exercise the same physical state in the scene, chart and bilingual handoff.
import assert from "node:assert/strict";

async function checkMarkers(panel, t, x) {
    const [body, chart] = await panel.locator("svg circle").evaluateAll(dots =>
        dots.map(d => [Number(d.getAttribute("cx")), Number(d.getAttribute("cy"))]));
    assert.ok(Math.abs((body[0] - 150) / 98 - x) < 1e-12);
    assert.ok(Math.abs((76 - chart[1]) / 60 - x) < 1e-12);
    assert.equal((chart[0] - 32) / 20, t);
}

export async function checkDiscover(browser, home) {
    const route = es => new URL(es ? "learn/es/descubre/" : "learn/discover/", home).href;
    for (const es of [false, true]) {
        const viewport = es ? { width: 360, height: 800 } : { width: 1366, height: 900 };
        const page = await browser.newPage({ viewport, hasTouch: es, reducedMotion: "reduce",
            colorScheme: es ? "dark" : "light" });
        page.setDefaultTimeout(15000);
        const use = control => es ? control.tap() : control.press("Enter");
        const panel = page.locator(".xl-discovery");
        const field = name => panel.locator('[name="' + name + '"]');
        const play = panel.locator("[data-play]");
        const link = async css => new URL(await page.locator(css).evaluate(a => a.href));
        try {
            await page.goto(route(es));
            await panel.waitFor();
            assert.equal(await panel.getByRole("slider").count(), 2);
            assert.equal(await page.locator(".discovery-gallery a").count(), 6);
            assert.equal(await page.locator(".discovery-gallery img:visible").count(), 6);
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
            await checkMarkers(panel, 0, 1);
            // Reduced motion advances one sample at a time.
            await use(play);
            assert.equal(Number(await field("time").inputValue()), .25);
            await field("time").press("ArrowRight");
            assert.equal(Number(await field("time").inputValue()), .5);
            await field("zeta").fill("1");
            await field("time").fill("4");
            await checkMarkers(panel, 4, 5 * Math.exp(-4));
            assert.match(await panel.getByRole("status").innerText(), /0[.,]0916/);
            assert.equal((await link("#motion-research")).searchParams.get("zeta"), "1.00");
            assert.equal((await link("#motion-damping")).searchParams.get("time"), "4.00");

            await use(panel.locator("[data-system=pitchfork]"));
            assert.equal(await panel.getByRole("slider").count(), 3);
            assert.ok(await page.locator("#motion-research").isHidden());
            await field("start").fill("0");
            await field("time").fill("12");
            await checkMarkers(panel, 12, 0);
            await use(play);
            await checkMarkers(panel, 0, 0);
            await field("a").fill("0");
            await field("start").fill("-0.5");
            await field("time").fill("2");
            const x = -.5 / Math.sqrt(2);
            await checkMarkers(panel, 2, x);
            await use(panel.locator("[data-share]"));
            const share = new URL(await panel.locator("[readonly]").inputValue());
            assert.equal(share.hash, "#experiment");
            assert.equal(share.href, page.url());
            assert.equal((await link("#motion-run")).search, share.search);
            assert.equal((await link("#motion-pitchfork")).searchParams.get("start"), "-0.50");
            await use(page.locator(".xl-language a[hreflang]"));
            await page.waitForURL(route(!es) + share.search + share.hash);
            await panel.waitFor();
            await checkMarkers(panel, 2, x);
            await page.reload();
            await panel.waitFor();
            await checkMarkers(panel, 2, x);
            await use(panel.locator("[data-reset]"));
            await checkMarkers(panel, 0, .1);

            await page.goto(route(es) + "?lesson=damping&zeta=2.05&time=2");
            await panel.waitFor();
            assert.match(await panel.getByRole("status").innerText(), es ? /no válido/ : /Invalid link/);
            await checkMarkers(panel, 0, 1);
            await field("zeta").fill("0");
            await page.emulateMedia({ reducedMotion: "no-preference" });
            await page.locator('[data-play]').filter({ hasText: es ? /^Reproducir$/ : /^Play$/ }).waitFor();
            await use(play);
            await page.waitForFunction(() => Number(document.querySelector(".xl-discovery [name=time]").value) >= .5);
            await use(play);
            const t = Number(await field("time").inputValue());
            assert.ok(t > 0 && t < 12);
            await checkMarkers(panel, t, Math.cos(t));
            assert.equal((await link("#motion-run")).searchParams.get("time"), t.toFixed(2));
        } finally { await page.close(); }
    }
    const plain = await browser.newPage({ javaScriptEnabled: false });
    try {
        await plain.goto(route(true));
        assert.ok(await plain.locator(".xl-discovery").isHidden());
        assert.equal(await plain.locator(".discovery-gallery a:visible").count(), 6);
        for (const id of ["motion-damping", "motion-pitchfork", "motion-run"]) {
            assert.ok(await plain.locator("#" + id).isVisible());
        }
    } finally { await plain.close(); }
    console.log("Verified Discover in both languages, motion, plot, sharing and static fallback.");
}
