import assert from "node:assert/strict";

// Count actual trajectory pixels, ignoring axis lines, labels and transparency.
export async function paintedExtent(canvas, scheme) {
    return canvas.evaluate((element, palette) => {
        const { width, height } = element;
        const { data } = element.getContext("2d").getImageData(0, 0, width, height);
        const [r, g, b] = palette === "slate" ? [109, 195, 255] : [20, 89, 141];
        let xmin = width, xmax = -1, ymin = height, ymax = -1, count = 0;
        for (let y = 0; y < height; ++y) {
            for (let x = 0; x < width; ++x) {
                const i = 4 * (y * width + x);
                if (data[i] !== r || data[i+1] !== g || data[i+2] !== b || data[i+3] < 128) continue;
                xmin = Math.min(xmin, x); xmax = Math.max(xmax, x);
                ymin = Math.min(ymin, y); ymax = Math.max(ymax, y);
                ++count;
            }
        }
        return { count, xmin, xmax, ymin, ymax };
    }, scheme);
}

export async function checkStationary(page, panel, setPalette, downloadText) {
    const source = panel.getByLabel("ODE source", { exact: true });
    const orbit = panel.locator("[data-orbit]");
    const run = panel.getByRole("button", { name: "Run simulation" });
    const exportCsv = panel.getByRole("button", { name: "Export CSV" });
    const originalPalette = await page.locator("body").getAttribute("data-md-color-scheme");
    const status = panel.getByRole("status").filter({ hasText: "41 samples" });

    for (const [model, heading] of [
        ["init x=2\nx'=0\naux q=3\ndone", "T,X,Q"],
        ["x'=0\ny'=0\ninit x=2,y=3\ndone", "T,X,Y"],
    ]) {
        await source.fill(model);
        await run.click();
        await status.waitFor();
        const csv = await downloadText(page, exportCsv);
        const [header, ...rows] = csv.trim().split("\n");
        assert.equal(header, heading);
        assert.equal(rows.length, 41);
        for (const row of rows) assert.deepEqual(row.split(",").slice(1).map(Number), [2, 3]);
        for (const scheme of ["default", "slate"]) {
            await setPalette(page, scheme);
            const point = await paintedExtent(orbit, scheme);
            assert.ok(point.count >= 4, `missing stationary trajectory in ${scheme}`);
            const box = await orbit.boundingBox();
            const dpr = await page.evaluate(() => devicePixelRatio);
            // The equal-scale axes center the constant coordinates inside their plot area.
            const cx = dpr * (47 + (box.width - 57) / 2);
            const cy = dpr * (10 + (box.height - 57) / 2);
            assert.ok(Math.abs((point.xmin + point.xmax) / 2 - cx) < 3 * dpr);
            assert.ok(Math.abs((point.ymin + point.ymax) / 2 - cy) < 3 * dpr);
        }
        assert.equal(await downloadText(page, exportCsv), csv);
    }

    await setPalette(page, "default");
    for (const [model, verify] of [
        ["x'=1e-18\ny'=0\ninit x=0,y=0\ndone", xs => {
            assert.ok(xs.at(-1) > 0 && xs.at(-1) < 1e-17);
        }],
        ["x'=if(x<1)then(1)else(0)\ny'=0\ninit x=0,y=0\ndone", xs => {
            assert.ok(xs[0] === 0 && xs.at(-1) >= 1);
            assert.ok(xs.slice(-10).every(x => x === xs.at(-1)));
        }],
    ]) {
        await source.fill(model);
        await run.click();
        await status.waitFor();
        const csv = await downloadText(page, exportCsv);
        verify(csv.trim().split("\n").slice(1).map(row => Number(row.split(",")[1])));
        const curve = await paintedExtent(orbit, "default");
        assert.ok(curve.xmax - curve.xmin > 12, "a moving trajectory was drawn as one point");
    }
    await setPalette(page, originalPalette);
}
