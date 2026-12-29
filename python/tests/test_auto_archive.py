"""What a new diagram can verify, and what a legacy file cannot."""
import numpy as np
import pytest

import xpplab as xs


SOURCE = """par a=.25,b=0
x'=a-b*x-x*x
init x=.5
@ ds=-.02,dsmax=.04,parmin=-.8,parmax=.6
done
"""
PRECISION = dict(epsl=1.e-9, epsu=1.e-8, epss=3.e-9, ncol=6, suppbp=1)
OPTIONS = dict(PRECISION, npr=7, nmax=70)
EXTRA = b"# XPP Lab restart:"


def compute(m, path):
    d = m.auto.equilibria("a", **OPTIONS)
    curve = m.auto.continue_from(d.first("LP"), "two-parameter", second="b", nmax=23, ds=.02)
    assert curve.termination == "step_limit"
    m.auto.save(path)
    return curve[-1].label


def axis_slots(au):
    return [au._eng.call("xppe_auto_main_slot", i, check=False) for i in (0, 1)]


def evidence(au):
    return (axis_slots(au), [au.get(k) for k in OPTIONS],
            [(p.label, p.type, p.index, p.parameter, p.parameters, p.termination, p.curve_restart)
             for p in au.diagram])


def restart_lines(path):
    lines = path.read_bytes().splitlines()
    # XPPAUT stores the last index followed by n+1 rows, each occupying
    # one header, ten scalars and one state record for this 1D example.
    return [line for line in lines[16+3*(1+int(lines[15])):] if line.strip() and line[:1] != b"#"]


def test_new_files_restore_the_oriented_pair_and_all_numerics(tmp_path):
    p = tmp_path / "curva á.auto"
    with xs.Model.from_text(SOURCE) as m:
        end = compute(m, p)
        m.auto.parameters("b", "a")
        m.auto.save(p)
        original = evidence(m.auto)
    assert p.read_bytes().count(EXTRA) == 1
    assert p.read_bytes().splitlines()[-1].startswith(b"# XPP Lab model:")
    # A copy made on another OS can have different line endings.
    p.write_bytes(b"\r\n".join(p.read_bytes().splitlines()) + b"\r\n")
    with xs.Model.from_text(SOURCE.replace("\n", "\r\n")) as m:
        au = m.auto
        au.set(ncol=3, epsl=5e-4, epsu=3e-4, epss=4e-4, suppbp=0)
        au.load(p)
        assert evidence(au) == original
        assert axis_slots(au) == [1, 0]
        for name, value in PRECISION.items():
            assert au.get(name) == value
        old = restart_lines(p)
        for i in range(3):
            again = tmp_path / f"again{i}.auto"
            au.save(again)
            assert restart_lines(again) == old
            assert again.read_bytes().count(EXTRA) == 1
            au.load(again)
            assert evidence(au) == original
        first = au.continue_from(end, "resume", nmax=12, ds=.008, dsmax=.02)
        assert first.termination == "step_limit"
        assert max(abs(p.value + p.value2**2/4) for p in first) < 1e-8
        au.save(tmp_path / "more.auto")
        d = au.load(tmp_path / "more.auto")
        assert d[-1].label > end
        second = au.continue_from(d[-1], "resume")
        assert len(second) == 12 and second[-1].curve_restart == "fold-curve"
        assert max(abs(p.value + p.value2**2/4) for p in second) < 1e-8


def test_same_names_do_not_admit_a_different_vector_field(tmp_path):
    p = tmp_path / "fold.auto"
    with xs.Model.from_text(SOURCE) as m:
        compute(m, p)
    with xs.Model.from_text(SOURCE.replace("-x*x", "-2*x*x")) as changed:
        au = changed.auto
        au.equilibria("b", nmax=12)
        before = evidence(au)
        with pytest.raises(xs.EngineError, match="model source"):
            au.load(p)
        assert evidence(au) == before
        # Older XPPAUT files have no source fingerprint. Leave that
        # limitation explicit even after re-saving the legacy file.
        old = tmp_path / "legacy.auto"
        old.write_bytes(b"".join(line for line in p.read_bytes().splitlines(keepends=True)
                                 if not line.startswith(EXTRA)))
        assert au.load(old)[-1].two_parameter
        assert "fingerprints unavailable" in changed.log
        au.save(tmp_path / "old-copy.auto")
        assert EXTRA not in (tmp_path / "old-copy.auto").read_bytes()


def test_source_verification_covers_parsed_includes(tmp_path):
    path = tmp_path / "local.ode"
    include = tmp_path / "dynamics.inc"
    lines = SOURCE.splitlines()
    path.write_text("\n".join((lines[0], "#include dynamics.inc", *lines[2:])) + "\n")
    include.write_text(lines[1] + "\n#done\n")
    saved = tmp_path / "local.auto"
    with xs.load(path) as first:
        compute(first, saved)
    include.write_text("x'=a-b*x-2*x*x\n#done\n")
    with xs.load(path) as changed:
        with pytest.raises(xs.EngineError, match="model source"):
            changed.auto.load(saved)
        assert not changed.auto.diagram


def test_incomplete_or_changed_archive_keeps_current_data_and_settings(tmp_path):
    valid, bad = tmp_path / "good.auto", tmp_path / "damaged.auto"
    with xs.Model.from_text(SOURCE) as model:
        au = model.auto
        label = compute(model, valid)
        saved = valid.read_bytes()
        rows = saved.splitlines(keepends=True)
        record = next(line for line in rows if line.startswith(EXTRA))
        latest = restart_lines(valid)[-1]
        bad_record = record.split()
        bad_record[10] = b"8"  # invalid NCOL
        bad_options = b" ".join(bad_record) + b"\n"
        # Deliberately change one restart vector without touching the
        # coordinates drawn in the diagram.
        changed = saved.replace(latest + b"\r\n", b"       9.0\r\n") if b"\r\n" in saved else (
            saved.replace(latest + b"\n", b"       9.0\n"))
        assert changed != saved
        before = evidence(au)
        for data, why in ((b"".join(rows[:22]), "incomplete"),
                          (b"".join(rows[:10]), "incomplete"),
                          (saved.replace(record, bad_options), "settings"),
                          (saved.replace(record, record*2), "settings"),
                          (changed, "restart data")):
            bad.write_bytes(data)
            with pytest.raises(xs.EngineError, match=why):
                au.load(bad)
            assert evidence(au) == before
        follow = au.continue_from(label, "resume", nmax=12, ds=.008, dsmax=.02)
        assert len(follow) == 12 and follow[-1].label > label
        assert np.isfinite([p.value for p in follow]).all()


def test_missing_restart_vectors_allow_legacy_inspection_only(tmp_path):
    saved = tmp_path / "with.auto"
    old = tmp_path / "rows.auto"
    with xs.Model.from_text(SOURCE) as model:
        au = model.auto
        label = compute(model, saved)
        original = saved.read_bytes()
        rows = original.splitlines(keepends=True)
        old.write_bytes(b"".join(rows[:16+3*(1+int(rows[15]))]))
        d = au.load(old)
        assert len(d) == 1+int(rows[15])
        assert all(p.curve_restart is None for p in d)
        assert "Inspection only" in model.log
        for action in (lambda: au._eng.call("xppe_auto_grab", label), lambda: au.save(saved),
                       lambda: au.parameters("a"), lambda: au.orbit(label)):
            with pytest.raises(xs.EngineError, match="inspection only"):
                action()
        assert saved.read_bytes() == original
        au.reset()
        assert len(au.equilibria("a", nmax=5)) == 5
