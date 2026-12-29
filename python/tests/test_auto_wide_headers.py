"""AUTO restart integers and byte offsets at real mesh and label boundaries."""
import os
from math import tau
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs


CYCLE = """par a=.25
g=a-x*x-y*y
x'=g*x-y
y'=x+g*y
init x=.5,y=0
@ meth=rungekutta,dt=.01,total=10,maxstor=11000
done
"""
STEADY = """par a=.25
x'=a-x
init x=.25
done
"""
OPTIONS = dict(iads=0, epsl=1.e-8, epsu=1.e-8, epss=1.e-8, npr=2,
               ds=.005, dsmax=.005, parmin=-1, parmax=1, ncol=4)
FOREIGN_EOL = b"\n" if os.linesep == "\r\n" else b"\r\n"


def restart(auto):
    path, = Path(auto._eng.workdir).glob("*.s")
    return path.read_bytes()


def test_five_digit_equilibrium_label(tmp_path):
    path = tmp_path / "steady.auto"
    with xs.Model.from_text(STEADY) as model:
        au = model.auto
        au.equilibria("a", nmax=3, **OPTIONS)
        au.save(path)
        # Relabel only the last point in a legacy diagram and its matching
        # fort.8 block. This reaches the boundary without 9999 solves.
        rows = path.read_bytes().partition(b"# XPP Lab restart:")[0].splitlines()
        last = 16 + 3*int(rows[15])
        endpoint = rows[last].split()
        assert endpoint[4] == b"3"
        endpoint[4] = b"9999"
        rows[last] = b" ".join(endpoint)
        first = last + 3
        header = first + 2*(1 + int(rows[first].split()[8]))
        assert rows[header] == b"    1    3    9    3    1    1    1    2    7    0    0   36"
        rows[header] = rows[header].replace(b"    9    3", b"    9 9999")
        path.write_bytes(FOREIGN_EOL.join(rows) + FOREIGN_EOL)

        old = au.load(path)
        assert old[-1].label == 9999
        assert restart(au).splitlines() == [line for line in rows[first:] if line.strip()]
        new = au.continue_from(old[-1], "extend", nmax=3, **OPTIONS)
        assert [p.label for p in new] == [0, 10000, 10001]
        first_header = restart(au).splitlines()[0]
        assert first_header == b"    1    2    4 10000    1    1    1    2    7    0    0   36"
        au.save(path)
    with xs.Model.from_text(STEADY) as model:
        endpoint = model.auto.load(path)[-1]
        assert endpoint.label == 10001
        more = model.auto.continue_from(endpoint, "extend", nmax=3, **OPTIONS)
        assert [p.label for p in more] == [0, 10002, 10003]
        assert abs(more[0].value - endpoint.value) < 1.e-9
        assert max(abs(p.u0["X"] - p.value) for p in more) < 1.e-9


def check_cycle(auto, point, samples):
    orbit = auto.orbit(point)
    assert len(orbit) == samples
    assert abs(point.period - tau) < 1.e-8
    np.testing.assert_allclose(orbit["X"]**2 + orbit["Y"]**2, point.value, rtol=0, atol=1.e-7)


@pytest.mark.parametrize("ntst", [16, 2500])
def test_periodic_mesh_across_line_endings(tmp_path, ntst):
    path = tmp_path / "cycle.auto"
    samples = ntst*4 + 1
    with xs.Model.from_text(CYCLE) as model:
        # The circle r^2 = a has angular speed one. Keep the continuation
        # short even on the first mesh with a five-digit sample count.
        model.run(dt=tau/512, total=tau, nout=1)
        model.auto.start("periodic", "a", ntst=ntst, nmax=2, **OPTIONS)
        raw = restart(model.auto)
        header = raw.partition(b"\n")[0].rstrip(b"\r")
        expected = [1, 1, 9, 1, 2, 1, samples, 3, 2*samples + 8, ntst, 4, 36]
        assert list(map(int, header.split())) == expected
        old = b"".join(v.rjust(5) for v in header.split())
        if ntst == 16:
            assert header == old
        model.auto.save(path)

    archive = FOREIGN_EOL.join(path.read_bytes().splitlines()) + FOREIGN_EOL
    path.write_bytes(archive)
    with xs.Model.from_text(CYCLE) as model:
        au = model.auto
        end = au.load(path)[-1]
        # Check the whole extracted numeric stream before passing it on to
        # AUTO. On Windows ftell/fseek in text mode could shift this by a row.
        assert restart(au) == raw
        if ntst == 2500:
            # Previously 1 and 10001 became 110001, and 3 and 20010 became
            # 320010. Reject the old ambiguous data even without a checksum.
            broken = tmp_path / "ambiguous.auto"
            legacy = archive.partition(b"# XPP Lab restart:")[0]
            broken.write_bytes(legacy.replace(header, old, 1))
            with pytest.raises(xs.EngineError, match="restart data"):
                au.load(broken)
            assert restart(au) == raw
        check_cycle(au, end, samples)
        more = au.continue_from(end, "extend", ntst=ntst, nmax=2, **OPTIONS)
        assert abs(more[0].value - end.value) < 1.e-9
        assert more[-1].value > end.value + .001
        au.save(path)
        combined = restart(au)
        reopened = au.load(path)
        assert len(reopened) == 4 and reopened[-1].label == more[-1].label
        assert restart(au) == combined
        check_cycle(au, reopened[-1], samples)


def test_first_restart_record_preserves_all_branch_digits(tmp_path):
    path = tmp_path / "branch.auto"
    opts = dict(OPTIONS, nmax=2, ntst=16)
    with xs.Model.from_text(CYCLE) as model:
        au = model.auto
        model.run(dt=tau/512, total=tau, nout=1)
        initial = au.start("periodic", "a", **opts)
        au.continue_from(initial[-1], "extend", **opts)
        au.save(path)

        # The newest traversal comes first in the restart stream. Give
        # this whole legacy branch the same five digits in both places.
        lines = path.read_bytes().partition(b"# XPP Lab restart:")[0].splitlines()
        header = 16 + 4*(1 + int(lines[15]))
        for row in range(16, header, 4):
            lines[row] = lines[row].replace(b" -1 ", b" -12345 ", 1)
        assert lines[header].split()[3] == b"3"
        while header < len(lines) and lines[header].strip():
            assert lines[header][:5] == b"    1"
            lines[header] = b"12345" + lines[header][5:]
            header += 1 + int(lines[header].split()[8])
        path.write_bytes(FOREIGN_EOL.join(lines) + FOREIGN_EOL)

        endpoint = au.load(path)[-1]
        assert (endpoint.branch, endpoint.label) == (-12345, 3)
        more = au.continue_from(endpoint, "extend", **opts)
        assert [p.branch for p in more] == [-12345, -12345]
        au.save(path)
        assert au.load(path)[-1].branch == -12345
