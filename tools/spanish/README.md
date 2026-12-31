# Maintaining the Spanish manual

The public site builds both languages from the same checkout. No network
translation service, API key or machine translation package is needed.

## Where to edit

- For the homepage, course, tutorials, app manual and Python guides, edit the
  paired Markdown files listed under `extra.spanish.pages` in `mkdocs.yml`.
  Add new pages to that mapping with their Spanish title. Only the English
  file belongs in the main navigation. Keep an existing bookmark working
  by preserving the heading ID in both languages when possible.
- For a source listed in `sources.json`, edit the Spanish values in the
  `*.es.json` catalogues here. These pages are built from the rendered
  English article, including tabs and dynamically generated examples.
  To switch to a hand-written Spanish page, remove its English path from
  `sources.json` and add the corresponding Spanish Markdown file.
- The Python reference uses a Spanish introduction and the same API object
  directives. The hook fills in the translated docstrings from the catalogue.
- Companion notebooks for the video lessons have their own translations in
  `tools/learner_notebooks_es.json`. Other notebook explanations come
  from this catalogue. Change executable cells in their original generator.
- For a video, use `tools/video_catalogue.json` and include the English and
  Spanish descriptions. A translated description does not imply Spanish audio.

## Updating a catalogue

Run the normal documentation build from the repository root with the Python
package, engine and documentation dependencies installed. See
[`browser-acceptance`](../../.github/actions/browser-acceptance/action.yml)
for the current environment.

```sh
python tools/make_gallery.py
python -m mkdocs build --strict
python tools/check_spanish_site.py build/site
```

If the build reports missing translations, open
`build/translate/missing.json`. Each English template maps to the first
source that uses it. Copy the template exactly into one catalogue and supply
the Spanish text as its value. Do not copy the path as the translation.
Check the source to see which words stand behind the placeholders.

```json
{
  "Download [0]": "Descargar [0]"
}
```

Keep all numbered placeholders in the same order. They can represent
inline links, code, mathematical notation, numbers or scientific names.
Use the original spelling for literal commands, menu items, filenames,
identifiers and bibliographic titles. A key shared by several pages needs
only one entry. Use `common.es.json` for shared terms. Keep JSON as UTF-8.
Rebuild and run the audit again. A missing entry, a duplicate across
catalogues or a change to the order of the placeholders stops the build.

## Checking the result

Check the English and Spanish articles at the same section and test the
language switch in both directions. If a link points into a translated
heading with a different ID, use a stable explicit ID or add the pair to
`FRAGMENTS` in `tools/spanish_site.py`. Test links from downloaded notebooks
as well. The site audit checks article links, assets, heading targets,
code and math on generated pages, and notebook contents outside Markdown.
Run it on the current MkDocs build before adding the separate historical
manuals. Release snapshots are built from their pinned revisions.

## Editorial review

Review complete sentences in the built pages. One template may surround
an abbreviation, a mathematical expression or the name of a button. Check
agreement after those elements appear. Preserve the desktop labels a
student needs to find on screen and use the actual Spanish labels for
browser controls. For ambiguous terms such as a biological cell and a grid
cell, distinguish the source phrases before translating them.

For changes to the teaching material, follow the English and Spanish
links on the homepages. In the spring and pitchfork lessons, select a
case, switch languages, download the model, run it and export its data.
`tools/wasm_probe/check_classroom.mjs` exercises both routes as part of
the browser acceptance suite. The site audit also checks the actual
rendered multiplication signs in the model gallery and the examples
for the phase API. A match between two translations alone cannot
detect a Markdown error shared by both.
