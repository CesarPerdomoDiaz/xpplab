# Native periodic workflows

The [driver](periodic.py) measures fixed-step integrations through the C
and experimental Rust APIs. It separately compares two Rust builds on a
full [turn localization](../qualification/mesh-restart.md). The C engine
remains the default.

## Reproduce

Build the release profiles of the C engine and the Rust native library.
For the before/after comparison, build a separate copy of the Rust
library at revision `3a19916e` with the same compiler and flags. Run
from the repository root with XPP Lab and NumPy installed for Python.

```sh
python rust/bench/periodic.py --engine build/engine/libxppe.so \
  --library rust/target/release/libxpplab_native.so \
  --previous ../baseline/rust/target/release/libxpplab_native.so \
  --repeats 11 --out periodic.json
```

Omit `--previous` for one Rust build. The driver requires matching
numerical results and report schemas when comparing two builds. It
measures wall time from the Python call through conversion of the result.
Model loading, configuring the experiment and checking results take
place outside the timer. Each case warms up once, then rotates the order
of implementations. The [raw Windows observations](periodic-windows.json)
include the order, every sample, model and binary hashes, numerical
digests and work counts.

The following run used Windows 11 build 26300, the C API 32 development
build, rustc 1.90.0 x86_64-pc-windows-msvc release builds, Python 3.12.10
and NumPy 2.5.5. Values are median milliseconds over 11 observations,
with median absolute deviations in parentheses. Other jobs shared this
machine. The differences include API, compiler, conversion and storage
costs, and small differences can fall within the observed noise.

## Same RK4 steps and output grid

Each backend integrated 8,192 fixed steps at 1/256 and returned all
8,193 rows. The square prism started at `q=11`, `wind=45`. Van der Pol
used `mu=5`. Goodwin used its supplied parameters. On every run the
timestamps matched the requested grid. The binary32 digest of every
timestamp and state matched the C table, and both Rust evaluators gave
identical binary64 digests.

| Model | C | Rust stack | Rust register |
| --- | ---: | ---: | ---: |
| Square prism | 17.394 (2.185) | 22.389 (4.948) | 7.645 (1.219) |
| Goodwin | 11.425 (2.668) | 7.245 (0.856) | 4.599 (0.441) |
| Van der Pol | 10.909 (2.719) | 6.707 (1.305) | 4.848 (1.191) |

The register evaluator had the lowest median on these three examples.
The stack evaluator took longer than C on the prism. These short
orbits do not establish accuracy on long or chaotic trajectories.

## Derivative workspaces during continuation

Both Rust builds traced the square prism from `wind=45`, `q=4.5` for
28 points, then localized the first maximum. Both used a 256-step grid,
arclength step 0.4, Newton tolerance 1e-12 and bracket width 1e-6.
Each pair used the same mesh. The driver verified the bracket, turn
kind, independent wind reference, work count and complete report digest,
including every node, tangent diagnostic, restart record and localized turn.

| Method | Intervals | Work units | Before | Reuse |
| --- | ---: | ---: | ---: | ---: |
| Multiple shooting | 8 | 39,177,474 | 875.706 (53.920) | 674.677 (69.695) |
| Collocation | 16 | 1,996,722 | 67.256 (4.633) | 43.244 (5.397) |
| Collocation | 32 | 3,774,834 | 111.714 (5.164) | 82.303 (5.462) |
| Collocation | 64 | 7,329,042 | 221.698 (18.369) | 163.673 (7.562) |
| Collocation | 128 | 14,388,066 | 695.411 (89.950) | 571.706 (60.312) |

The new build reuses evaluation stacks, directional derivative buffers
and right-hand side work arrays within a solve. Median times fell by
18–36% with identical report hashes. An experimental column index for
the sparse solve gave inconsistent improvements and was dropped. These
figures compare full Rust workflows. They give no relative timing for
C AUTO, whose continuation, error tests and mesh adaptation differ.
