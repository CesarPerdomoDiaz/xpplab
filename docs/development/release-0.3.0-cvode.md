# Corrected C-based XPP Lab 0.3.0 candidate

The candidate for maintainer review is `a6d8d544a734de9e45db1ce2ddcbf632c6d38a12`, tree `0a7a9c19d39beedc38d5efc09a0c01e7232a2b38`. It backports the CVODE tolerance correction to the frozen API 26 Gillespie candidate `f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`. The branch also contains the compatibility selector, effective-tolerance inspection, user documentation and qualification controls. The early candidate and its eight package digests remain available in the original archive. [Frozen comparison](https://github.com/CesarPerdomoDiaz/xpplab/compare/f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95...a6d8d544a734de9e45db1ce2ddcbf632c6d38a12) · [Draft review](https://github.com/CesarPerdomoDiaz/xpplab/pull/343) · [Earlier archive and checksums](release-0.3.0-candidate.md)

## What scientists should select

CVODE now uses `TOL` as relative tolerance and `ATOL` as absolute tolerance, including after an event restart. The component error scale is `rtol * abs(y[i]) + atol`. For an earlier published simulation, retain its original settings and add `@ cvodeold=1` to reproduce stock XPPAUT 8.0, 8.4.2 and the previous candidate. Equal tolerance values give the same weighting in both modes. API 26 exposes the selected mode and effective values through `CVODE.MODE`, `CVODE.RTOL` and `CVODE.ATOL`. The installed desktop Numerics panel and browser report the selection. [Public change notes](https://github.com/CesarPerdomoDiaz/xpplab/blob/a6d8d544a734de9e45db1ce2ddcbf632c6d38a12/docs/whats-new.md) · [Underlying correction, weights and independent comparisons](cvode-tolerances.md)

With public `TOL=1e-4, ATOL=1e-9`, the historical Robertson calculation at time 100 produced minimum concentration −6.624 and maximum error 7.496 against independently written SciPy Radau equations. The corrected run stayed nonnegative and had maximum error 4.584e−5 over 129 observations. For the forced analytical equation, both Robertson grids and Hodgkin–Huxley, the new installed Windows wheel reproduced all 16 previously qualified binary32 trajectories (two modes, two tolerance pairs). The Robertson controls also ran on the two stock binaries and on both releases rebuilt with the published tolerance patch. The installed Windows wheel and packaged Windows batch program matched all 129 rows and four columns in each mode. SHA-256 of those row-major little-endian binary32 tables was `ac2445a552d418abe4ecf2ec39b5d105f9b84ed8e719c44c1e30d78ef3ccde9b` corrected and `3def766cdb5386fe1c99f488f249ed020d04e91484a28ac2bab5ead4c3807d5c` historical. [Reproduction and stock sources](https://github.com/CesarPerdomoDiaz/xpplab/blob/415926c6ec68436a40cfdd316ed201ece20193f6/tests/upstream/cvode/README.md)

## Qualification

The exact frozen source passed 942 Windows Python tests with 17 warnings, 24 CTests, and all 52 original exact desktop session replays. The Windows source tree skipped the installer CTest until a package was available. The golden corpus used its original archived expectations in historical mode (187 matching outputs and ten expected no-output cases). The standalone C test covered scalar and vector absolute tolerances. The API tests covered effective weights, event restarts, invalid inputs, numerical failure, retained history and subsequent recovery. Actual Chromium and Firefox browser checks and the WebAssembly engine probe passed. [Frozen source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057454882) · [Browser UI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057461915) · [WebAssembly](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057461916)

The corrected Windows portable desktop and the Python wheel from the hosted package job also reproduced all 52 frozen sessions exactly. The two programs loaded their separately packaged engine libraries. The installed Windows wheel passed the five CVODE controls again on the local machine. Installed Linux and Windows wheels each recorded 878 passed, 51 skipped, 16 warnings. The universal macOS wheel recorded 875 passed, 54 skipped, 16 warnings on each of arm64 and x86_64. The macOS test environment omits optional MCP-client dependencies for Rosetta. The source CI recorded 898 passed/31 skipped on Linux and macOS and 892 passed/37 skipped on Windows.

The 13-job package rehearsal exercised the Windows installer and a published 0.2.0 upgrade under a fresh non-administrator account. It checked the installed app, uninstallation and preservation of user files. Injected staging and replacement failures preserved or restored the preceding installation in the dedicated recovery job. The mounted universal macOS DMG ran on Apple Silicon and under Rosetta. The Linux tarball, AppImage and four distribution checks ran real desktop calculations. The staged AppImage was kernel-mounted with FUSE and computed 42 Morris–Lecar AUTO points. [Nonpublishing package rehearsal](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057481202) · [Fresh Windows account](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057481202/job/147462957900) · [Installer recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057493784/job/147446686401) · [Mounted AppImage](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057481202/job/147462957967)

The Linux AddressSanitizer run passed its ten CTests plus the corpus scan with address checking enabled and leak detection disabled. The full Valgrind Python run recorded 821 passed, 57 skipped, 15 warnings. The project stack-frame filter reported zero distinct memory errors involving XPP Lab code. Its separate command-line and AUTO probes also ran. [AddressSanitizer](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057454882/job/147446615327) · [Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057454882/job/147446615150)

## Staged package integrity

The downloaded ZIP contained 50,312,264 bytes and matched GitHub's SHA-256 `a5769b43340706659003036818902027d32eba1d4e0391a9fc999706ab7b26c8`. Its `SOURCE_COMMIT` identifies the candidate above and its embedded release notes describe the correction. The `SHA256SUMS` digest was `d671c6065ef509f7c6b6beac55f255f915b5468be6085e7eb4bcf7bcf9d717fc`. Each package was rehashed after extraction. The three Windows files also matched their individually tested build artifacts. [Exact staged ZIP](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/48057481202/artifacts/16167303185)

| Candidate package | Bytes | SHA-256 |
|---|---:|---|
| `XPPLab-Linux-x86_64.AppImage` | 7,907,832 | `668c7fe8471fcf3f1fc9be158940f55ea6461783bfcc93a5e119cfb994775dc5` |
| `XPPLab-Linux-x86_64.tar.gz` | 7,560,161 | `d532585c5ed85b704e7468122826ea40a45ef010e10f76164a31b72819730b7c` |
| `XPPLab-Windows-x64.exe` | 6,820,532 | `13d536c3a98622a4e3560e6ba4a44f1354a87ceb695467acbc2b8fa8792c4d2e` |
| `XPPLab-Windows-x64.zip` | 8,897,402 | `acee3eb441ec5d86ca7dbeb8c80667690174fd6263ac231553e292b5f55b3b6d` |
| `XPPLab-macOS.dmg` | 16,191,450 | `bbb95b0f90d240cd7972d2884e2a521b5b93df89c687dd39e281f365cadd450c` |
| `xpplab-0.3.0-py3-none-macosx_10_13_universal2.whl` | 1,867,945 | `1a9fa504a560d9b19420961640fa0b61bae647013cdf4e38c1ff96fc91966c50` |
| `xpplab-0.3.0-py3-none-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl` | 1,046,683 | `d4899d68db37b4e509af2ab482258601458515d587a0f423d0919acdcb224c23` |
| `xpplab-0.3.0-py3-none-win_amd64.whl` | 1,025,803 | `33befaeb22f6c652b3ab3e6dc8570dc7500b125d8227fffc7e9d662f5b0aa4df` |

The preceding ZIP was independently downloaded and matched its original 50,286,667 bytes and SHA-256 `80c62254221dd90a875c08fc31f7fba206247d3a0163940f1b96e1412b328b01`. Its eight previously archived packages still match manifest SHA-256 `def7ea2fef05cbedf7f90ae3e108494a646c312f32aa78774e789b84fd99b0c7`. [Preserved previous candidate](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47821532461/artifacts/16060947580)

```sh
gh run download 48057481202 --repo CesarPerdomoDiaz/xpplab --name release-assets --dir candidate-a6d8d54
cd candidate-a6d8d54
test "$(cat SOURCE_COMMIT)" = "a6d8d544a734de9e45db1ce2ddcbf632c6d38a12" &&
echo "d671c6065ef509f7c6b6beac55f255f915b5468be6085e7eb4bcf7bcf9d717fc  SHA256SUMS" | sha256sum --strict -c - &&
sha256sum --strict -c SHA256SUMS
```

## Maintainer decision

Hold publication pending explicit authorization. Production signing, keys and automatic-update approval remain maintainer decisions. The optional fixture-key updater rehearsal was last exercised on the earlier frozen candidate. The separate installer upgrade and recovery gates above ran against the corrected candidate. The existing stable release is 0.2.0 (release ID 462418428, 13 assets). [Earlier fixture-key rehearsal](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47826144716) · [Public stable archive](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0)
