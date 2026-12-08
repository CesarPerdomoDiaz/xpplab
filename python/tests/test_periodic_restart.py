"""Persist, reopen and extend an oriented native branch across a fold."""
import copy
import os

import pytest
import xpplab as xs


SOURCE = "par a=-.2\ns=x*x+y*y\ng=a+s-s*s\nx'=g*x-y\ny'=x+g*y\ndone"


@pytest.mark.parametrize("transport,variable", [("native","XPPLAB_RUST_LIBRARY"), ("cli","XPPLAB_RUST_CLI")])
def test_saved_periodic_branch_resumes_exactly(tmp_path, transport, variable):
    if not os.environ.get(variable):
        pytest.skip(f"requires {variable}")
    seed = {"x":((1+.2**.5)/2)**.5, "y":0}
    path=tmp_path/"branch.json"
    with xs.Model.from_text(SOURCE, backend="rust", transport=transport) as m:
        whole=m.periodic_branch("a",6.28,-.02,18,at=seed,grid=128,tol=1e-10)
        before=m.periodic_branch("a",6.28,-.02,6,at=seed,grid=128,tol=1e-10)
        envelope=m.periodic_session(before,path=path)
    with xs.Model.from_text(SOURCE, backend="rust", transport=transport) as reopened:
        rest=reopened.resume_periodic_session(path,12)
        assert rest["termination"]=="completed"
        assert rest["points"]==whole["points"]
        assert rest["fold_brackets"]==whole["fold_brackets"] and whole["fold_brackets"]
        assert [x["kind"] for x in rest["special_points"]]==[x["kind"] for x in whole["special_points"]]
        tampered=copy.deepcopy(envelope)
        tampered["branch"]["points"][-1]["period"]+=0.1
        with pytest.raises(ValueError,match="checksum"):
            reopened.resume_periodic_session(tampered,4)
        reopened.set(a=-.19)
        with pytest.raises(ValueError,match="changed"):
            reopened.resume_periodic_session(path,4)
