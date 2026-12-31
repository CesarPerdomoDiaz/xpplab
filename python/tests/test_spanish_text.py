"""The offline manual must keep mathematical expressions and runnable examples intact."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("spanish_text", ROOT / "tools/spanish_text.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_article_localizes_prose_and_not_the_example():
    source = (
        '<h2 id="fold">Fold <a class="headerlink" href="#fold">¶</a></h2>'
        '<p>Run <a href="../lab/?lesson=fish">the <strong>model</strong></a>'
        ' at <span class="arithmatex">\\(x=0.25\\)</span>.</p>'
        '<img src="model.svg" alt="Fish &amp; lake" title="Plot">'
        '<pre><code>print("Run")\n# Fish &amp; lake\n</code></pre>'
    )
    translations = {
        "Fold [0]": "Pliegue [0]",
        "model": "modelo",
        "the [0]": "el [0]",
        "Run [0] at [1].": "Ejecuta [0] en [1].",
        "Fish & lake": "Peces y lago",
        "Plot": 'Gráfica "A"',
    }
    result = module.Article(source, translations.__getitem__).render()
    assert result == (
        '<h2 id="fold">Pliegue <a class="headerlink" href="#fold">¶</a></h2>'
        '<p>Ejecuta <a href="../lab/?lesson=fish">el <strong>modelo</strong></a>'
        ' en <span class="arithmatex">\\(x=0.25\\)</span>.</p>'
        '<img src="model.svg" alt="Peces y lago" title="Gráfica &quot;A&quot;">'
        '<pre><code>print("Run")\n# Fish &amp; lake\n</code></pre>'
    )


@pytest.mark.parametrize("target", ["Falta [0]", "[1] antes de [0]", "[0] [0]", "[0] [1] [2]"])
def test_preserve_number_and_order_of_protected_literals(target):
    with pytest.raises(ValueError, match="literal slots"):
        module.Article("<p>Compare 0.3 with <code>dt</code></p>", lambda _: target).render()


def test_glossary_term_with_single_letter_article_keeps_mathematical_a():
    source = ('<strong>A <abbr title="Oscillation">Hopf point</abbr></strong>'
              '<p>A 2</p><p>A <code>x</code></p>')
    translations = {"A [0]": "Un [0]", "[0] point": "punto de [0]", "Oscillation": "Oscilación"}
    assert module.Article(source, translations.__getitem__).render() == (
        '<strong>Un <abbr title="Oscilación">punto de Hopf</abbr></strong>'
        '<p>A 2</p><p>A <code>x</code></p>'
    )


def test_catalogue_cannot_inject_markup():
    source = '<p>Open <code>fish.ode</code></p>'
    result = module.Article(source, lambda _: '<script>x</script> [0]').render()
    assert result == '<p>&lt;script&gt;x&lt;/script&gt; <code>fish.ode</code></p>'


def test_catalogues_have_unique_translations_and_preserve_slots():
    seen = set()

    def check(pairs):
        for key, value in pairs:
            assert key not in seen, key
            assert value.strip(), key
            assert module.slots(key) == module.slots(value), key
            seen.add(key)

    for catalogue in sorted((ROOT / "tools/spanish").glob("*.es.json")):
        json.loads(catalogue.read_bytes(), object_pairs_hook=check)
    assert "Download [0]" in seen
