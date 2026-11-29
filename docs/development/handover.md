# Development handover

## 29 November 2026

The first Codex cycle covered the inherited checkout, package distribution
and manual updates. The Windows workspace root is `AUTO/xppstudio`.
Its local `main` was at `1ba9828`, 27 commits behind the live
`origin/main` at `c59a648`. The tracked working tree was clean.
The separate Claude worktrees and their branches remain in place,
including the nested documentation worktree at `8ae080c`. Several
local branch tips predate squash merges on GitHub. Compare patches and
their tests before deciding whether they need further integration.

`codex/distribution-release` starts from the current GitHub main through
the installer proposal. It incorporates the AppImage proposal with its
original authorship. The Limit Cyclist's branches remain available for
normal maintainer review. [Distribution integration draft](https://github.com/CesarPerdomoDiaz/xpplab/pull/173)

## Changes and validation

- **Windows.** CPack stages the same desktop component for the ZIP and
  per-user NSIS installer. The installer reuses the installed path,
  rejects downgrades, offers Open with registration and a desktop
  shortcut, and removes its packaged files on uninstall. The strict
  release smoke test installs, upgrades and uninstalls, launches AUTO
  from an external path with spaces and accented characters under a
  Windows-only PATH, and checks for preserved user data. The test
  passed locally and on the hosted Windows runner. A local installer
  fixture labelled 0.1.2 also upgraded to 0.1.3 in the same folder and
  was rejected when run again. A clean Windows VM and Explorer's
  Open with UI still need manual acceptance testing.
  [Windows integration commit](https://github.com/CesarPerdomoDiaz/xpplab/commit/6e90ac3)
- **Linux.** The release workflow builds the AppImage beside the
  tarball and tests the extracted payload across distributions. Tool
  and runtime downloads are versioned and verified by SHA-256. The
  first dry run exposed a missing desktop-file validator. With it
  installed, the release job built and ran the AppImage, and the
  downloaded artifact passed its launch smoke test on Ubuntu 24.04,
  Debian 12, Fedora 41 and Arch Linux. The runner used extraction mode.
  [AppImage integration commit](https://github.com/CesarPerdomoDiaz/xpplab/commit/929415c) ·
  [Validator fix](https://github.com/CesarPerdomoDiaz/xpplab/commit/c27424a) ·
  [Linux package and distribution tests](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257097785)
- **Release preparation.** A dry run stages packages, notes and checksums
  without publishing. Stable tags must match CMake and Python versions
  and the release's section in `docs/whats-new.md`. The publish job runs
  for a tag push. Start a dry run with `gh workflow run release.yml --ref BRANCH`.
  Check the resulting `release-assets` artifact and all platform jobs.
  The wheel job uncovered README example tests that imported from the
  checkout even when run against a wheel. Both examples now pass with
  the locally built Windows wheel and its packaged engine.
  [Wheel test fix](https://github.com/CesarPerdomoDiaz/xpplab/commit/34e9227) ·
  [Combined dry run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257600604)

  The combined dry run passed for all three desktop platforms and
  all three wheels, and skipped publication. Its release sheet and
  eight package hashes were verified after downloading the bundle.
  The universal DMG launched on Apple silicon and under Rosetta.
  [Release assets](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257600604/artifacts/15308708772)
- **Manual updates.** Help > Check for updates shows the installed
  version and the same release history as the website. The stable link
  opens in the browser when selected. The GUI page was inspected on
  Windows in light and dark mode at 1000×700 and 1600×1000 pixels. The
  Help search field now fits the narrow panel. The Help, palette and
  documentation tests passed.
  [Manual updates commit](https://github.com/CesarPerdomoDiaz/xpplab/commit/3dadef2) ·
  [Desktop update design](../design/updates.md)

The inherited Windows checkout passed 18 CTest cases and 441 Python
cases, with 10 skips. The distribution baseline passed 20 CTest cases
including the installer, and all 770 Python tests with the desktop app
and optional dependencies. Both baselines returned
`{"nooutput": 10, "ok": 187}` and reproduced the session replay exports
exactly. The site passed strict MkDocs after regenerating its 21 classic
and 141 XPPAUT gallery entries. The published v0.1.3 ZIP was also tested
against its published checksum and ran the Morris–Lecar AUTO example
from an external Unicode path. The Windows runs use MSYS2 UCRT64 and a
CPython 3.12 test environment.

At this checkpoint the source CI checks for Windows, Linux, macOS,
the Linux desktop app and AddressSanitizer had passed on the
distribution code. The longer Valgrind jobs were still running.

## Maintainer pull requests

The live PRs were compared with `c59a648`. The packaging PRs' source CI
was green. The Windows job skipped its installer test without NSIS, and
the AppImage job had no packaged artifact test. The table records review
of the original PRs before the integration changes above.

| PR | Review outcome |
| --- | --- |
| [#166 Windows installer](https://github.com/CesarPerdomoDiaz/xpplab/pull/166) | Its core NSIS implementation was reused. On upgrades the proposal could leave the old custom installation stranded, and uninstall could delete a user's files under `python`. The integration branch fixes those cases and adds release CI coverage. |
| [#170 AppImage](https://github.com/CesarPerdomoDiaz/xpplab/pull/170) | Its AppDir layout and desktop files were reused. The integration pins the separate AppImage runtime and adds actual build and launch tests. |
| [#172 Model builder](https://github.com/CesarPerdomoDiaz/xpplab/pull/172) | Revise before implementation. The parser truncates symbols at ten characters, versus the proposed 32. Define what happens to references in opaque source and how algebraic declarations and reversible edits work. |
| [#152 Compiled engine](https://github.com/CesarPerdomoDiaz/xpplab/pull/152) | Reproduce measurements with committed fixtures. `BANDUP` and `BANDLO` already select CVODE's banded solver. Compare raw stored states as well as formatted golden output for a future compiler. |
| [#151 SBML and NeuroML](https://github.com/CesarPerdomoDiaz/xpplab/pull/151) | Revise the SBML scope to specify conversion factors and concentration assignments in changing compartments, or explicitly refuse them. Base the conformance target on supported cases. |
| [#160 Gallery cards](https://github.com/CesarPerdomoDiaz/xpplab/pull/160) | Preserve existing anchors before merging. Rendering the PR's card headings changes all 21 classic anchors and duplicates IDs for several upstream conflicted copies. |
| [#161 Documentation feedback](https://github.com/CesarPerdomoDiaz/xpplab/pull/161) | Ready for maintainer review. Independently rendered and decoded the links for home and reference pages, including Unicode and URL punctuation. |
| [#147 Figure commands](https://github.com/CesarPerdomoDiaz/xpplab/pull/147) | Superseded. The current figure reference covers all six commands and the PR diff against main is empty. |

The design proposals share one MkDocs navigation location and may need
conflict resolution when integrated. The Limit Cyclist works on
maintainer-approved issues and leaves merges to the maintainer. Check
the [maintainer agent log](https://github.com/CesarPerdomoDiaz/xpplab/issues/2)
for ownership before taking another task.

## Next work

1. Verify a normal FUSE launch on a Linux desktop and the installer in
   a clean Windows account, including choosing XPP Lab in Open with.
2. Establish private update key custody, a Windows signing identity and
   an Apple Developer ID before enabling unattended updates. Plan
   installer recovery, version channels and controlled update fixtures.
3. At smaller window sizes, the toolbar clips controls and the
   Workspace tabs abbreviate their labels. Check those controls and
   phase-plane color distinguishability in a desktop usability pass.
4. For M7, the design and roadmap correction is ready for review.
   All 93 analytical and numerical tests for asymptotic phase,
   planar isochrons and phase reduction passed on Windows. Next are
   the public Python methods in [#163](https://github.com/CesarPerdomoDiaz/xpplab/issues/163).
   [M7 documentation PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/174)
