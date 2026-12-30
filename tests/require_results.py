"""Fail a complete integration job if CTest or pytest silently skipped coverage."""

from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def verify(report, required):
    tree = ET.parse(report)
    cases = tree.findall(".//testcase")
    if not cases:
        raise ValueError(f"{report} has no test results")
    if missing := set(required) - {case.get("name") for case in cases}:
        raise ValueError(f"{report} omitted {sorted(missing)}")
    incomplete = []
    for case in cases:
        outcome = [node.tag for node in case if node.tag in ("failure", "error", "skipped")]
        if outcome or case.get("status", "run") != "run":
            incomplete.append(f"{case.get('name')}: {outcome or case.get('status')}")
    if incomplete:
        raise ValueError(f"{report} has {len(incomplete)} incomplete tests: {incomplete}")
    print(f"{report}: all {len(cases)} cases passed, no skips")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), sys.argv[2:])
