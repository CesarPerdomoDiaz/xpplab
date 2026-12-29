// Compare downloads, including output metadata and every executable source byte.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

const lessons = JSON.parse(await fs.readFile(new URL("../learner_notebooks_es.json", import.meta.url), "utf8"));

export function checkNotebookTranslation(english, spanish, filename) {
    const matches = Object.entries(lessons.notebooks).filter(([uri]) => path.basename(uri) === filename);
    assert.equal(matches.length, 1, filename);
    const [[uri, { markdown }]] = matches;
    const original = JSON.parse(english);
    const localized = JSON.parse(spanish);
    assert.equal(original.nbformat, 4);
    let translated = 0, executable = 0;
    for (const [i, cell] of original.cells.entries()) {
        const other = localized.cells[i];
        const label = filename + " cell " + (i + 1);
        assert.equal(other.cell_type, cell.cell_type, label);
        if (cell.cell_type === "code") {
            assert.deepEqual(Buffer.from(other.source.join("")), Buffer.from(cell.source.join("")), label);
            executable++;
        } else if (cell.cell_type === "markdown") {
            const paragraphs = [...markdown[translated]];
            if (!translated && uri.startsWith("learn/worked/")) paragraphs.push(lessons.worked_setup);
            assert.equal(other.source.join(""), paragraphs.join("\n\n"), label);
            assert.notEqual(other.source.join(""), cell.source.join(""), label);
            // Only the reviewed Markdown source may differ in the entire file.
            cell.source = other.source;
            translated++;
        }
    }
    assert.ok(executable && translated, filename);
    assert.equal(translated, markdown.length, filename);
    assert.deepEqual(localized, original, filename);
}
