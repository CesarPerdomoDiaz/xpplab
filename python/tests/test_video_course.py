"""Offline checks for the two companion pages and their browser exercises."""
from pathlib import Path
import re

import numpy as np

import xpplab as xs


DOCS = Path(__file__).resolve().parents[2] / "docs"
LEARN = DOCS / "learn"


def test_course_links_and_exercises_match_in_both_languages():
    pages = [LEARN / "video-course.md", LEARN / "es/curso-en-video.md"]
    texts = [p.read_text(encoding="utf-8") for p in pages]
    for page, text in zip(pages, texts):
        assert re.findall(r"\{#part-(\d)\}", text) == list("1234")
        assert re.findall(r"https://www.youtube.com/watch\?v=([\w-]+)", text) == [
            "NZEV180gMWU", "PW4pZIWf0oU", "4UH9TljcPI0", "cxIJp0ttWbE"]
        for link in re.findall(r"\]\((?!https:)([^)#?]+)", text):
            target = (page.parent / link).resolve()
            assert target.is_file()
            # A second language switch in the article would lose #part-N.
            # Only the page-level language control preserves the exercise.
            if target.suffix == ".md":
                assert target.is_relative_to(LEARN / "es") == (page.parent == LEARN / "es")
    for pattern in (r"\$\$(.*?)\$\$|\$([^\n$]+)\$", r"`(.+?)`", r"course-\w+\.ode"):
        assert re.findall(pattern, texts[0], re.S) == re.findall(pattern, texts[1], re.S)


def test_lorenz_separation_and_switching_endpoints():
    with xs.load(DOCS.parent / "examples/classics/lorenz.ode") as m:
        paths = [m.run(x=x, total=40, dt=.01) for x in (1., 1.00001)]
        assert all(not p.failure and p.t[2000] == 20 for p in paths)
        a, b = [p.to_numpy()[2000, 1:] for p in paths]
        assert .009 < np.linalg.norm(a-b) < .012

    with xs.load(LEARN / "files/course-switch.ode") as m:
        for inputs, expected in [({}, [0, -2*np.exp(-np.pi/40)]),
                                 (dict(k=4, x=0, y=-1.84893), [-4*np.exp(-np.pi/20), 0])]:
            path = m.run(**inputs)
            assert not path.failure and path.t[-1] == 1
            np.testing.assert_allclose([path["X"][-1], path["Y"][-1]], expected, atol=2e-6)


def test_cycle_upward_crossing_spacing():
    with xs.load(LEARN / "files/course-cycle.ode") as m:
        for x0, expected in [(0, [47.52, 60.89]), (2, [52.25, 65.62])]:
            run = m.run(x=x0)
            assert not run.failure and run.t[-1] == 72
            x = run["X"]
            times = run.t[1:][(x[:-1] <= 0) & (x[1:] > 0)]
            np.testing.assert_allclose(times[-2:], expected, atol=.01)
            np.testing.assert_allclose(np.diff(times), 13.37, atol=.01)
