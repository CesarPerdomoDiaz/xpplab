"""What a new diagram can verify, and what a legacy file cannot."""
import os
import stat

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
        bad_record[10] = b"3"  # valid NCOL, different from the one saved
        changed_options = b" ".join(bad_record) + b"\n"
        endpoint = 16 + int(rows[15])*3 + 1
        values = rows[endpoint].split()
        values[0] = b"1234"
        altered = b"".join(rows[:endpoint]) + b" ".join(values) + b"\n" + b"".join(rows[endpoint+1:])
        assert altered != saved
        # Deliberately change one restart vector without touching the
        # coordinates drawn in the diagram.
        changed = saved.replace(latest + b"\r\n", b"       9.0\r\n") if b"\r\n" in saved else (
            saved.replace(latest + b"\n", b"       9.0\n"))
        assert changed != saved
        before = evidence(au)
        for data, why in ((b"".join(rows[:22]), "incomplete"),
                          (b"".join(rows[:10]), "incomplete"),
                          (altered, "diagram"),
                          (saved.replace(record, changed_options), "settings"),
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


def test_complete_restart_set_required_even_without_archive_metadata(tmp_path):
    """Truncation can remove the checksum and leave a valid-looking last label."""
    good, short = tmp_path / "intact.auto", tmp_path / "partial.auto"
    with xs.Model.from_text(SOURCE) as model:
        au = model.auto
        label = compute(model, good)
        before = evidence(au)
        rows = good.read_bytes().splitlines(keepends=True)
        s = 16 + 3*(1+int(rows[15]))
        payload = restart_lines(good)
        first = 1 + int(payload[0].split()[8])
        assert 1 < first < len(payload)
        # Header only, incomplete data, one complete record, or all but
        # the very last line. No metadata survives any of these cuts.
        for n in (1, 2, first, len(payload) - 1):
            short.write_bytes(b"".join(rows[:s]) + b"\n".join(payload[:n]) + b"\n")
            with pytest.raises(xs.EngineError, match="restart data"):
                au.load(short)
            assert evidence(au) == before
        # Neither an invented label nor two records for one label is valid.
        fields = payload[0].split()
        for invalid in (b"2147483647", payload[first].split()[3]):
            fields[3] = invalid
            short.write_bytes(b"".join(rows[:s]) + b" ".join(fields) + b"\n" +
                              b"\n".join(payload[1:]) + b"\n")
            with pytest.raises(xs.EngineError, match="restart data"):
                au.load(short)
            assert evidence(au) == before
        assert len(au.continue_from(label, "resume", nmax=5, ds=.01)) == 5


def test_rewrite_previous_layout_and_legacy_eof_duplicate(tmp_path):
    good, old, updated = (tmp_path / f"{stem}.auto" for stem in ("new", "old", "copy"))
    with xs.Model.from_text(SOURCE) as model:
        au = model.auto
        label = compute(model, good)
        original = good.read_bytes()
        record = next(line for line in original.splitlines(keepends=True) if line.startswith(EXTRA))
        v1 = record.split()[:-1]
        assert v1[4] == b"2"
        v1[4] = b"1"
        old.write_bytes(original.replace(record, b" ".join(v1) + b"\n"))
        assert au.load(old)[-1].label == label
        au.save(updated)
        assert EXTRA + b" 2 " in updated.read_bytes()
        # Old XPPAUT saved the last line twice. Those extraneous copies
        # must not turn into junk headers after the next continuation.
        old.write_bytes(original.split(EXTRA)[0] + (restart_lines(good)[-1] + b"\n") * 2)
        assert au.load(old)[-1].label == label
        au.save(updated)
        assert EXTRA not in updated.read_bytes()
        assert restart_lines(updated) == restart_lines(good)
        assert au.load(updated)[-1].label == label
        curve = au.continue_from(label, "resume", nmax=5, ds=.01)
        assert max(abs(p.value + p.value2**2/4) for p in curve) < 1e-8
        au.save(updated)
        assert au.load(updated)[-1].label > label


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


def test_save_and_install_failures_keep_the_previous_files(tmp_path):
    p = tmp_path / "intacto á.auto"
    with xs.Model.from_text(SOURCE) as model:
        au = model.auto
        label = compute(model, p)
        original = p.read_bytes()
        before = evidence(au)
        eng = au._eng
        empty = tmp_path / "empty"
        empty.mkdir()

        def set_workdir(path):
            eng.call("xppe_auto_set_workdir", os.fsencode(path))

        # A file in the user's directory cannot be mistaken for our stage.
        existing = tmp_path / f".xpplab-{os.getpid()}-0.tmp"
        existing.write_bytes(b"belongs to someone else")
        # No .s in an otherwise usable directory. Failure happens after
        # writing the numerical rows to an exclusive sibling.
        set_workdir(empty)
        with pytest.raises(xs.EngineError, match="restart data"):
            au.save(p)
        assert p.read_bytes() == original
        # No writable work directory for the incoming restart stream.
        set_workdir(empty / "nonexistent")
        with pytest.raises(xs.EngineError, match="install the restart data"):
            au.load(p)
        assert evidence(au) == before
        # Never pass an overflowing scratch name to XPPAUT.
        set_workdir(empty / ("x"*201))
        with pytest.raises(xs.EngineError, match="shorter work directory"):
            au.load(p)
        set_workdir(eng.workdir)
        d = au.continue_from(label, nmax=5, ds=.01)
        assert len(d) == 5
        mode = p.stat().st_mode
        try:
            p.chmod(stat.S_IREAD)
            with pytest.raises(xs.EngineError, match="(write|writing)"):
                au.save(p)
            assert p.read_bytes() == original
        finally:
            p.chmod(mode)
        au.save(p)
        assert p.read_bytes() != original
        assert au.load(p)[-1].label > label
        assert existing.read_bytes() == b"belongs to someone else"
        assert list(tmp_path.glob(".xpplab-*.tmp")) == [existing]
