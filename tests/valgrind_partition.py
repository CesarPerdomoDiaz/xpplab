"""Balance collected case counts while keeping each module on one memory-check runner."""
from collections import Counter

import pytest


def pytest_addoption(parser):
    parser.addoption("--vg-part", type=int, required=True)
    parser.addoption("--vg-parts", type=int, required=True)


def pytest_collection_modifyitems(config, items):
    part = config.getoption("--vg-part")
    total = config.getoption("--vg-parts")
    if not 1 <= part <= total:
        raise pytest.UsageError("Select a Valgrind partition from 1 through --vg-parts.")
    sizes = Counter(item.path for item in items)
    loads = [0] * total
    owners = {}
    # These modules spend most of their time integrating, including the
    # shared lesson fixture. Distribute them before balancing case counts.
    slow = {"test_learn.py", "test_auto.py", "test_isochrons.py", "test_asymptotic_phase.py"}
    for path in sorted(sizes, key=lambda p: (p.name not in slow, -sizes[p], p)):
        runner = min(range(total), key=loads.__getitem__)
        owners[path] = runner + 1
        loads[runner] += sizes[path]
    keep, deselected = [], []
    for item in items:
        target = keep if owners[item.path] == part else deselected
        target.append(item)
    items[:] = keep
    config.hook.pytest_deselected(items=deselected)
