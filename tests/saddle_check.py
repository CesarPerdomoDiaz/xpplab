"""Independent trajectories for the real batch and desktop saddle examples."""

import csv
import math


def verify_shots(path, discrete):
    with path.open(encoding="utf-8", newline="") as stream:
        table = csv.DictReader(stream)
        if table.fieldnames != ["run", "event", "T", "X", "Y"]:
            raise ValueError(f"Unexpected shooting fields {table.fieldnames}")
        rows = list(table)
    per, count = (4, 2) if discrete else (65, 4)
    if len(rows) != per * count:
        raise ValueError(f"Expected {count} complete runs, got {len(rows)} samples")
    seen = set()
    for i in range(count):
        branch = rows[i * per:(i + 1) * per]
        forward = float(branch[-1]["T"]) > 0
        # The unstable flow eigenvector is (1,0) and the stable one is
        # (-4,3)/5. For the map, the y axis is unstable with multiplier -2.
        vector = (0., 1.) if discrete else (1., 0.) if forward else (-.8, .6)
        projection = sum(v * float(branch[0][key]) for v, key in zip(vector, ("X", "Y")))
        start = math.copysign(.125, projection)
        seen.add((forward, start))
        for j, p in enumerate(branch):
            t = j if discrete else j / 256 if forward else -j / 256
            if (int(p["run"]), int(p["event"]), float(p["T"])) != (i, 0, t):
                raise ValueError(f"Unexpected run, event or time in {p}")
            factor = (-2.)**j if discrete else math.exp(t if forward else -2*t)
            for v, key in zip(vector, ("X", "Y")):
                if not math.isclose(float(p[key]), start * factor * v, rel_tol=3e-7, abs_tol=1e-10):
                    raise ValueError(f"Run {i}, row {j} left its exact trajectory in {key}")
    if len(seen) != count:
        raise ValueError("Missing or repeated saddle direction")
