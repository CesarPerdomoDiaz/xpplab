"""The catalogue is local. These tests never contact a video service."""
from pathlib import Path
import importlib.util
import json

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("video_library", ROOT / "tools/video_library.py")
library = importlib.util.module_from_spec(spec)
spec.loader.exec_module(library)
PAIRS = {"lab/index.md": ["learn/es/laboratorio.md", "Laboratorio de simulación"],
         "lab/parameter-maps.md": ["learn/es/mapas-de-parametros.md", "Mapas de parámetros"],
         "learn/hoop.md": ["learn/es/aro.md", "Cuenta en un aro giratorio"],
         "learn/neuroscience.md": ["learn/es/neurociencia.md", "Neurociencia"],
         "learn/lorenz.md": ["learn/es/lorenz.md", "Lorenz"],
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
                         s["notebook"], s["lab"].partition("?")[0],
                         PAIRS[s["lab"].partition("?")[0]][0])}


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
    lab = "learn/es/laboratorio.md" if es else "lab/index.md"
    assert lab + "?lesson=lorenz" in page
    assert lab + "?lesson=budworm" in page
    labels = (["Guía", "Laboratorio", "Modelo .ode", "Cuaderno"] if es else
              ["Guide", "Open lab", "Model .ode", "Notebook"])
    for study in data["studies"].values():
        for label in labels:
            assert page.count(f'aria-label="{label} · {study["titles"][es]}"') == 1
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


def test_reject_untranslated_or_missing_lab(data):
    with pytest.raises(ValueError, match="pair the lab"):
        library.validate(data, {k: v for k, v in PAIRS.items() if k != "lab/index.md"}, routes(data))
    with pytest.raises(ValueError, match="learn/es/laboratorio.md"):
        library.validate(data, PAIRS, routes(data) - {"learn/es/laboratorio.md"})


def test_reject_broken_download(data):
    with pytest.raises(ValueError, match="lorenz.ipynb"):
        library.validate(data, PAIRS, routes(data) - {"gallery/notebooks/lorenz.ipynb"})


def test_generated_gallery_points_to_localized_studies_and_recordings(data):
    data["videos"] = [fixture_video(), dict(fixture_video("es"), id="TEST_ONLY_2")]
    links = library.gallery_links(data, "lorenz.ode", lambda s: "../" + s)
    assert 'href="../learn/lorenz.md"' in links and "&lt;test&gt;" in links
    assert "TEST_ONLY_2" not in links and "youtube.com" not in links
    assert library.gallery_links(data, "other.ode", str) == ""
    for es in [False, True]:
        page = library.render(data, PAIRS, library.LIBRARY[es], str)
        assert 'id="study-lorenz"' in page and 'download="lorenz.ipynb"' in page
        assert 'download="lorenz.ode"' in page
        if not es:
            for anchor in ("study-lorenz", "video-TEST_ONLY_1"):
                assert f'#{anchor}"' in links and f'id="{anchor}"' in page


def test_partial_coverage_keeps_unfilmed_study_downloads(data):
    data["studies"]["budworm"]["tutorial"] = "learn/lorenz.md"
    data["videos"] = [fixture_video()]
    page = library.render(data, PAIRS, "learn/lorenz.md", str)
    for study in data["studies"]:
        assert page.count(f'download="{study}.ode"') == 1
    data["studies"]['bad" key'] = data["studies"]["lorenz"]
    with pytest.raises(ValueError, match="study key"):
        library.validate(data, PAIRS, routes(data))


def test_verified_course_has_unambiguous_translations_and_fallbacks():
    data = json.loads(library.CATALOGUE.read_text("utf-8"))
    course = {v["part"]: v for v in data["videos"] if "part" in v}
    assert [course[i]["id"] for i in range(1, 5)] == [
        "NZEV180gMWU", "PW4pZIWf0oU", "4UH9TljcPI0", "cxIJp0ttWbE"]
    # Reordering the source by topic cannot change the teaching sequence.
    data["videos"].reverse()
    for es in [False, True]:
        page = library.render(data, PAIRS, library.LIBRARY[es], str)
        assert "<iframe" not in page and "youtube-nocookie" not in page
        assert data["channel"] in page
        last = -1
        for part, video in sorted(course.items()):
            identifier = video["id"]
            start = page.index(f'id="video-{identifier}"')
            assert start > last
            last = start
            assert page.count(f'id="video-{identifier}"') == 1
            card = page[start:page.index("</section>", start)]
            assert f'data-youtube="{identifier}" data-paired' in card
            assert f'href="https://www.youtube.com/watch?v={identifier}"' in card
            assert f'href="{library.COURSE[es]}#part-{part}"' in card
            assert "button" in card and "hidden" in card
            assert ("Audio en inglés" if es else "English audio") in card
            assert (("automáticos" if es else "automatic") in card) == (video["captions"] == "auto-en")
            content = video["es"] if es else video
            assert library.escape(content["title"]) in card
            assert library.escape(content["description"]) in card


@pytest.mark.parametrize("invalid", [
    {"part": 0}, {"part": True}, {"part": 1}, {"es": {"title": "Sin texto"}},
    {"duration": "12:82"}, {"language": "es"}, {"captions": "unverified"},
])
def test_course_requires_unique_parts_language_and_matching_resources(data, invalid):
    sample = dict(fixture_video(), part=1, duration="12:37", captions="auto-en",
                  es=dict(title="Título", description="Práctica"))
    data["videos"] = [sample, dict(sample, id="TEST_ONLY_2", part=2)]
    pairs = {**PAIRS, library.COURSE[0]: [library.COURSE[1], "Curso en vídeo"]}
    with pytest.raises(ValueError, match="missing paired course"):
        library.validate(data, pairs, routes(data))
    paths = routes(data) | set(library.COURSE)
    library.validate(data, pairs, paths)
    data["videos"][1].update(invalid)
    with pytest.raises(ValueError):
        library.validate(data, pairs, paths)
