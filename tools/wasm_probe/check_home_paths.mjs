// Follow the site's learner routes from its home page, including under /xpplab/dev/.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { checkExplore } from "./check_explore.mjs";
import { checkClassroom } from "./check_classroom.mjs";
import { checkCourse } from "./check_course.mjs";
import { checkDiscover } from "./check_discover.mjs";
import { checkNavigation } from "./check_navigation.mjs";
import { checkResearch } from "./check_research.mjs";
import { checkMethods } from "./check_methods.mjs";
import { checkNotebookTranslation } from "./check_notebook_translation.mjs";

const [home, modules, output, scope] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const versions = JSON.parse(await fs.readFile(new URL("../docs_versions.json", import.meta.url), "utf8"));
await fs.mkdir(output, { recursive: true });

// Pin the published lessons independently of the catalogue. A later lesson
// can be added without losing the links to the original four course parts.
const lessons = ["NZEV180gMWU", "PW4pZIWf0oU", "4UH9TljcPI0", "cxIJp0ttWbE"];
const catalogue = JSON.parse(await fs.readFile(new URL("../video_catalogue.json", import.meta.url), "utf8"));
const library = es => new URL(es ? "learn/es/videoteca/" : "videos/", home).href;
const course = es => new URL(es ? "learn/es/curso-en-video/" : "learn/video-course/", home).href;
const media = /^https?:\/\/(?:[^/]+\.)?(?:youtube(?:-nocookie)?\.com|youtu\.be|ytimg\.com|googlevideo\.com)\//i;

async function blockMedia(page) {
    const requests = [];
    await page.route(media, route => {
        requests.push(route.request().url());
        return route.abort();
    });
    return requests;
}

async function checkVideoCards(page, es, scripts) {
    await page.waitForLoadState("load");
    const videos = page.locator(".xl-video[data-youtube]");
    const ids = await videos.evaluateAll(cards => cards.map(c => c.dataset.youtube));
    assert.equal(new Set(ids).size, ids.length, "Duplicate video card");
    for (const id of ids) assert.ok(lessons.includes(id) || catalogue.videos.some(video => video.id === id),
        "Unlisted video " + id);
    assert.equal(await page.locator("iframe[src*='youtube']").count(), 0);
    const summaries = {};
    for (const [index, id] of lessons.entries()) {
        assert.ok(ids.includes(id), "Missing video " + id);
        const card = videos.and(page.locator("#video-" + id));
        assert.ok(await card.getByRole("heading", { level: 3 }).isVisible());
        assert.equal(await card.getAttribute("data-youtube"), id);
        const audio = card.locator(".xl-video-language");
        assert.ok(await audio.isVisible());
        assert.match(await audio.innerText(), es ? /Audio en inglés/ : /English audio/);
        assert.match(await audio.innerText(), es ? /subtítulos|CC/i : /captions|CC/i);
        const summary = card.locator(".xl-video-summary");
        assert.ok(await summary.isVisible());
        summaries[id] = (await summary.innerText()).trim();
        assert.ok(summaries[id].split(/\s+/).length > 5, "Missing lesson summary " + id);
        const watch = card.getByRole("link", { name: es ? /Ver en YouTube/ : /Watch on YouTube/ });
        assert.ok(await watch.isVisible());
        assert.equal(await watch.getAttribute("href"), "https://www.youtube.com/watch?v=" + id);
        const load = card.locator("button");
        assert.equal(await load.count(), 1);
        assert.equal(await load.isVisible(), scripts);
        if (scripts) {
            assert.equal(await load.getAttribute("aria-expanded"), "false");
            assert.match(await load.innerText(), es ? /Cargar reproductor/ : /Load YouTube player/);
        }
        const part = "#part-" + (index + 1);
        const lesson = card.locator('a[href$="' + part + '"]');
        assert.ok(await lesson.isVisible());
        assert.equal(await lesson.evaluate(a => a.href), course(es) + part);
    }
    assert.equal(new Set(Object.values(summaries)).size, lessons.length);
    return summaries;
}

