# Scientific integration for 0.4.0 and later

This is a development and validation record. Keep the C engine as the production
default. Leave [the frozen candidate](https://github.com/CesarPerdomoDiaz/xpplab/pull/343),
published packages and deployment unchanged.

## Starting revision

The 15 December 2026 inspection found [#357](https://github.com/CesarPerdomoDiaz/xpplab/pull/357)
open and mergeable. Its head `fb3e665f532d18ca98d3491e51a2dec3ef232975`
contains 72 commits beyond main `27cc3a89a09fef91790b1f419d1acbee2477e6bb`.
Git ancestry confirms #346, #352, #353, #354, #355 and #356. These contain
the existing spruce budworm, bilingual lessons, two-axis Range, scalar
localization and Rust Cycle V work. Preserve their history. All nine pull
request workflows succeeded at that head. The manual Miri job was skipped.
The [earlier measurements](handover.md) are baseline evidence only.

## Acceptance matrix

The entries below define the gates for this iteration. A measurement is
pending until a dated result identifies its source. Distinguish a missing
capability, an unrun test, a dependency skip and an infrastructure failure.
A successful CI workflow can include skipped cases.

| Area | Acceptance test | Starting gap |
| --- | --- | --- |
| 1. Numerical reliability | Keep all 187 XPPAUT trajectories and ten expected empty results. Check analytical equilibria, complex eigenvalues, time integration and failed or partial output independently. | A missing spectrum can still appear as a stability decision in a client. |
| 2. Bifurcations | Follow both directions through a branch point. Match each endpoint to the native stopping condition, including MX. Test a periodic restart after a change of mesh against independent orbits and reject incompatible checkpoints. | API 31 reports one reason for all branches. Rust stores full nodes in memory at a fixed count. |
| 3. Computational experiments | Run, interrupt, reopen and resume the same two-axis study. Compare against a fresh run, retain failed, unresolved and unrun cells, and refuse mismatched inputs. | No interruption checkpoint for Python grids. |
| 4. Desktop | Inspect a saved grid and AUTO endpoint from the app. Preserve coordinates and missing values through data export and Python replay. Exercise the enlarged desktop on hosted Windows and Linux. | Desktop Range and archived Python grids have different representations. |
| 5. Python and MCP | Replay a multi-branch investigation and a partially completed grid from the generated scripts. Check the transport and full-precision values. | MCP estimates endpoint causes from coordinates and drops all but two. |
| 6. Browser and education | Open the continuation lab in English and Spanish, select points by keyboard, exercise diagnostics, restore a saved experiment and check exports in Chrome and Firefox. Derive and verify the Wilson–Cowan Hopf example from [#348](https://github.com/CesarPerdomoDiaz/xpplab/issues/348). | The continuation controls are English only. The video catalogue must use verified published recordings. |
| 7. Experimental Rust | Run the pinned workspace, both restart transports, C worker and cross-backend checks. Report refinement, cost and stability evidence without changing defaults. | The effect of fixed-count mesh redistribution depends on the system. |
| 8. Interoperability | Validate supported amounts, concentrations and units, guard ambiguous imports and retain the independent SBML and NeuroML comparisons. | Restricted model profiles require explicit diagnostics. |
| 9. Engineering | Build from a path with spaces. Check native tests, docs, notebooks, replay, memory tools, installed artifacts and recovery on the integration revision. | Previous platform jobs omit different optional tests. |

## Development log

### 15 December 2026

- Verified the remote main and integration refs, restored missing local Git
  history for stock comparisons and checked the open issues and branches.
  The original contributor branches remain intact. The weekly dependency
  review, intermittent uninstall report and upstream version comparison
  are separate from adoption or release decisions.
- Started the integration branch from #357. Isolated the periodic mesh,
  browser and computational study work. Use the original reference corpus,
  hosted desktop sessions and isolated test environments.
