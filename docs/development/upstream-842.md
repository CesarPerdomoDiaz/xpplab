# XPPAUT 8.4.2 engineering briefing

Bard Ermentrout reported a newer XPPAUT in [XPP Lab issue #168](https://github.com/CesarPerdomoDiaz/xpplab/issues/168).
The upstream project published [XPPAUT 8.4.2](https://github.com/Ermentrout/xppaut/releases/tag/v8.4.2)
on 21 November 2026. The annotated tag points to
[`497bf976`](https://github.com/Ermentrout/xppaut/tree/497bf97671fed6fcee85ba1f425bda145dc61f5c).
The upstream default branch subsequently merged
[parser fixes for trailing comments and signed operands](https://github.com/Ermentrout/xppaut/pull/19).
The version assessment below uses the release tag.

## What changed

XPP Lab's reference is the unmodified November 2023 release, recorded in
[its initial commit](https://github.com/CesarPerdomoDiaz/xpplab/tree/f48ffdb26936aee638d6720cb3ab865f51af9df8/engine/xppaut).
Compared by top-level filename after normalizing CRLF to LF and excluding
AppleDouble metadata, 77 of the 100 shared C files and 12 of the 107 shared
headers differ. The tag adds nine C files and five headers. In the two
trees, all 216 `.ode` files at shared relative paths have identical text
after the same line-ending normalization. This comparison covers input
files and source text. Execution can still differ.

| Area | Tagged upstream additions | XPP Lab integration question |
| --- | --- | --- |
| Phase and periodic orbits | `periodic_ic.c`, `phase_red.c` and the averaging extensions add stable-periodic-orbit detection, isostables, Floquet functions and second-order interactions. | Compare normalization and phase conventions with the single-cycle and interaction APIs using the radial clock and a nonsymmetric oscillator. Coordinate on extracting reusable numerical entry points. |
| Lyapunov analysis | `lyapunov.c` has a new double-precision QR integrator and diagnostics for the full spectrum. | Establish analytic, convergence and native/WebAssembly references. Keep algorithm and precision differences visible in result metadata. |
| AUTO | `hopf_l1.c`, `dde_po.c`, `dde_po_xpp.c` and `del_spec.c` extend Hopf and delay analysis. The release also adds homoclinic and heteroclinic branch support. | Compare saved diagrams, special-point labels, restart and parameter conventions with existing AUTO cases before exposing the additions. |
| Scripting and output | `xpp_script.c` drives the X11 interface and records scripts. The release adds SVG and batch plotting. | Discuss a shared description for replayable scientific operations. Keep the XPP Lab command language and Python echo compatible. |
| Parser and memory fixes | Parser, integration and storage files changed, and the release reports hardening fixes. | Review small fixes individually against XPP Lab's [upstream fix register](../upstream-issues.md). Reproduce overlapping fixes with a minimal model and contribute any locally fixed cases upstream. |

## Integration and maintainer discussion

1. Preserve the existing 8.0 oracle and its 187 identical examples and 10
   expected no-output cases. Build stock 8.4.2 separately with its own
   compiler flags and record the same fixtures against that reference.
2. Classify changed results with stock 8.0, stock 8.4.2 and the experimental
   embedding. An 8.4.2 difference becomes an upstream behavior change only
   after it reproduces with the upstream executable. Keep a per-case record
   of method, compiler, platform, diagnostics and tolerances.
3. Review independent crash fixes and parser compatibility separately from
   numerical feature adoption. Use a pinned, isolated integration branch
   for the larger change. Check native CI, sanitizers, model preservation,
   Python and desktop replay, and the browser separately before promotion.
4. Ask upstream which release or commit maintainers recommend as the stable
   integration base. Discuss a small headless API and common fixtures for
   parser behavior, phase normalization and AUTO branch restart. Agree how
   XPP Lab's fixes can be submitted and attributed while keeping the core
   divergence reviewable.

The [three-engine qualification](upstream-qualification.md) runs both stock
executables and the current embedding. It also exercises selected scientific
kernels in the tagged tree. A future embedding of 8.4.2 requires its own tests.
The [upstream release notes](https://github.com/Ermentrout/xppaut/releases/tag/v8.4.2)
describe the tagged changes.

## Which implementation offers which operation?

On 3 December 2026 the latest upstream release was still 8.4.2. The
[upstream default-branch revision](https://github.com/Ermentrout/xppaut/tree/b0255bd6977882252db0303ce166ad9c3d1741f9)
includes the later parser fixes. The following distinctions matter when
choosing a reference for a model.

| Workflow | Upstream evidence | XPP Lab scope and next comparison |
| --- | --- | --- |
| Scripting | The tagged X11 recorder can drive menus, answer dialogs and move in AUTO. | XPP Lab commands record model operations as executable Python. Compare scientific output and state after replay, allowing different UI actions. |
| Delay bifurcations | The tag includes dedicated periodic delay continuation and delay spectrum code. | A time-domain delay simulation does not qualify its continued periodic spectrum. Preserve the separate delay solver and use independently known characteristic roots before exposing any new delay continuation. |
| Maps and cobwebs | Stock XPPAUT ships a model that constructs a cobweb. XPPAUT-Web also documents a dedicated **Viewaxes → Cobweb** command and logistic-map script. | The browser lab iterates maps and exports trajectories. A cobweb consists of alternating vertical and horizontal segments between the map and the diagonal. Verify the iteration sequence and segment endpoints before attributing a dedicated cobweb view to either engine. |
| Phase methods | The tagged `phase_red.c` adds isostable quantities, Floquet functions and second-order interaction functions. | XPP Lab's first-order adjoint/interaction workflow has direct full-system checks. Compare conventions for phase zero and physical time before importing higher-order features. |
| Lyapunov spectrum | The tagged implementation uses QR for multiple exponents and reports a divergence check. | The current two-trajectory diagnostic estimates a leading exponent. An analytic linear spectrum, ordered exponents under refinement and the sum-versus-divergence identity are appropriate gates for a QR import. |
| Hopf criticality | The tagged code computes the first Lyapunov coefficient on a Hopf curve and marks generalized Hopf points. | XPP Lab can restart cycles of the two Hopf normal forms and measure their stability. Those runs do not provide a general first-Lyapunov-coefficient estimator. Use opposite coefficient signs and a known generalized Hopf before exposing it. |

Primary sources include the [tagged release history](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/HISTORY),
[stock cobweb model](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/ode/cobweb2.ode)
and [XPPAUT-Web user guide](https://github.com/ZetaOne/XPPAUT-Web/blob/9db2bcb9899b73e143b03a31104e5cc2f9289e6e/README.md).

## Browser projects

* **XPPAUT-Web** compiles XPPAUT for the browser with Emscripten. Its interface
  retains XPPAUT's menus, scripts and AUTO workflow. Its guide includes a
  Morris–Lecar diagram and examples that exercise map iteration, criticality
  and Lyapunov analysis. [Project source and build instructions](https://github.com/ZetaOne/XPPAUT-Web/tree/9db2bcb9899b73e143b03a31104e5cc2f9289e6e)
* **XPP Studio 1.5** is a separate single-page browser workbench. It reads
  XPPAUT model text, supplies its own browser analysis and scripting
  interface, and exercises its numerical core and examples through Node
  tests. Its documented features include cobwebs and periodic points of
  maps, and it has its own continuation tests. [Project source and tests](https://github.com/xpp-studio/xpp-studio/tree/70ed73b1d1763f4090fcccc0cbb0edd98666e2d0)
* **XPP Lab** embeds the XPPAUT C engine behind native desktop, Python and
  batch entry points. Its browser worker compiles the corresponding engine
  for local use. A shared parser makes model exchange convenient, while
  independent equations and trajectories determine which continuation
  operations each interface can claim. [Embedding and browser source](https://github.com/CesarPerdomoDiaz/xpplab/tree/7263c8938b4532907d160079a95c01cbef965aaf)

The comparison above is based on the projects' pinned source and their
documented examples. An inter-project numerical comparison would require
running matching settings and checking the resulting branches independently.