async function checkVideoRoutes(browser, touch, name) {
    const viewport = touch ? { width: 360, height: 800 } : { width: 1366, height: 900 };
    const page = await browser.newPage({ viewport, hasTouch: touch, reducedMotion: "reduce" });
    page.setDefaultTimeout(10000);
    const requests = await blockMedia(page);
    const follow = link => touch ? link.tap() : link.press("Enter");
    const language = page.locator(".xl-language");
    const counterpart = language.getByRole("link");
    let english;
    for (const es of [false, true]) {
        await page.goto(library(es));
        const summaries = await checkVideoCards(page, es, true);
        if (!es) english = summaries;
        else for (const id of lessons) assert.notEqual(summaries[id], english[id], "Untranslated summary " + id);
        assert.equal(await language.locator("[aria-current=page]").innerText(), es ? "Español" : "English");
        assert.equal(await counterpart.innerText(), es ? "English" : "Español");
        const box = await counterpart.boundingBox();
        assert.ok(box && box.width >= 44 && box.height >= 44 && box.x >= 0 && box.y >= 0 &&
            box.x + box.width <= viewport.width && box.y + box.height <= viewport.height);
        if (!touch) {
            // The language switch must be reachable in the normal tab order.
            for (let i = 0; i < 6 && !await counterpart.evaluate(a => a.matches(":focus-visible")); i++)
                await page.keyboard.press("Tab");
            assert.ok(await counterpart.evaluate(a => a.matches(":focus-visible") &&
                getComputedStyle(a).outlineStyle !== "none"));
        }
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
        for (const id of lessons) {
            const hash = "#video-" + id;
            await page.goto(library(es) + hash);
            await page.locator(hash + ":target").waitFor();
            await page.waitForFunction(url => document.querySelector(".xl-language a").href === url,
                library(!es) + hash);
        }
        await follow(counterpart);
        await page.waitForURL(library(!es) + "#video-" + lessons.at(-1));
        await page.locator("#video-" + lessons.at(-1) + ":target").waitFor();
        await follow(page.locator("#video-" + lessons[2] + ' a[href$="#part-3"]'));
        await page.waitForURL(course(!es) + "#part-3");
        await page.locator("#part-3:target").waitFor();
        await follow(counterpart);
        await page.waitForURL(course(es) + "#part-3");
        await page.locator("#part-3:target").waitFor();
        for (let i = 1; i <= 4; i++) assert.ok(await page.locator("#part-" + i).isVisible());
        assert.equal(await page.locator("html").getAttribute("lang"), es ? "es" : "en");
        await checkContentLinks(page);
    }
    assert.deepEqual(requests, [], "Unsolicited video request");
    await page.close();
    console.log(name + (touch ? " mobile" : " desktop") + " verified bilingual videos and course links.");
}

async function checkContentLinks(page) {
    const broken = await page.getByRole("article").evaluate(async article => {
        const pages = new Map();
        const failures = [];
        for (const a of article.querySelectorAll("a[href]")) {
            const url = new URL(a.href);
            if (url.origin !== location.origin) continue;
            const fragment = decodeURIComponent(url.hash.slice(1));
            url.hash = "";
            if (!pages.has(url.href)) {
                const response = await fetch(url);
                if (!response.ok) failures.push(url.pathname + " (" + response.status + ")");
                pages.set(url.href, new DOMParser().parseFromString(await response.text(), "text/html"));
            }
            if (fragment && !pages.get(url.href).getElementById(fragment)) failures.push(a.href);
        }
        return failures;
    });
    assert.deepEqual(broken, []);
}

