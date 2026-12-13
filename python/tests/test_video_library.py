"""The catalogue is local. These tests never contact a video service."""
from pathlib import Path
import importlib.util
import json

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("video_library", ROOT / "tools/video_library.py")
library = importlib.util.module_from_spec(spec)
spec.loader.exec_module(library)
PAIRS = {"learn/lorenz.md": ["learn/es/lorenz.md", "Lorenz"],
         "learn/ecology.md": ["learn/es/ecologia.md", "Ecología"]}


@pytest.fixture
def data():
    source = json.loads(library.CATALOGUE.read_text("utf-8"))
    source["studies"] = {name: source["studies"][name] for name in ("lorenz", "budworm")}
    # Synthetic metadata stays in this isolated test, never in the published site.
    source["videos"] = []
    return source


def fixture_video(language="en"):
    return dict(id="TEST_ONLY_1", language=language, category="chaos",
                title="<test>", description="a & b", studies=["lorenz"])


def routes(data):
    return {path for s in data["studies"].values()
            for path in (s["tutorial"], PAIRS[s["tutorial"]][0], s["model"],
                         s["notebook"], s["lab"].partition("?")[0])}


@pytest.mark.parametrize("es", [False, True])
def test_video_resources_work_before_publication(data, es):
    library.validate(data, PAIRS, routes(data))
    render = lambda page: library.render(data, PAIRS, page, lambda s: s)
    page = render(library.LIBRARY[es])
    assert len(data["topics"]) >= 11
    assert "sub_confirmation=1" in page and "data-youtube" not in page
    assert "youtube-nocookie" not in page and "<iframe" not in page
    assert ("learn/es/lorenz.md" if es else "learn/lorenz.md") in page
    assert "gallery/models/lorenz.ode" in page and "gallery/notebooks/lorenz.ipynb" in page
    assert "lab/index.md?lesson=lorenz" in page
    assert data["channel"] in render(library.HOME[es])
    assert library.LIBRARY[es] in render(PAIRS["learn/lorenz.md"][0] if es else "learn/lorenz.md")


def test_only_matching_audio_is_shown_and_metadata_is_escaped(data):
    data["videos"] = [fixture_video(), dict(fixture_video("es"), id="TEST_ONLY_2")]
    library.validate(data, PAIRS, routes(data))
    for es in [False, True]:
        for page in [library.LIBRARY[es], "learn/es/lorenz.md" if es else "learn/lorenz.md"]:
            html = library.render(data, PAIRS, page, lambda s: s)
            assert ("TEST_ONLY_2" if es else "TEST_ONLY_1") in html
            assert ("TEST_ONLY_1" if es else "TEST_ONLY_2") not in html
            assert "&lt;test&gt;" in html and "a &amp; b" in html
            assert "<iframe" not in html and "watch?v=" in html
    assert "TEST_ONLY" not in library.render(data, PAIRS, "learn/ecology.md", lambda s: s)


@pytest.mark.parametrize("invalid", [dict(id="url/invalid"), dict(language="xx"), dict(title=" "),
                                     dict(studies=["missing"]), dict(category="absent"), {}])
def test_reject_broken_entries(data, invalid):
    data["videos"] = [fixture_video(), dict(fixture_video(), id="TEST_ONLY_2")]
    data["videos"][1].update(invalid or {"id": data["videos"][0]["id"]})
    with pytest.raises(ValueError):
        library.validate(data, PAIRS, routes(data))


def test_reject_broken_download(data):
    with pytest.raises(ValueError, match="lorenz.ipynb"):
        library.validate(data, PAIRS, routes(data) - {"gallery/notebooks/lorenz.ipynb"})
