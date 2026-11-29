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

The tagged stock executable and a trial embedding still need separate
numerical qualification. The engineering assessment uses the tagged source
and [upstream release notes](https://github.com/Ermentrout/xppaut/releases/tag/v8.4.2).