async function checkStudies(page, es) {
    const studies = page.locator(".xl-studies");
    const cards = studies.locator("section[id^='study-']");
    assert.ok(await cards.count() > 0);
    for (const card of await cards.all()) {
        const title = await card.getByRole("heading", { level: 3 }).innerText();
        const links = card.getByRole("link");
        assert.equal(await links.count(), 4);
        for (const link of await links.all()) {
            const name = await link.innerText() + " · " + title;
            assert.equal(await studies.getByRole("link", { name, exact: true }).count(), 1, name);
            const url = new URL(await link.getAttribute("href"), page.url());
            assert.equal(url.origin, new URL(page.url()).origin);
            const result = await page.request.get(url.href);
            assert.ok(result.ok(), url.href);
            const filename = await link.getAttribute("download");
            if (filename) {
                assert.equal(filename, url.pathname.split("/").at(-1));
                if (filename.endsWith(".ode")) assert.match(await result.text(), /\bdone\b/i);
                else {
                    assert.match(filename, /\.ipynb$/);
                    assert.ok((await result.json()).cells.some(c => c.cell_type === "code"));
                    const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
                    assert.equal(file.suggestedFilename(), filename);
                    const raw = await fs.readFile(await file.path(), "utf8");
                    assert.equal(raw, await result.text());
                    if (es) {
                        const english = await page.request.get(new URL("gallery/notebooks/" + filename, home).href);
                        assert.ok(english.ok(), filename);
                        checkNotebookTranslation(await english.text(), raw, filename);
                    }
                }
            } else {
                assert.equal((await result.text()).match(/<html\b[^>]*\blang="([^"]+)"/i)?.[1], es ? "es" : "en");
            }
        }
    }
}

