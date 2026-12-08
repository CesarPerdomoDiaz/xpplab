"""Verify ownership and failure semantics through the installed foreign interface."""
import ctypes
import json
import threading

from xpplab._rust_native import load_library


def main():
    lib = load_library()
    source = b"par k=2\nx'=k\n@ dt=.01,total=1\ndone"
    model = lib.xpr_model(source, len(source))
    left, right = lib.xpr_prepare(model), lib.xpr_prepare(model)
    assert left and right and left != right
    assert lib.xpr_prepare(left) == 0
    twin = lib.xpr_retain_model(model)
    assert twin and twin != model and lib.xpr_retain_model(left) == 0
    assert lib.xpr_release(model) == 1 and lib.xpr_release(model) == 0
    assert lib.xpr_status(twin) == 0 and lib.xpr_release(twin) == 1
    assert lib.xpr_retain_model(twin) == 0
    assert lib.xpr_prepare(model) == 0 and lib.xpr_status(model) == -2
    assert lib.xpr_cancel(left) == 1 and lib.xpr_call(left, 2, None, 0) == 1
    n = lib.xpr_copy(left, 0, None, 0)
    message = ctypes.create_string_buffer(n)
    assert lib.xpr_copy(left, 0, message, n) == n
    assert json.loads(message.raw)["status"] == "cancelled"
    assert lib.xpr_call(right, 1, None, 0) == 0
    sentinel = ctypes.c_double(-123.)
    assert lib.xpr_copy(right, 1, ctypes.byref(sentinel), 7) == 8 and sentinel.value == -123.
    assert lib.xpr_copy(right, 1, ctypes.byref(sentinel), 8) == 8 and sentinel.value == 2.
    assert lib.xpr_call(right, 1, None, 0) == -2 and lib.xpr_cancel(right) == 0
    assert lib.xpr_release(left) == 1 and lib.xpr_release(right) == 1
    assert lib.xpr_copy(right, 1, ctypes.byref(sentinel), 8) == -1 and sentinel.value == 2.
    bad = lib.xpr_model(None, 1)
    assert lib.xpr_status(bad) == -1 and lib.xpr_prepare(bad) == 0
    assert lib.xpr_release(bad) == 1
    for source, arg in [(b"x'=1\ndone", b"--atol\x00-1"),
                        (b"x(t+1)=x+1\n@ meth=discrete\ndone", b"--dt\x002")]:
        h = lib.xpr_model(source, len(source))
        assert lib.xpr_status(h) == 0
        ticket = lib.xpr_prepare(h)
        assert lib.xpr_call(ticket, 2, arg, len(arg)) == -1
        assert lib.xpr_release(ticket) and lib.xpr_release(h)
    source = b"x'=1\ndone"
    malformed = b"coeff.ode\x00par k=3"
    bad = lib.xpr_model_resources(source, len(source), 1, malformed, len(malformed))
    assert lib.xpr_status(bad) == -1 and lib.xpr_release(bad) == 1

    # A refused allocation cannot commit an editor action without an owned result.
    from xpplab import SourceDocument
    with SourceDocument("x'=0\ndone") as doc:
        edit=doc._lib.xpr_edit
        handles=[edit(doc._id,0,b"snapshot",8) for _ in range(32)]
        assert all(handles)
        command=b"expression\0x\x001"
        assert edit(doc._id,0,command,len(command))==0
        assert doc._lib.xpr_release(handles.pop())
        assert doc.snapshot()==b"x'=0\ndone"
        for h in handles:
            assert doc._lib.xpr_release(h)
        doc.expression("x","1")
        assert doc.revision==1

    # Both legal orderings of a call racing with release must be safe.
    for _ in range(32):
        model = lib.xpr_model(source, len(source))
        ticket = lib.xpr_prepare(model)
        barrier = threading.Barrier(2)
        statuses = []

        def integrate():
            barrier.wait()
            statuses.append(lib.xpr_call(ticket, 2, None, 0))

        thread = threading.Thread(target=integrate)
        thread.start()
        barrier.wait()
        assert lib.xpr_release(model) == 1 and lib.xpr_release(ticket) == 1
        thread.join(timeout=10)
        assert not thread.is_alive() and statuses[0] in (-2, 0)
        assert lib.xpr_status(ticket) == -2
    print("ABI 1 verified through ctypes, including 32 concurrent release trials")


if __name__ == "__main__":
    main()
