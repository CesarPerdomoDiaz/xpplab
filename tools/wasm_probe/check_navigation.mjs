// Check the actual colors painted by the Material theme, including states
// that automated accessibility scans often miss.
import assert from "node:assert/strict";

async function contrast(link) {
    const ratio = await link.evaluate(element => {
        function light(color) {
            return color.match(/[\d.]+/g).slice(0, 3).reduce((sum, channel, i) => {
                const c = channel / 255;
                return sum + [0.2126, 0.7152, 0.0722][i] *
                    (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
            }, 0);
        }
        let bg;
        for (let node = element; node; node = node.parentElement) {
            bg = getComputedStyle(node).backgroundColor;
            if (bg !== "rgba(0, 0, 0, 0)") break;
        }
        const a = light(getComputedStyle(element).color), b = light(bg);
        return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    });
    assert.ok(ratio >= 4.5, (await link.innerText()) + " contrast " + ratio);
    return ratio;
}

export async function checkNavigation(browser, home) {
    for (const es of [false, true]) {
        const base = new URL(es ? "learn/es/" : "", home);
        const fish = new URL(es ? "explora/" : "learn/explore/", base);
        const section = es ? "#comprueba-la-evolucion-temporal-en-xpp-lab" : "#check-the-time-series-in-xpp-lab";
        const paths = es ? ["descubre", "curso", "investiga"] : ["discover", "course", "research"];
        const page = await browser.newPage({ reducedMotion: "reduce", hasTouch: true });
        const outline = page.locator("#xl-outline");
        const active = outline.locator("a[aria-current=location]");
        const drawer = page.locator(".md-header label[for=__drawer]");
        const slug = i => new URL((es ? "" : "learn/") + paths[i] + "/", base).href;
        const jump = async hash => page.waitForFunction(value => {
            const link = document.querySelector("#xl-outline [aria-current=location]");
            return location.hash === value && link?.hash === value;
        }, hash);
        try {
            for (const colorScheme of ["dark", "light"]) {
                await page.emulateMedia({ colorScheme });
                await page.setViewportSize({ width: 1366, height: 900 });
                await page.goto(fish + section);
                await jump(section);
                const scheme = colorScheme === "dark" ? "slate" : "default";
                // Material remembers the first choice on subsequent visits.
                if (await page.locator("body").getAttribute("data-md-color-scheme") !== scheme) {
                    await page.locator("[data-md-component=palette] label:visible").click();
                    await page.waitForFunction(s => document.body.dataset.mdColorScheme === s, scheme);
                }
                const current = page.locator(".md-sidebar a[aria-current=page]");
                assert.equal(await current.evaluate(a => a.href), fish.href);
                await contrast(current);
                await contrast(active);
                const toggle = page.locator(".xl-outline-toggle");
                await toggle.press("Enter");
                assert.ok(await outline.isHidden());
                await toggle.press("Space");
                assert.ok(await outline.isVisible());
                await contrast(toggle);
                const download = page.locator('a[download="fish.ode"]');
                const ratio = await contrast(download);
                const primary = page.locator("article .md-button--primary").first();
                await contrast(primary);
                for (const button of [download, primary]) {
                    await button.hover();
                    await contrast(button);
                    await page.mouse.move(0, 0);
                    // Enter by keyboard. A programmatic focus after a mouse
                    // event intentionally leaves :focus-visible off in Firefox.
                    await button.press("Tab");
                    await page.keyboard.press("Shift+Tab");
                    await contrast(button);
                    assert.ok(await button.evaluate(el => el.matches(":focus-visible") &&
                        getComputedStyle(el).outlineStyle !== "none"), await button.innerText());
                }
                console.log(colorScheme + " · " + (await download.innerText()) + " · " + ratio.toFixed(2) + ":1");
                await outline.locator('a[href="#experiment"]').press("Enter");
                await jump("#experiment");
                await page.waitForFunction(() => document.activeElement?.id === "experiment");
                await page.setViewportSize({ width: 360, height: 800 });
                // Material closes the drawer shortly after a hash navigation.
                // Make a new visit instead of reusing the desktop document.
                await page.goto("about:blank");
                await page.goto(fish + section, { waitUntil: "networkidle" });
                await jump(section);
                await drawer.press("Enter");
                const label = page.locator("label.md-nav__link[for=__toc]");
                await page.waitForFunction(() => document.activeElement?.htmlFor === "__toc");
                await page.keyboard.press("Enter");
                await page.waitForFunction(() => document.activeElement?.getAttribute("aria-current") === "location");
                await page.keyboard.press("Escape");
                await page.waitForFunction(() => document.activeElement?.htmlFor === "__drawer" &&
                    !document.getElementById("__drawer").checked);
                // Start a separate visit by touch, with no keyboard state.
                await page.reload({ waitUntil: "networkidle" });
                await jump(section);
                await drawer.tap();
                await page.waitForFunction(() => document.getElementById("__drawer").checked);
                await label.tap();
                await page.waitForFunction(() => document.getElementById("__toc").checked);
                await outline.locator('a[href="#experiment"]').tap();
                await jump("#experiment");
                await page.waitForFunction(() => !document.getElementById("__drawer").checked);
            }

            await page.goto(base.href, { waitUntil: "networkidle" });
            const cards = page.locator(".xl-paths--home a");
            assert.equal(await cards.count(), 3);
            for (let i = 0; i < 3; i++) {
                const link = cards.nth(i);
                assert.equal(await link.evaluate(a => a.href), slug(i));
                const box = await link.boundingBox();
                assert.ok(box.width >= 44 && box.height >= 44 && box.y + box.height <= 800);
            }
            await cards.first().tap();
            await page.waitForURL(slug(0));
            const switcher = page.locator(".xl-paths a");
            await page.locator('.xl-discovery:visible [name="zeta"]').fill("1.45");
            await page.locator('.xl-discovery [name="time"]').fill("3.25");
            await switcher.nth(2).tap();
            await page.waitForURL(url => url.href.startsWith(slug(2)));
            for (const i of [2, 0]) {
                await page.locator(".xl-paths a[aria-current=page]").waitFor();
                assert.equal(await switcher.nth(i).getAttribute("aria-current"), "page");
                for (const [name, value] of [["zeta", 1.45], ["time", 3.25]]) {
                    const field = page.locator('article input[name="' + name + '"]:visible');
                    await field.waitFor();
                    assert.equal(Number(await field.inputValue()), value);
                }
                await switcher.nth(i === 2 ? 0 : 1).tap();
            }
            await page.waitForURL(slug(1));
            await page.setViewportSize({ width: 1366, height: 900 });
            await outline.locator('a[href="#module-4"]').press("Enter");
            await jump("#module-4");
            await page.locator(".xl-language a[hreflang]").press("Enter");
            await page.waitForURL(new URL(es ? "learn/course/#module-4" : "learn/es/curso/#module-4", home).href);
            await jump("#module-4");
        } finally {
            await page.close();
        }
    }
}