async function checkIndex(page, home) {
    const index = page.getByRole("navigation", { name: "All documentation pages" });
    await index.waitFor();
    const missing = await index.evaluate(async (nav, home) => {
        const canonical = document.querySelector('link[rel="canonical"]').href;
        const canonicalHome = new URL("../", canonical);
        const response = await fetch(new URL("sitemap.xml", home));
        if (!response.ok) throw new Error("Missing documentation sitemap");
        const xml = new DOMParser().parseFromString(await response.text(), "application/xml");
        const targets = new Set([...nav.querySelectorAll("a[href]")].map(link => link.href));
        targets.add(location.href);
        const counterpart = document.querySelector(".xl-language a[hreflang=es]").href;
        const esIndex = await fetch(counterpart);
        if (!esIndex.ok) throw new Error("Missing Spanish index");
        const doc = new DOMParser().parseFromString(await esIndex.text(), "text/html");
        const links = doc.querySelectorAll('nav[aria-label="Todas las páginas"] a[href]');
        const translated = new Set([counterpart, ...Array.from(links, a =>
            new URL(a.getAttribute("href"), counterpart).href)]);
        const root = new URL("learn/es/", home).href;
        if ([...targets].some(u => u.startsWith(root)) ||
            [...translated].some(u => !u.startsWith(root))) throw new Error("Mixed-language index");
        const pages = [...xml.querySelectorAll("loc")].map(node => new URL(node.textContent))
            .filter(url => url.origin === canonicalHome.origin && url.pathname.startsWith(canonicalHome.pathname));
        if (!pages.some(url => url.href === canonical)) throw new Error("Index missing from canonical sitemap");
        // mkdocstrings renders nested Markdown independently of the page.
        // Language selection must keep the original English glossary there.
        const api = await fetch(new URL("python/reference/", home));
        const reference = new DOMParser().parseFromString(await api.text(), "text/html");
        if (!api.ok || ![...reference.querySelectorAll("article abbr")].some(term =>
            term.textContent === "continuation" && term.title.includes("parameter")))
            throw new Error("Missing glossary in Python API descriptions");
        const pairedEnglish = new Set();
        const vocabulary = new Map([
            ["HB", /bifurcación de Hopf/], ["LP", /punto límite/],
            ["MX", /no logró converger/], ["SNIC", /círculo invariante/],
        ]);
        const definitions = new Set();
        const spanishLinks = [];
        for (const url of translated) {
            const response = await fetch(url);
            const es = new DOMParser().parseFromString(await response.text(), "text/html");
            const enLink = es.querySelector(".xl-language a[hreflang=en]");
            if (!response.ok || es.documentElement.lang !== "es" || !enLink) throw new Error(url);
            const enUrl = new URL(enLink.getAttribute("href"), url).href;
            if (!targets.has(enUrl)) throw new Error("Unindexed English page: " + enUrl);
            pairedEnglish.add(enUrl);
            const en = new DOMParser().parseFromString(await (await fetch(enUrl)).text(), "text/html");
            const esLink = en.querySelector(".xl-language a[hreflang=es]");
            if (en.documentElement.lang !== "en" || !esLink ||
                new URL(esLink.getAttribute("href"), enUrl).href !== url) throw new Error("Bad round trip: " + url);
            const downloads = (doc, base) => [...doc.querySelectorAll("article a[href]")].flatMap(a => {
                const href = a.getAttribute("href");
                const link = new URL(href, base);
                if (link.origin !== location.origin || !/\.(ode|ipynb|py)$/.test(link.pathname)) return [];
                const filename = decodeURIComponent(link.pathname.split("/").at(-1));
                if (a.getAttribute("download") !== filename) throw new Error("Missing download attribute: " + href);
                // Notebook routes change with the language. Model and script paths must match exactly.
                return [filename.endsWith(".ipynb") ? filename : link.href];
            }).sort();
            if (downloads(en, enUrl).join("|") !== downloads(es, url).join("|"))
                throw new Error("Different English and Spanish downloads: " + enUrl);
            for (const [site, base, spanish] of [[es, url, true], [en, enUrl, false]]) {
                const palette = [...site.querySelectorAll('input[name="__palette"]')].map(e => e.getAttribute("aria-label"));
                const expected = spanish ? ["Modo oscuro", "Modo claro"] : ["Dark mode", "Light mode"];
                if (palette.join("|") !== expected.join("|")) throw new Error("Palette labels on " + base);
                for (const link of site.querySelectorAll("a.headerlink")) {
                    if (link.title !== (spanish ? "Enlace permanente" : "Permanent link"))
                        throw new Error("Heading link tooltip on " + base);
                }
                if (spanish) for (const term of site.querySelectorAll("article abbr")) {
                    const rule = vocabulary.get(term.textContent);
                    if (!rule) continue;
                    if (!rule.test(term.title)) throw new Error("Definition of " + term.textContent + " on " + base);
                    definitions.add(term.textContent);
                }
                for (const a of site.querySelectorAll("article a[href]")) {
                    const address = new URL(a.getAttribute("href"), base);
                    address.hash = "";
                    address.search = "";
                    if (address.pathname.endsWith(".ipynb") && address.origin === location.origin &&
                        address.href.startsWith(root + "cuadernos/") !== spanish)
                        throw new Error("Wrong notebook language on " + base + ": " + address.href);
                    if (a.hreflang && address.origin === location.origin) {
                        // Explicit comparisons in technical reports link to both editions.
                        const expected = a.hreflang === "es" ? translated : targets;
                        if (!expected.has(address.href)) throw new Error("Incorrect hreflang on " + a.href);
                        continue;
                    }
                    if (spanish) spanishLinks.push([base, address.href]);
                    else if (translated.has(address.href))
                        throw new Error("Unexpected Spanish link on " + base + ": " + address.href);
                }
                for (const a of site.querySelectorAll(".md-nav--primary a[href], .md-tabs a[href], .md-footer__link")) {
                    const address = new URL(a.getAttribute("href"), base);
                    if (address.origin === location.origin && address.href.startsWith(root) !== spanish)
                        throw new Error("Wrong language in navigation on " + base + ": " + address.href);
                }
            }
        }
        const learn = new URL("learn/", home).href;
        const lessons = [...targets].filter(url => url.startsWith(learn));
        if (lessons.length < 18 || lessons.some(url => !pairedEnglish.has(url)))
            throw new Error("Every learner page needs a Spanish counterpart");
        if (pairedEnglish.size !== targets.size || translated.size !== targets.size)
            throw new Error("Every documentation page needs a reciprocal translation");
        if (definitions.size !== vocabulary.size) throw new Error("Missing Spanish glossary definitions");
        for (const [base, href] of spanishLinks) {
            if (pairedEnglish.has(href)) throw new Error("Use the Spanish translation on " + base + ": " + href);
        }
        return pages
            .map(url => new URL(url.pathname.slice(canonicalHome.pathname.length), home).href)
            .filter(url => !targets.has(url) && !translated.has(url));
    }, home);
    assert.deepEqual(missing, [], "every sitemap page has a link in its own index");
}

