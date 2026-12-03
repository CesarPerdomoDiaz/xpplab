# XPP Lab 0.3.0 candidate qualification

The unpublished candidate is commit `48ac4a0d908f27327d9ae20e6369e2bb4f51d74a`,
tree `a0fac5a7aa5f1b9e360390e05073f35e1dda8d0b`. The rehearsal built five desktop
packages and three wheels from this checkout. The baseline includes the
four-state periodic-orbit controls and restricts the planar stability correction
to eligible smooth autonomous models. Later development on main needs its own
qualification. A production release requires explicit maintainer approval.
[Candidate source](https://github.com/CesarPerdomoDiaz/xpplab/tree/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a) ·
[Frozen change list](https://github.com/CesarPerdomoDiaz/xpplab/blob/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a/docs/whats-new.md#030)

## Package acceptance

All thirteen jobs in the corrected rehearsal passed. The Windows job
installed NSIS, built the installer and ran the required install, upgrade
and uninstall checks. A second job ran the final downloaded installer in
a fresh, non-administrator account. It exercised locked files, the
preservation of user models, the custom install directory and shortcuts,
the Morris–Lecar AUTO workflow and complete package-file removal.
[Packaging run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322) ·
[Windows package](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681327) ·
[Standard-user installation](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144432535125)

The earlier run on the identical source supplied the prior **0.3.0**
rehearsal as the previous installer. Its version-transition assertion
failed and the final asset jobs were skipped. The corrected Windows
build used the archived **0.2.0** installer from
`a5385f726a943696996078d694c0a968f787289f`. Its 6,730,732 bytes hash to
`6e34a5368f964cbd0907cf1885759210e194e3da5a898eddfc0089445dee7b8a`,
matching both the archived manifest and the unchanged published installer
used by the standard-user job. [First run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150302349) ·
[Prior 0.3.0 staging bundle](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965236238) ·
[Genuine 0.2.0 fixture](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46268602742)

The Linux package ran on Debian 12, Ubuntu 24.04, Fedora 41 and Arch.
A separate Ubuntu runner verified the final manifest and mounted the
AppImage with kernel FUSE. The mounted application loaded a model from a
Unicode directory, rendered a figure and computed 42 Morris–Lecar
equilibria along the branch. The macOS DMG supplied both arm64 and
x86_64 slices. The app launched natively and under Rosetta, and both
architectures exercised the packaged Python fetch.
[Linux FUSE acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144432535296) ·
[macOS app acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681744)

| Installed Python 3.12 wheel | Passed | Skipped |
| --- | ---: | ---: |
| [Linux x86-64](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681177) | 850 | 51 |
| [Windows x86-64](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681549) | 850 | 51 |
| [macOS universal2, native arm64](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681329) | 847 | 54 |
| [Same macOS wheel, x86-64 under Rosetta](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681329) | 847 | 54 |

The wheel jobs install the repaired wheel into a separate environment.
The macOS job omits the optional MCP client dependency. A further isolated
Windows installation of the downloaded candidate wheel matched the 25
packaged Python and DLL files byte for byte and reproduced the analytic
logistic solution at 401 sample times with maximum absolute error
2.66 × 10⁻⁸ (`x′ = x(1 − x)`, `x(0) = 0.1`, RK4, step 0.005, final time 2).

## Source and scientific acceptance

- Native CI built on Windows, Linux and macOS. A local Windows run recorded
  914 Python passes, 21 CTests, 52 exact desktop-to-Python replays and 187
  matching XPPAUT reference outputs plus ten expected no-output examples.
  The signed Windows periodic diagram is an intentional exception with
  preserved historical and corrected references.
  [Native CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150039741) ·
  [Periodic stability report and reference data](https://github.com/CesarPerdomoDiaz/xpplab/blob/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a/docs/development/planar-floquet.md)
- The browser laboratory passed Chromium and Firefox acceptance. The
  scientific probe located the four-state period doubling at 0.16 and
  torus threshold at 0.20 across native, Node, Chromium and Firefox.
  The full WebAssembly corpus still has 17 numerical differences.
  [Browser acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150265190) ·
  [Scientific qualification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150328665)
- The SBML Level 3 Version 2 reference corpus recorded 246 matches,
  1,446 explicit refusals and 131 cases with no corresponding variant.
  The documentation workflow built the versioned manuals.
  [SBML reference suite](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150343504) ·
  [Documentation build](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150336555)
- The separate Windows recovery workflow exercised interruption and retry
  with fault-injected installers. Authenticated discovery and a packaged
  upgrade built from the same source passed with fixture keys. Production
  automatic updating is disabled pending production trust and key custody approval.
  [Installer recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150311680) ·
  [Authenticated updater](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150320585)
- Both AddressSanitizer jobs passed with address checking enabled and leak
  detection disabled. Push CI checked out the exact candidate commit. The
  PR check used GitHub merge commit `a5681cb304becd4ee9fbf845a7546a54af3f12b5`,
  which has the identical candidate tree. Each Valgrind job recorded 794
  Python passes, 57 skips and zero distinct memory errors involving XPP Lab
  code under the project's stack-frame filter.
  [Exact candidate Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150039741/job/144408651066) ·
  [Identical-tree Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150264340/job/144409458033)

## Exact rehearsal payload

The extracted `SOURCE_COMMIT` equals the candidate SHA above. All eight
downloaded files matched a fresh SHA-256 calculation, and the wheel archive
CRCs and distribution names and versions passed inspection.
`release-assets` is Actions artifact **15752145671**. GitHub reports the
compressed artifact digest as
`673e3ae121986550d51bf6cc1606adbda14b13c1a714f2f8b28271bccc7517ef`.
[Retained candidate bundle](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/artifacts/15752145671)

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `XPPLab-Linux-x86_64.AppImage` | 7,899,640 | `7737d161536c501e31f0bfebccd4cc74324131edb035a433d2b53974909d1123` |
| `XPPLab-Linux-x86_64.tar.gz` | 7,557,225 | `bb5a6468ffbb14bcce3c3e65881a1022b4f52e40b99a018a0d545b5dda1458c0` |
| `XPPLab-Windows-x64.exe` | 6,816,532 | `6648a0e58bb3f062b3325ca03e42638add42f031e649ac3d9200579ea5dda405` |
| `XPPLab-Windows-x64.zip` | 8,892,511 | `b476a89c3001b5d6470254c40d5163b7837151e570fae24f67b40385eaec6168` |
| `XPPLab-macOS.dmg` | 16,172,837 | `49962087fe620820b57393278cb112a11dcb563ed0b4129ebd74baae60085634` |
| `xpplab-0.3.0-py3-none-macosx_10_13_universal2.whl` | 1,859,262 | `758c03ff1f1256ba5748c51e0d868cd36f8539d2be6e39377d0a3a531ec66b0b` |
| `xpplab-0.3.0-py3-none-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl` | 1,044,107 | `bc135ba53c9301af80899460c63dd693c94ed4fca133f4bd6dc938afc0f6ca69` |
| `xpplab-0.3.0-py3-none-win_amd64.whl` | 1,021,881 | `f166fffabb1b61466970de5907058a8f3eaed8fa519b8cdda09b23aa931261de` |

To verify an extracted copy on GNU/Linux, run the following in its directory.

```sh
test "$(cat SOURCE_COMMIT)" = "48ac4a0d908f27327d9ae20e6369e2bb4f51d74a" &&
sha256sum --strict -c SHA256SUMS
```

All eight public 0.2.0 binary assets also matched the separately downloaded
archive by size and checksum. The public stable release remains 0.2.0.
[Published 0.2.0 assets](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0)

Publishing these candidate bytes,
creating its version tag and promoting the versioned manual are separate
maintainer actions. [Release procedure](releases.md)
