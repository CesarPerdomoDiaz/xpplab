"""An agent must be able to check coverage independently of returned signs."""
from contextlib import closing
import csv
import json
from pathlib import Path

import numpy as np
import pytest

import xpplab as xs
from xpplab.mcp import Session, ToolError


ARGS = dict(instantaneous=[[0., 0.], [1., 0.]], lags=[1., 1000.],
            delayed=[[[-2., 0.], [0., 0.]], [[0., 0.], [0., -.0001]]],
            count=2, mesh=40)


def test_two_negative_roots_hide_two_positive_modes(tmp_path):
    with closing(Session(workdir=tmp_path)) as session:
        report = session.delay_spectrum(**ARGS)
        other = session.delay_spectrum(**ARGS)
    assert report["csv"] != other["csv"]
    json.dumps(report, allow_nan=False)
    assert report["returned"] == report["signs"]["negative"] == 2
    assert report["positive_candidates"] == 0
    assert report["coverage"]["status"] == "counted"
    assert report["coverage"]["positive_roots"] == 2
    assert "more_modes_than_candidates" in report["coverage"]["issues"]
    assert report["coverage"]["samples"] > 0
    env = {}
    exec(report["python"], env)
    actual = xs.delay_spectrum(**ARGS)
    assert env["coverage"] == actual.coverage
    np.testing.assert_array_equal(env["result"].roots, actual.roots)
    table = Path(report["csv"]).read_bytes()
    assert env["csv_text"].encode() == actual.to_csv().encode() == table
    for i, row in enumerate(csv.DictReader(table.decode().splitlines())):
        assert row["real_part_sign"] == report["preview"][i]["real_part_sign"] == "negative"
        assert float(row["real"]) == actual.roots[i].real
        assert float(row["imaginary"]) == actual.roots[i].imag
        assert float(row["sign_margin"]) == actual.sign_margin[i]
        assert int(row["positive_roots"]) == 2
        assert row["coverage_issues"].split() == report["coverage"]["issues"]


def test_axis_and_unmeasured_fields_are_explicit(tmp_path):
    with closing(Session(workdir=tmp_path)) as session:
        report = session.delay_spectrum([[0]], [1], [[[-np.pi/2]]], count=2, mesh=10)
        ordinary = session.delay_spectrum([[1, 0], [0, -1]], [], [], count=1)
    for result in (report, ordinary):
        json.dumps(result, allow_nan=False)
        assert result["coarse_mesh"] is None
        assert all(r["mesh_change"] is None for r in result["preview"])
        assert all(r["mesh_change"] == "" for r in
                   csv.DictReader(Path(result["csv"]).read_text().splitlines()))
        exec(result["python"], {})
    assert report["signs"]["uncertain"] == 2
    assert report["coverage"]["status"] == "axis_unresolved"
    assert report["coverage"]["positive_roots"] is None
    assert all(r["positive_roots"] == "" for r in
               csv.DictReader(Path(report["csv"]).read_text().splitlines()))
    assert ordinary["coverage"]["positive_roots"] == 1
    assert "fewer_roots_than_states" in ordinary["coverage"]["issues"]


@pytest.mark.parametrize("change", [
    {"instantaneous": [[1j]]}, {"instantaneous": [["value"]]},
    {"delayed": []}, {"lags": [-1, 1000.]}, {"lags": [np.inf, 1000.]},
    {"count": 0}, {"mesh": 9}, {"count": "1"}, {"lags": [None, None]},
])
def test_bad_inputs_write_no_partial_report(tmp_path, change):
    with closing(Session(workdir=tmp_path)) as session:
        with pytest.raises(ToolError):
            session.delay_spectrum(**{**ARGS, **change})
    assert not list(tmp_path.iterdir())