for (const [name, engine, options] of [["chrome", chromium, { channel: "chrome" }], ["firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        await checkExplore(browser, home);
        await checkClassroom(browser, home);
        await checkNavigation(browser, home);
        await checkDiscover(browser, home);
        await checkCourse(browser, home);
        await checkResearch(browser, home);
        await checkMethods(browser, home);
        // A bookmark and its counterpart must also work as ordinary HTML links.
        const plain = await browser.newPage({ javaScriptEnabled: false });
        const plainMedia = await blockMedia(plain);
        await plain.goto(new URL("learn/ecology/", home).href);
        assert.equal(await plain.locator('head link[rel="alternate"][hreflang="es"]').evaluate(a => a.href),
            new URL("learn/es/ecologia/", home).href);
        await plain.locator(".xl-language a[hreflang=es]").click();
        await plain.waitForURL(new URL("learn/es/ecologia/", home).href);
        assert.equal(await plain.locator("html").getAttribute("lang"), "es");
        await plain.locator(".xl-language a[hreflang=en]").click();
        await plain.waitForURL(new URL("learn/ecology/", home).href);
        await plain.goto(library(false));
        await checkVideoCards(plain, false, false);
        await plain.locator(".xl-language a[hreflang=es]").click();
        await plain.waitForURL(library(true));
        await checkVideoCards(plain, true, false);
        assert.deepEqual(plainMedia, []);
        await plain.locator('.xl-studies a[href$="/lorenz/"]').click();
        await plain.waitForURL(new URL("learn/es/lorenz/", home).href);
        await plain.close();
        // Test a future card without publishing a video or contacting YouTube.
        const fixture = await browser.newPage();
        const embeds = [];
        await fixture.route("https://www.youtube-nocookie.com/**", route => {
            const url = route.request().url();
            embeds.push(url);
            return route.fulfill({ contentType: "text/html", body: "<p>Offline fixture</p>" });
        });
        await fixture.goto(new URL("videos/", home).href);
        await fixture.setContent('<article class="xl-video" data-youtube="TEST_ONLY_1">' +
            '<h3>Offline fixture</h3><button hidden>Load</button></article>');
        await fixture.addScriptTag({ url: new URL("javascripts/video.js", home).href });
        assert.deepEqual(embeds, []);
        await fixture.getByRole("button", { name: "Load" }).press("Enter");
        await fixture.frameLocator("iframe").getByText("Offline fixture").waitFor();
        assert.deepEqual(embeds, ["https://www.youtube-nocookie.com/embed/TEST_ONLY_1"]);
        assert.equal(await fixture.locator("iframe").getAttribute("title"), "Offline fixture");
        await fixture.getByRole("button", { name: /Close player/ }).press("Enter");
        assert.equal(await fixture.locator("iframe").count(), 0);
        assert.equal(await fixture.locator("button:focus").getAttribute("aria-expanded"), "false");
        await fixture.close();
        for (const touch of [false, true]) await checkVideoRoutes(browser, touch, name);
        if (scope === "videos") continue;
        const studies = await browser.newPage();
        await studies.goto(new URL("gallery/", home).href);
        await studies.locator('[data-model-study="lorenz.ode"] a[href$="#study-lorenz"]').click();
        await studies.locator("#study-lorenz:target").waitFor();
        await studies.waitForLoadState("domcontentloaded");
        const counterpart = studies.locator(".xl-language a[hreflang=es]");
        assert.equal(await counterpart.evaluate(a => a.href), new URL("learn/es/videoteca/#study-lorenz", home).href,
            JSON.stringify(await studies.evaluate(() => [location.href, document.querySelector(".xl-language").outerHTML])));
        assert.equal(await counterpart.getAttribute("target"), "_self");
        await counterpart.click();
        await studies.locator('html[lang="es"]').waitFor({ state: "attached" });
        await studies.waitForLoadState("load");
        await studies.waitForFunction(() => location.hash === "#study-lorenz" &&
            !location.search && document.querySelector("#study-lorenz:target"), null, { timeout: 5000 });
        const destination = await studies.evaluate(() => ({
            address: location.href,
            target: document.querySelector(":target")?.id,
            entry: performance.getEntriesByType("navigation")[0]?.name
        }));
        assert.equal(destination.address, new URL("learn/es/videoteca/#study-lorenz", home).href,
            JSON.stringify(destination));
        assert.equal(destination.target, "study-lorenz");
        await studies.locator("#study-lorenz:target").waitFor();
        await studies.close();
        for (const es of [false, true]) {
            const search = await browser.newPage({ viewport: { width: 1366, height: 900 } });
            await search.goto(new URL(es ? "learn/es/videoteca/" : "videos/", home).href);
            const query = search.locator('[data-md-component="search-query"]');
            // Material reads the query on keyup or worker readiness. A
            // programmatic fill can miss both on an already indexed page.
            await query.click();
            await query.pressSequentially("Lorenz");
            const hits = search.locator(".md-search-result__list a[href]");
            const lesson = new URL(es ? "learn/es/lorenz/" : "learn/lorenz/", home).href;
            await search.waitForFunction(url => Array.from(
                document.querySelectorAll(".md-search-result__list a[href]")
            ).some(a => a.href.startsWith(url)), lesson);
            await hits.first().waitFor();
            const links = await hits.evaluateAll(anchors => anchors.map(a => a.href));
            const prefix = new URL("learn/es/", home).href;
            assert.ok(links.every(link => link.startsWith(prefix) === es), JSON.stringify(links));
            assert.ok(links.some(link => link.startsWith(lesson)));
            await search.close();
        }
        for (const [device, viewport] of [
            ["phone", { width: 360, height: 800 }], ["desktop", { width: 1366, height: 900 }],
        ]) {
            const touch = device === "phone";
            const page = await browser.newPage({ viewport, hasTouch: touch, reducedMotion: "reduce" });
            const thirdPartyMedia = [], misplacedSitemaps = [];
            page.on("request", r => {
                if (r.url().endsWith("/sitemap.xml") && r.url() !== new URL("sitemap.xml", home).href)
                    misplacedSitemaps.push(r.url());
                if (/(^|\.)(youtube(-nocookie)?\.com|ytimg\.com|googlevideo\.com)$/.test(new URL(r.url()).hostname))
                    thirdPartyMedia.push(r.url());
            });
            page.setDefaultTimeout(15000);
            const follow = link => touch ? link.tap() : link.press("Enter");
            const nav = page.getByRole("navigation", { name: "Browser labs and lessons" });
            const status = page.locator("#xpplab-browser").getByRole("status");
            async function start(label) {
                await page.goto(home);
                await follow(nav.getByRole("link", { name: label, exact: true }));
            }
            await page.goto(home);
            await nav.waitFor();
            const channel = "https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q";
            const promo = page.locator(".xl-outreach");
            for (const es of [false, true]) {
                if (es) await page.goto(new URL("learn/es/", home).href);
                await promo.waitFor();
                const courseLink = page.getByRole("article").getByRole("link", {
                    name: es ? "Curso en vídeo" : "Video course", exact: true,
                }).first();
                assert.ok(await courseLink.isVisible());
                assert.equal(await courseLink.evaluate(a => a.href), course(es));
                assert.equal(await promo.locator(".xl-channel").getAttribute("href"), channel);
                assert.equal(await page.locator(".xl-outreach-footer a").last().getAttribute("href"), channel);
                const title = es ? "Videoteca" : "Video Library";
                await follow(promo.getByRole("link", { name: title, exact: true }));
                await page.getByRole("heading", { name: title, level: 1 }).waitFor();
                assert.equal(await page.locator(".xl-topics li").count() >= 11, true);
                assert.equal(await page.locator("article a[href*='sub_confirmation']").getAttribute("href"),
                    channel + "?sub_confirmation=1");
                assert.equal(await page.locator("iframe[src*='youtube']").count(), 0);
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
                await page.waitForLoadState("domcontentloaded");
                const alternates = await page.locator('head link[rel="alternate"][hreflang]')
                    .evaluateAll(links => Object.fromEntries(links.map(a => [a.hreflang, a.href])));
                assert.deepEqual(alternates, {
                    en: new URL("videos/", home).href, es: new URL("learn/es/videoteca/", home).href,
                });
                if (device === "desktop") await checkStudies(page, es);
                const guide = page.locator(".xl-studies a[href$='/lorenz/']");
                await follow(guide);
                await page.waitForURL(new URL(es ? "learn/es/lorenz/" : "learn/lorenz/", home).href);
                const experiment = page.locator(".xl-companion");
                for (const ext of ["ode", "ipynb"]) {
                    const target = await experiment.locator('a[href$="lorenz.' + ext + '"]').first().getAttribute("href");
                    assert.equal((await page.request.get(new URL(target, page.url()).href)).status(), 200);
                }
                await follow(experiment.locator("a[href*='lesson=lorenz']").first());
                await status.filter({ hasText: es ? "4001 muestras" : "4001 samples" }).waitFor();
                assert.equal(await page.locator("[data-vertical] option:checked").innerText(), "Z");
                assert.equal(await page.locator("html").getAttribute("lang"), es ? "es" : "en");
                if (es) {
                    await follow(page.locator(".xl-language a[hreflang=en]"));
                    await page.waitForURL(new URL("lab/?lesson=lorenz", home).href);
                    await status.filter({ hasText: "4001 samples" }).waitFor();
                    assert.equal(await page.locator("[data-vertical] option:checked").innerText(), "Z");
                }
            }
            assert.deepEqual(thirdPartyMedia, []);
            await page.goto(home);
            await nav.waitFor();
            const picker = page.locator("summary").filter({ hasText: "Choose documentation version" });
            await follow(picker);
            const choices = page.getByRole("navigation", { name: "Documentation versions", exact: true });
            for (const [version] of versions) {
                assert.equal(await choices.getByRole("link", { name: version, exact: true }).getAttribute("href"),
                    "https://cesarperdomodiaz.github.io/xpplab/" + version + "/");
            }
            await follow(picker);
            if (device === "desktop") await checkContentLinks(page);
            assert.equal(await nav.getByRole("link").count(), 4);
            for (const link of await nav.getByRole("link").all()) {
                const box = await link.boundingBox();
                assert.ok(box && box.x >= 0 && box.x + box.width <= viewport.width &&
                    box.y >= 0 && box.y + box.height <= viewport.height && box.height >= 44,
                    name + " " + device + " first-screen link: " + await link.innerText());
            }
            await page.screenshot({ path: path.join(output, name + "-" + device + "-home.png") });
            const article = page.getByRole("article");
            await follow(article.getByRole("link", { name: "Documentation index", exact: true }));
            await checkIndex(page, home);
            const languages = page.locator(".xl-language");
            const choose = label => follow(languages.getByRole("link", { name: label, exact: true }));
            await choose("Español");
            await follow(page.getByRole("navigation", { name: "Todas las páginas" })
                .getByRole("link", { name: "Tu primera simulación", exact: true }));
            await page.getByRole("heading", { level: 1, name: /Tu primera simulación/ }).waitFor();
            await follow(article.getByRole("link", { name: "Construye tu primer modelo", exact: true }));
            const population = await article.locator("tbody tr").last().innerText();
            assert.match(population, /1,728351/);
            assert.match(population, /2,407212/);
            await follow(article.getByRole("link", { name: "Práctica de neurociencia", exact: true }));
            await article.getByRole("heading", { level: 1, name: /Neurociencia/ }).waitFor();
            for (const key of ["leak", "theta", "fhn"]) {
                for (const [label, ext] of [[`Modelo ${key}.ode`, "ode"], [`Cuaderno ${key}`, "ipynb"]]) {
                    const link = article.getByRole("link", { name: label, exact: true });
                    const url = new URL(await link.getAttribute("href"), page.url());
                    const result = await page.request.get(url.href);
                    assert.equal(result.status(), 200);
                    if (ext === "ode") assert.match(await result.text(), /^# .*\.ode/m);
                    else assert.ok((await result.json()).cells.some(cell => cell.cell_type === "code"));
                }
            }
            await choose("English");
            await article.getByRole("heading", { level: 1, name: /Neuroscience/ }).waitFor();
            await choose("Español");
            await article.getByRole("heading", { level: 1, name: /Neurociencia/ }).waitFor();
            await page.goto(new URL("learn/es/primera-simulacion/", home).href);
            await follow(article.getByRole("link", { name: "instalación", exact: true }));
            await follow(article.getByRole("link", { name: "práctica de escritorio y Python", exact: true }));
            await page.getByRole("heading", { level: 1, name: /Simular en el escritorio y en Python/ }).waitFor();
            const feedback = new URL(await article.getByRole("link", { name: "Enviar comentarios" }).getAttribute("href"));
            assert.equal(feedback.searchParams.get("template"), "feedback.yml");
            assert.match(feedback.searchParams.get("feedback"), /learn\/es\/escritorio-python\//);
            // The Material edit icon and the article footer are both localized.
            const edits = article.getByRole("link", { name: "Editar esta página", exact: true });
            assert.equal(await edits.count(), 2);
            for (const edit of await edits.all()) {
                assert.match(await edit.getAttribute("href"), /edit\/main\/docs\/learn\/es\/escritorio-python\.md$/);
            }
            assert.equal(await page.evaluate(() => localStorage.getItem("xpplab.docs.language")), "es");
            await page.goto(home, { waitUntil: "commit" });
            await page.waitForURL(new URL("learn/es/", home).href, { waitUntil: "domcontentloaded" });
            await follow(page.getByRole("navigation", { name: "Laboratorios y prácticas" })
                .getByRole("link", { name: "Tu primera simulación", exact: true }));
            await choose("English");
            await article.getByRole("heading", { level: 1, name: /Your first simulation/ }).waitFor();
            assert.equal(await page.evaluate(() => localStorage.getItem("xpplab.docs.language")), "en");
            await choose("Español");
            await article.getByRole("heading", { level: 1, name: /Tu primera simulación/ }).waitFor();
            await follow(article.getByRole("link", { name: "Abrir la simulación", exact: true }));
            await status.filter({ hasText: "201 muestras" }).waitFor();
            await page.getByLabel("rate", { exact: true }).fill("1.25");
            await page.getByLabel("X en t=0", { exact: true }).fill("0.75");
            await follow(page.getByRole("button", { name: "Simular", exact: true }));
            await status.filter({ hasText: "201 muestras" }).waitFor();
            const saved = page.waitForEvent("download");
            await follow(page.getByRole("button", { name: "Exportar CSV", exact: true }));
            const csv = await fs.readFile(await (await saved).path(), "utf8");
            const last = csv.trim().split(/\r?\n/).at(-1).split(",").map(Number);
            assert.ok(Math.abs(last[0] - 2) < 1e-5 && Math.abs(last[1] - 3/(1+3*Math.exp(-2.5))) < 2e-5);
            await page.goto(new URL("reference/run/#examples", home).href);
            await choose("Español");
            await page.waitForURL(new URL("learn/es/reference/run/#examples", home).href);
            assert.match(await page.locator("article h2#examples").innerText(), /Ejemplos/);
            await choose("English");
            await page.waitForURL(new URL("reference/run/#examples", home).href);
            await page.goto(new URL("learn/es/epidemias/", home).href);
            await choose("English");
            await page.waitForURL(new URL("learn/epidemics/", home).href);
            await start("Simulation lab");
            await page.locator("#lab-model option:checked").waitFor({ state: "attached" });
            await follow(page.getByRole("button", { name: "Run simulation" }));
            await status.filter({ hasText: "401 samples" }).waitFor();
            await start("Bifurcation lab");
            await page.locator("#auto-model option:checked").waitFor({ state: "attached" });
            await follow(page.getByRole("button", { name: "Continue equilibria" }));
            await status.filter({ hasText: "diagram samples" }).waitFor();
            await start("Build your first model");
            await follow(page.getByRole("article").getByRole("link", { name: "Run in the browser" }));
            await status.filter({ hasText: "201 samples" }).waitFor();
            await start("Classroom sequence");
            await page.locator("h2#classroom-sequence").waitFor();
            assert.equal(new URL(page.url()).hash, "#classroom-sequence");
            await follow(page.getByRole("article").getByRole("link", { name: "Rest and firing", exact: true }));
            await page.locator('[id="1-simulate-rest-and-firing"]').waitFor();
            assert.equal(new URL(page.url()).hash, "#1-simulate-rest-and-firing");
            console.log(name + " " + device + " passed both lab runs, logistic lesson and classroom exercise.");
            await page.addInitScript(() => Object.defineProperty(window, "localStorage", {
                get() { throw new DOMException("Storage blocked", "SecurityError"); },
            }));
            await page.goto(home);
            await choose("Español");
            await page.waitForURL(new URL("learn/es/", home).href);
            await choose("English");
            await page.waitForURL(home);
            assert.deepEqual(misplacedSitemaps, []);
            await page.close();
        }
    } finally {
        await browser.close();
    }
}
