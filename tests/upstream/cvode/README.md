# XPPAUT CVODE tolerance reproduction

The public manual defines TOLER as relative and ATOLER as absolute. The stock integrators and fitting code pass `&TOLER, &ATOLER` in that order. The wrapper's `cvode` entry named its arguments `atol, rtol`, propagated them to `ccvode` directly or through `one_flag_step_cvode`, and finally called `CVodeMalloc(..., SS, rtol, atol, ...)`. The first pointer consequently became absolute in both paths. [8.0 source](https://github.com/CesarPerdomoDiaz/xpplab/blob/f48ffdb26936aee638d6720cb3ab865f51af9df8/engine/xppaut/cv2.c) · [8.4.2 integrator](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/integrate.c) · [8.4.2 wrapper](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/cv2.c) · [Manual](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/xpp_sum.tex#L327-L330)

Run the supplied file with an unmodified stock binary. The last line has time 100 and concentrations approximately −6.62401, −3.48033e−6 and 7.62402.

```sh
xppaut robertson.ode -silent -outfile historical.dat
```

[upstream.patch](upstream.patch) changes one pair of formal argument names at the outer dispatcher and its prototype. Both ordinary and event paths then forward correctly to the unchanged allocator. In a private stock source checkout, apply the patch, rebuild the same executable and rerun the same input. The final concentrations become approximately 0.61724037, 6.1531559e−6 and 0.38275346. Both 8.0 and the tagged 8.4.2 sources accepted this patch and passed this numerical test on Windows. The separate XPP Lab integration adds compatibility settings, failure diagnostics and migration notices.

```sh
git apply --check /path/to/upstream.patch
git apply /path/to/upstream.patch
# Rebuild XPPAUT with the same compiler and flags used for the stock run.
xppaut robertson.ode -silent -outfile corrected.dat
```

For the XPP Lab study, build both original stock releases, both privately patched releases and the current shared library. Keep the original candidate wheel. The repository's [Windows stock builder](../build_stock_windows.py) builds the original sources with batch-only platform adapters. The verification runs the analytical forced problem, two Robertson time grids and Hodgkin–Huxley. It compares all stored values against the frozen wheel and asserts independent analytical or Radau accuracy bounds on corrected results. The historical corpus test and this scientific correction are independently reproducible.

```sh
python tests/upstream/cvode/qualify.py --engine build/engine/libxppe.so \
  --stock80 /path/to/stock80 --stock842 /path/to/stock842 \
  --patched80 /path/to/patched80 --patched842 /path/to/patched842 \
  --candidate-wheel /path/to/original-platform-wheel.whl --output cvode-results.json
python tests/upstream/cvode/corpus.py --exe build/cli/xppaut-headless --output corpus.json
ctest --test-dir build -R 'cvode_tolerance_forms|golden_examples' --output-on-failure
python -m pytest python/tests/test_cvode_tolerances.py
```

Use a platform-matching candidate wheel, current Python source, NumPy, SciPy and psutil. The integration uses XPPAUT's ordinary binary32 observation storage. The standalone `CVodeMalloc` test uses binary64 directly and checks that a uniform absolute-tolerance vector reproduces scalar tolerances. Exchanging unequal per-component tolerances changes accuracy for the active component with the constant component acting as a control. At scalar fixed absolute tolerance, tightening relative tolerance independently improves accuracy.

[Windows scientific results and binary digests](windows.json) · [Windows 197-fixture scan](corpus-windows.json) · [User-facing migration notes](../../../docs/development/cvode-tolerances.md)
