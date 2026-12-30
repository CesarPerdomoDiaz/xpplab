# Contributing to XPP Lab

Thank you for helping! Bug reports, models that do not work, ideas and code
are all welcome. For reports, please use the
[issue templates](https://github.com/CesarPerdomoDiaz/xpplab/issues/new/choose).

## Build and test

See "Building from source" in the README. Then:

```bash
ctest --test-dir build                        # engine, API and AUTO tests
PYTHONPATH=python/src python -m pytest python/tests
```

## The one rule: XPPAUT's numbers do not change

`engine/xppaut/` is XPPAUT 8.0's source, imported unmodified in the first
commit. `tests/golden.py` checks every example model bit for bit against it.

- New features go in `engine/api/`, `engine/platform/`, `app/` and
  `python/`, never in a rewrite of XPPAUT's numerics.
- If XPPAUT's code must change (a genuine bug, or a guard for embedding),
  keep the change minimal and mark it with an `XPP Lab` comment. Bug fixes
  also get an entry in `docs/upstream-issues.md`.
- If a change alters the golden output on purpose, explain why in the
  commit, and re-record with `python tests/golden.py record`.

## Code style

C99, two-space indentation, and comments that explain why. Follow the code
around you. The app is C on top of cimgui, so keep C++ out of it, apart
from `app/src/gui_backend.cpp`.

## The maintainer agent

Some issues are worked on by the project's maintainer agent, The Limit
Cyclist (the GitHub account `limit-cyclist`). It posts a plan on the issue,
makes and tests the change, and opens a pull request. The maintainer reviews
it, asks for changes in comments, which the agent answers point by point, and
merges it. The agent works only on issues the maintainer gives it, and takes
instructions only from the maintainer. How to call it and talk to it:
[Working with the maintainer agent](docs/development/maintainer-agent.md).

Your issues and pull requests are read and answered by the maintainer, as
in any project.

## Documentation

The manual lives in `docs/manual/*.md`. It is embedded in the app and
published on the website. Links of the form `[text](example:model.ode)` and
`[text](cmd:run)` open a model or run a command inside the app.

### Translating the manual

Keep the English page in the regular navigation in `mkdocs.yml`. Put the
Spanish Markdown in `docs/learn/es/` and add its path and link title under
`extra.spanish.pages`, keyed by the English source path. Add a section name
to `extra.spanish.sections` when translating the first page in a section.
Use local links to Spanish counterparts when available. Keep examples in
sync with the executable lesson tests.

Run `mkdocs build --strict` after generating the gallery. The browser
acceptance job checks the two indexes against the sitemap and follows
the selector in both directions. Archived manuals keep their own sources.
Material sends a copy of the search index to a worker. The site build
adds a small language filter before the worker indexes that copy.
When updating the theme, check the worker URL in `__config` and the
setup message in `tools/search-scope.js`. The browser tests search for
Lorenz in both languages and check every result.

### Adding a video and a reproducible experiment

Edit [the catalogue](tools/video_catalogue.json). There is no feed fetch,
API key or thumbnail service. One record feeds the selected-language
library and each linked guide. Check the public watch page, channel ID,
spoken language, captions and figure credits before adding a recording.
Link to the original. Do not copy the media or load a player on page entry.

1. Choose a topic key from `topics`. Its labels are ordered English, Español.
2. Reuse an existing study key such as `lorenz` or add a study with two
   `titles`, `category`, the English `tutorial` page, `model`, `notebook`
   and `lab`. Paths start at `docs/` and omit that prefix. Translate the
   tutorial through `extra.spanish.pages` in `mkdocs.yml`. Both languages
   share the same model and notebook. The lab may include `?lesson=...`.
3. Add a record to `videos`. Use the eleven-character YouTube `id`, not the
   full URL. Set `language` to `en` or `es` for the audio, `title` and
   `description` in that language, `category` to a topic key, and `studies`
   to a list of study keys. Use an empty list for a standalone talk.
   Add a separate record for a separately published translation. Never
   populate the catalogue with sample identifiers.

   For the Strange Lab course, add a unique positive `part`, `duration`
   in minutes and seconds, `captions` (`en` or `auto-en`) and an `es`
   object with a Spanish `title` and `description`. Keep `language` set
   to `en` for English audio. Supply a matching `#part-N` experiment in
   [English](docs/learn/video-course.md) and
   [Spanish](docs/learn/es/curso-en-video.md). Include an independent
   numerical check in `python/tests/test_video_course.py`.
4. Related cards appear at the end of each guide automatically. For a
   precise position put `<!-- xpplab-study -->` on a line by itself in both
   guides. The library and home pages use `<!-- xpplab-videos -->`.
   Use [the Lorenz lesson](docs/learn/lorenz.md) as a worked example.
   Study keys start with a lowercase ASCII letter and use lowercase letters,
   digits or hyphens. Keep them stable. The gallery matches the model file
   automatically and links to the guide and `#study-<key>` in the library.
   The same anchor works in both languages. A specific recording has its
   own `#video-<id>` anchor. Course recordings share this anchor across
   both languages. A translated explanation leaves the audio unchanged.
   Document equations, units, initial conditions, solver, step, expected
   results and the route to rerun them.
5. Run `python -m pytest -q python/tests/test_video_library.py python/tests/test_video_course.py`. With the
   docs dependencies and engine available, run `python tools/make_gallery.py`
   followed by `mkdocs build --strict`. Check the two translated routes,
   downloads and browser exercise. The hosted browser suite also verifies
   the phone layout, channel links and absence of unsolicited media traffic.

The plain watch link works without scripts. The optional player loads only
after a button press, uses the privacy-enhanced domain and never requests
autoplay. Keep all metadata plain text. The strict build rejects duplicate
IDs, missing studies, unpaired guides and missing files.
