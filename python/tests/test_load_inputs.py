"""A failed C parse must release the source, including nested inputs."""
import os
from pathlib import Path

import pytest

import xpplab as xs


def assert_released(path):
    # A rename catches Windows sharing violations. POSIX permits renames of
    # open files, so also inspect the descriptors owned by this process.
    if os.name == "posix":
        expected = path.stat()
        proc = Path("/proc/self/fd")
        handles = ([int(name) for name in os.listdir(proc) if name.isdecimal()]
                   if proc.is_dir() else range(3, 1024))
        for fd in handles:
            try:
                info = os.fstat(fd)
            except OSError:
                continue
            assert not os.path.samestat(info, expected), (path, fd)
    moved = path.with_suffix(".closed")
    path.rename(moved)
    moved.rename(path)


def test_failed_loads_release_the_draft_and_open_inputs(tmp_path):
    draft, include = tmp_path / "draft.ode", tmp_path / "rates.inc"
    draft.write_bytes(b"# model\n#include rates.inc\nx'=rate*x\ninit x=1\ndone\n")
    include.write_bytes(b"par rate=-1\n#done\n")
    with xs.load(draft) as m:
        assert m.get("rate") == -1
        assert_released(draft)
        assert_released(include)
        for _ in range(6):
            draft.write_bytes(b"# model\n#include rates.inc\nx'=typo*x\ninit x=1\ndone\n")
            with pytest.raises(xs.EngineError) as failed:
                xs.load(draft)
            assert "TYPO" in failed.value.log.upper()
            assert_released(include)
            assert_released(draft)
        # A later load failure in another private engine must leave this
        # model usable and independent of the now-invalid source.
        assert m.run(total=1, dt=.01)["X"][-1] == pytest.approx(.36787944117, abs=1e-7)
    draft.unlink()
    include.unlink()
