# Notebooks

Seven guided notebooks with tasks to follow cell by cell.

| Notebook | You will |
|---|---|
| [01_first_steps.ipynb](01_first_steps.ipynb) | load an example model, run it, plot it, change a parameter, find the equilibria |
| [02_bifurcations.ipynb](02_bifurcations.ipynb) | follow a branch of equilibria with AUTO, find its Hopf point, follow the periodic branch from it |
| [03_control.ipynb](03_control.ipynb) | linearise, check controllability, place the poles, run the closed loop, compare with LQR |
| [04_phase.ipynb](04_phase.ipynb) | measure asymptotic phase, draw isochrons and predict phase locking of a weakly coupled pair |
| [05_map_cobweb.ipynb](05_map_cobweb.ipynb) | construct a cobweb from stored map iterations and predict the two-cycle multiplier |
| [06_step_refinement.ipynb](06_step_refinement.ipynb) | choose a step using the exact oscillator solution, compare output times and interpret an early termination |
| [07_return_gaps.ipynb](07_return_gaps.ipynb) | pause and verify a parameter path, locate two folds, and distinguish slow relaxation from coexistence |

## Open them

```
pip install "xpplab[all]" jupyterlab
jupyter lab notebooks/
```

The notebooks load packaged examples or build models from source text.
Use a matching development Python package and engine for notebook 06
(`xpplab.verification`) and notebook 07 (`xpplab.sweeps`). Run the notebooks
to generate the plots. Notebook 07 also has a Spanish overview and
assignment.

`python/tests/test_notebooks.py` runs each notebook in a fresh kernel and
fails on any error. It needs `nbclient`, `nbformat` and `ipykernel`, and is
skipped where they are missing.
