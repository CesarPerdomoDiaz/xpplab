"""Balance Valgrind work while keeping every test in a module on the same runner."""
from collections import Counter

import pytest


# Hosted run 52556514360 had four similar case counts and a 25 to 66
# minute spread. The FHN reduction alone took 820 s on the same runner as
# AUTO. Add a rough cost in ordinary test equivalents for slow modules.
# These hints affect ordering and placement only. Unknown files still run.
EXTRA_WORK = {
    "test_auto.py": 440,
    "test_fhn_phase_lesson.py": 320,
    "test_learn.py": 260,
    "test_galloping_study.py": 100,
    "test_isochrons.py": 80,
    "test_ordered_sweep.py": 42,
    "test_equilibrium_search.py": 35,
    "test_asymptotic_phase.py": 24,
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
