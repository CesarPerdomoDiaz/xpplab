"""Balance Valgrind work while keeping every test in a module on the same runner."""
from collections import Counter

import pytest


# Hosted run 52570030776 put 817 s of FHN, 766 s of known-force
# identification and 339 s of isochrons on a single runner. Weights below
# are approximate test equivalents, from measured slow calls and the new
# multi-resolution DOP853 checks. Unknown modules always participate.
EXTRA_WORK = {
    "test_learn.py": 470,
    "test_auto.py": 410,
    "test_fhn_phase_lesson.py": 400,
    "test_known_force.py": 370,
    "test_galloping_study.py": 175,
    "test_isochrons.py": 165,
    "test_sheared_floquet_study.py": 145,
    "test_floquet_cancellation_study.py": 110,
    "test_floquet_evidence.py": 85,
    "test_ordered_sweep.py": 75,
    "test_basin_equilibrium_evidence.py": 60,
    "test_phase_model.py": 60,
    "test_auto_resume.py": 50,
    "test_auto_wide_headers.py": 50,
    "test_figure.py": 45,
    "test_equilibrium_search.py": 35,
    "test_asymptotic_phase.py": 30,
}


def module_owners(sizes, total):
    """Place the heaviest module next on the least loaded runner."""
    loads = [0] * total
    owners = {}
    weights = {p: n + EXTRA_WORK.get(p.name, 0) for p, n in sizes.items()}
    for path in sorted(sizes, key=lambda p: (-weights[p], p)):
        runner = min(range(total), key=loads.__getitem__)
        owners[path] = runner + 1
        loads[runner] += weights[path]
    return owners


def pytest_addoption(parser):
    parser.addoption("--vg-part", type=int, required=True)
    parser.addoption("--vg-parts", type=int, required=True)


def pytest_collection_modifyitems(config, items):
    part = config.getoption("--vg-part")
    total = config.getoption("--vg-parts")
    if not 1 <= part <= total:
        raise pytest.UsageError("Select a Valgrind partition from 1 through --vg-parts.")
    sizes = Counter(item.path for item in items)
    owners = module_owners(sizes, total)
    keep, deselected = [], []
    for item in items:
        target = keep if owners[item.path] == part else deselected
        target.append(item)
    items[:] = keep
    config.hook.pytest_deselected(items=deselected)
