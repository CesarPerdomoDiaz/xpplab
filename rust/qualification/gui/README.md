# Desktop renderer comparison

Two native Windows programs displayed the same 65-row Rust oscillator trajectory. The integrated SDL3/Dear ImGui/ImPlot workflow opened and ran the model, allowed changes to parameters and initial conditions, showed time-series and phase-plane plots, exported the CSV and replayed the full run through Python. The isolated eframe/egui_plot program read that exact CSV and drew both plots. Its frame check injected a Space key event, verified that the time-series selection switched from X to V, then read pixels back from the graphics driver. Both plotted the phase plane as V against X.

The comparison supports continuing the existing renderer for the integrated workflow. Its model controls, docking, numerical diagnostics, cancellation, export and session recording were exercised in the same process the user already opens. The egui prototype rendered the qualified data and implemented keyboard selection in Rust. Migrating more desktop functionality to egui still requires implementing and validating those workflows. Larger studies should compare zoom/pan, keyboard navigation, plot density, accessibility and cross-platform rendering before choosing a long-term GUI migration.

## Measured on Windows 11 x86-64

The three alternating trials used the same Windows account, display and release executables, with a 680 × 620 requested window. The measurements below are medians, with observed ranges in parentheses. The collector sampled every 10 ms. The raw sample values, platform string, source and CSV hashes are in [windows.json](windows.json).

| Measurement | Existing SDL3 application | Isolated egui viewer |
|---|---:|---:|
| Launch to first visible OS window | 69.9 ms (58.4–71.8) | 28.2 ms (27.6–38.9) |
| Sampled parent working set, peak | 69.9 MiB (61.2–70.2) | 92.9 MiB (92.8–93.9) |
| Executable size | 13,156,461 bytes | 13,700,156 bytes |
| Launch through capture and exit | 5.753 s (5.665–5.878) | 0.854 s (0.828–0.895) |

The separate Rust numerical worker occupied 1,715,546 bytes. The parent working-set measure excludes subprocesses and GPU allocations. SDL also loads its C engine, auto-integrates the ordinary desktop model, starts a Rust calculation, serializes the run and saves a PNG. The egui viewer loads the precomputed CSV and writes a PPM screenshot. The end-to-end times include different work and image encoders. First-visible-window time measures the OS window, which precedes scientific plot readiness. The viewer itself first entered its update method after a median of 207.9 ms. These trials do not measure solver speed or isolate drawing throughput.

The existing renderer reuses the app's SDL3, Dear ImGui, ImPlot, embedded fonts and desktop packaging. It adds no graphics packages to the Rust workspace. The viewer pins eframe 0.32.3 and egui_plot 0.33.0 and uses the glow backend. Its separate lockfile resolved 300 packages including the prototype. Cargo reported 112 distinct packages including the prototype in the Windows normal/build dependency tree. An optional or target-specific lock entry need not be linked on Windows. The viewer is a standalone qualification project. Its dependencies stay outside the production engine, browser and wheel builds. [eframe crate](https://docs.rs/crate/eframe/0.32.3) · [egui_plot crate](https://docs.rs/crate/egui_plot/0.33.0)

## Dependency advisory review

Cargo-audit 0.23.0 checked all 300 entries in this lockfile against the RustSec snapshot dated 2026-12-07 22:07 UTC, across all targets with no ignored advisories. It reported zero known vulnerabilities and one maintenance advisory. The Windows viewer uses the unmaintained font parser `ttf-parser` 0.25.1 through `owned_ttf_parser`, `ab_glyph` and `epaint`. RustSec lists no patched version. Before adopting this renderer, qualify an updated font stack with a maintained parser and repeat text rendering, accessibility and platform checks. Repeat the advisory scan on that lockfile. [RustSec database revision](https://github.com/RustSec/advisory-db/commit/b5747e8b3a855e37e7667a550df07110e553de13) · [RUSTSEC-2026-0192](https://rustsec.org/advisories/RUSTSEC-2026-0192.html)

## Reproduce the comparison

Run the [installed-wheel and desktop acceptance](../../python/README.md) to create the qualified directory containing `desktop.csv` and `oscillator.ode`. The prototype uses an independent Cargo workspace. Build and launch it from the repository root.

```sh
cargo build --locked --release --manifest-path rust/qualification/gui/Cargo.toml
rust/qualification/gui/target/release/xpplab-plot-prototype validation/rust-desktop-XXXX/desktop.csv
```

In the interactive window, click X or V or press Space to change the time-series column. The second plot stays on the X–V phase plane. For automation, append `--check capture.ppm`. The viewer accepts finite numeric CSVs with columns `T,X,V`, up to 100,001 rows and an 8 MiB input limit.

On Windows, install `psutil` in the qualification environment and run the collector. Set the four input paths to the actual desktop executable, prototype, Rust numerical worker and qualified desktop run directory.

```powershell
python rust/qualification/gui/measure.py --app C:/build/app/xpplab.exe --prototype C:/build/plot/xpplab-plot-prototype.exe --cli C:/build/rust/xpplab-rs.exe --qualification C:/validation/rust-desktop-XXXX --out C:/validation/gui
```

Each pair reruns the real desktop actions and checks the exported bytes against the original. It then opens those same bytes in the egui viewer and verifies the keyboard and rendered-frame report. The output directory contains three screenshots and trajectories from the desktop, three egui render captures and the measurements.
