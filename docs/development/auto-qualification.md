# AUTO scientific qualification

The following checks compare features of a branch with independent equations,
time integrations or limiting solutions. Rows from two adaptive runs can
represent different states. Compare the physical parameter, state, period,
branch family and stability spectrum before comparing numerical values.

| Phenomenon | Independent check | Reproduction in this repository |
| --- | --- | --- |
| Equilibrium fold | The two-parameter normal form has an explicit fold locus. Check both traced arms, the Hopf locus and their limits. | `python/tests/test_codim2_guide.py` |
| Transcritical | For `x'=x*(a-x)`, the families are `x=0` and `x=a`. The real eigenvalue `a-2*x` changes sign in opposite directions. Two continuation steps recover both families on both sides of zero. | `python/tests/test_auto_transcritical.py` |
| Pitchfork | The parent `x=0` loses stability and the daughter satisfies `x²=r` on both arms. Check the branch point and XPPAUT's automatic switch. | `python/tests/test_reference.py`, examples from **auto from** |
| Supercritical and subcritical Hopf | Radial normal forms give the period and transverse multiplier. An extra decoupled mode checks a higher-dimensional orbit through the original Floquet calculation. | `python/tests/test_auto_floquet.py` |
| Planar Hopf criticality | On the Bautin normal form at angular frequency 2, the predicted coefficient is the cubic parameter. The query resolves both signs and leaves zero and $10^{-8}$ unresolved. Independent periodic branches satisfy $a=r^4-cr^2$ and have the predicted stabilities. A nonlinear coordinate transform exercises quadratic projection terms, and a linear stretch checks the adjoint and the coefficient's normalization. | [Worked example, model and notebook](../reference/auto-criticality.md), `python/tests/test_hopf_criticality.py` |
| Fold of cycles | Morris–Lecar's two nearby cycles require physical branch matching. Independent periodic boundary-value solutions and the integrated divergence distinguish their stabilities, with explicit uncertainty near the merger. | `tools/wasm_probe/check_orbit_stability.py` and the experimental AUTO workflow |
| Period doubling | A simple real multiplier crosses −1. The switched orbit has twice the period, a nonzero daughter amplitude and the predicted four-state trajectory. | `tools/wasm_probe/period_doubling.py` and `check_secondary_orbits.py` |
| Torus onset | A conjugate pair crosses the unit circle away from ±1 on the parent. Check the analytical spectrum and an independently integrated modulation. The test follows the parent cycle. | `tools/wasm_probe/torus.py` and `check_secondary_orbits.py` |
| Cusp and Bogdanov–Takens | Locate the cusp using the fold curve and approach the zero-frequency endpoint of the Hopf curve. These are geometric estimates of codimension-two points. | `python/tests/test_codim2_guide.py` |
| Homoclinic and heteroclinic | The homoclinic curve approaches the Melnikov slope 6/7. The travelling front has an independent speed relation and limiting states. Check continuation in physical coordinates. | `python/tests/test_auto_bvp_homoclinic.py` |

Run the named Python suites with `python -m pytest` against the built shared
engine. The [browser qualification tools](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/tools/wasm_probe)
contain the commands and fixtures for the independent periodic checks.

## Reading the stability output

The [endpoint tests](https://github.com/CesarPerdomoDiaz/xpplab/blob/codex/xpp-scientific-integration/python/tests/test_auto_endpoints.py)
follow $x'=x(a-x)$ from $a=-1$ with $-1.05 \leq a \leq 1$.
The parent $x=0$ crosses the upper bound. AUTO reuses a branch number
for the two directions of $x=a$. Their endpoint labels have distinct
indices and native causes. Diagram slices and reopened files retain
the recorded row codes. For an older file, absence of these codes
means the cause was not recorded. A subsequent run gets its own summary.
The session test checks each label and signed point in the MCP response
against the replayed diagram, including the unknown stability of starts.

Native diagrams preserve AUTO's signed point number. At a start or branch
switch, the new point can already have a sign while its spectrum is still
missing. On the transcritical daughter the first signed points on **both**
arms can give the opposite of the analytical stability. The original signed
number remains available for file compatibility. The Python point and
notebook representation show **unknown** when the spectrum is unavailable.
Use adjacent measured points and the analytical derivative to see the
stability exchange. At zero the linearization alone cannot decide
asymptotic stability.

For continuous autonomous periodic orbits the flow gives one multiplier
at +1. A second mode near the unit circle calls for convergence checks.
Full-system integration and independent boundary conditions can resolve
branches that are too close to distinguish from the raw stability flag.
The tolerances in these checks are local to the model, observable and
sampling regime. They do not establish precision for arbitrary models.
