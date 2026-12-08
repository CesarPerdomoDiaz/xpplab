# Corrected CVODE relative and absolute tolerances

XPP Lab now passes `TOL` (also `TOLER`) to CVODE's scalar relative tolerance and `ATOL` (also `ATOLER`) to its scalar absolute tolerance. The bundled CVODE controls a weighted RMS norm using the component scale `rtol * abs(y[i]) + atol`. Absolute tolerance therefore matters most near zero. XPPAUT documents precisely these meanings. [Upstream manual](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/xpp_sum.tex#L327-L330) · [Bundled CVODE interface](https://github.com/Ermentrout/xppaut/blob/497bf97671fed6fcee85ba1f425bda145dc61f5c/cvode.h)

## Reproducing an earlier result

Stock XPPAUT 8.0, stock 8.4.2 and the frozen XPP Lab 0.3.0 candidate interchanged the two inputs. To replay a result created with one of those engines, retain the original public tolerance values and select `@ cvodeold=1` in the model. The same choice is available through the desktop command `set cvodeold=1`, Python `m.run(cvodeold=1)`, the C setter, and local models in the browser lab. For batch runs, `xppaut-headless model.ode -silent -with "CVODEOLD=1"` selects historical behavior for that run.

The default is `CVODEOLD=0`. Changing modes with unequal tolerances can change trajectories even when both runs report completion. The default tolerances are both 0.001, so exchanging them has no effect. Set both tolerances deliberately when the model includes states on very different scales. XPPAUT exposes one absolute tolerance across the states. The underlying CVODE library also has a scalar-relative, vector-absolute interface for direct library callers.

Ordinary run diagnostics expose the specified values in `toler` and `atoler`, the mode in `cvode_tolerance_mode` and the applied values in `effective_rtol` and `effective_atol`. The desktop run report and the browser status also show the effective pair. When CVODE rejects accuracy beyond floating-point precision, the diagnostic gives both suggested settings in the user's original option names.

## Scientific evidence

Robertson kinetics conserves the sum of three nonnegative concentrations. In the 129-sample experiment to time 100, both unmodified stock releases returned a negative first concentration even though the integration completed. Each patched stock release reproduced the corrected XPP Lab result to the precision of its text export. Reference errors below are maxima across all samples and states against SciPy Radau at relative tolerance 3e−12 and absolute tolerance 1e−14.

| Engine and input | Minimum concentration | Maximum error |
| --- | ---: | ---: |
| Stock 8.0 and 8.4.2, TOL=1e−4, ATOL=1e−9 | −6.6240139 | 7.49607 |
| Patched 8.0 and 8.4.2, same options | 0 | 4.5831e−5 |
| Corrected XPP Lab, same options | 0 | 4.5834e−5 |
| Corrected XPP Lab, TOL=1e−7, ATOL=1e−12 | 0 | 3.8047e−7 |

At the tighter pair, the analytical forced stiff solution had maximum absolute error 1.2242e−7. Robertson's early transient had maximum error 2.9543e−8. The shipped Hodgkin–Huxley model had maximum voltage error 0.005406 mV over 20 ms. XPP Lab stores observations as binary32. The C tests also exercise independent relative and absolute controls, a vector of absolute tolerances, global event restarts, invalid inputs, precision failures and recovery. [Reproduction and numerical records](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/tests/upstream/cvode)

## Changes in the 197 original fixtures

Comparing both modes on Windows gave identical values for 183 numeric fixtures and matching no-output results for 10. Four fixtures changed solely under their explicitly unequal CVODE settings. Every fixture retained its output dimensions and time coordinates. These differences measure divergence between the two runs. The analytic and Radau comparisons above measure accuracy against independent references.

| Source | Changed rows / rows | Largest absolute difference in any output column |
| --- | ---: | ---: |
| fieldnoy.ode | 2,000 / 2,001 | 10.5940 |
| itoy.ode | 2,000 / 2,001 | 2.96170 |
| toy_ok.ode | 1,200 / 1,201 | 81.4314 |
| waterwheel.ode | 4,000 / 4,001 | 19.3419 |

The original golden suite selects historical CVODE when checking the original XPPAUT corpus. It uses the original references. The mode comparison records both trace digests and maximum differences per output column. [Corpus measurements](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/tests/upstream/cvode/corpus-windows.json)

## Frozen candidate and backport

The archived Windows 0.3.0 wheel from source `f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95` independently reproduced the historical traces. The test loaded the wheel's own ABI 26 Python binding and extracted its original engine into temporary storage. For all eight model/tolerance combinations, every stored state matched current historical mode exactly. The candidate with exchanged public inputs matched corrected mode exactly. The same faulty source binding applies to the candidate's other platforms. Direct candidate binary measurements here cover Windows.

A targeted versioned backport is justified before publishing that candidate as a scientific release. Build a new candidate from the frozen source plus this correction, the explicit compatibility option and its regression checks. Qualify new artifacts on every supported platform and publish their own hashes alongside release notes. The prior candidate and its archived checksums remain available for reproducing historical work.
