"""Audit the built bilingual HTML, including the versioned Pages path."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://cesarperdomodiaz.github.io/xpplab/dev/"
HTML_LINK = re.compile(r'<(?:a|img|script|link)\b[^>]*?\s(?:href|src)="([^"]+)"[^>]*>')
IDENTIFIER = re.compile(r'\bid="([^"]+)"')
PROTECTED = re.compile(
    r'<pre\b.*?</pre>|<code\b.*?</code>|<(?:span|div) class="arithmatex">.*?</(?:span|div)>', re.S
)


def check_rendered_examples(name, article, errors):
    """Compare with the model text too. Both translations can lose the same operator."""
    def plain(fragment):
        return html.unescape(re.sub(r"<[^>]+>", "", fragment))

    route = name.removeprefix("learn/es/")
    if route == "python/reference/":
        blocks = [plain(p) for p in re.findall(r"<pre\b.*?</pre>", article, re.S)]
        for method in ("asymptotic_phase", "isochrons", "phase_model"):
            if not any("orbit = m.run()" in code and f"m.{method}(" in code and "x'=x*(1-x^2-y^2)-y" in code
                       and "y'=y*(1-x^2-y^2)+x" in code for code in blocks):
                errors.append(f"{name}: damaged phase example for {method}")
    elif route == "gallery/":
        text = plain(article)
        for literal in ("r*(1-u/k)-u/(1+u^2)", "2*u^3/(1+u^2)^2",
                        "(12*a-1, -8*a)", "(8*b, -1-4*b/3)"):
            if literal not in text:
                errors.append(f"{name}: missing gallery expression {literal}")
    elif route == "design/compiled-engine/" and "<platform>" not in plain(article):
        errors.append(f"{name}: the platform placeholder became an HTML tag")
    elif route == "development/scientific-validation/":
        # A wrapped line starting "28." previously became a list instead of a count.
        rows = re.findall(r"<li\b[^>]*>(.*?)</li>", article, re.S)
        if not any(re.findall(r"\b\d+\b", plain(row))[:4] == ["81", "16", "20", "28"] for row in rows):
            errors.append(f"{name}: incomplete 81-start basin comparison")


def check(site):
    sources = json.loads((ROOT / "tools/spanish/sources.json").read_text(encoding="utf-8"))
    documents = {}
    errors = []
    for path in site.rglob("index.html"):
        name = path.relative_to(site).as_posix().removesuffix("index.html")
        content = path.read_text(encoding="utf-8")
        selector = re.search(r'<nav class="xl-language".*?</nav>', content, re.S)
        if selector is None:
            errors.append(f"{name}: no language selector")
            continue
        counterpart = re.search(r'hreflang="(en|es)"[^>]*href="([^"]+)"', selector[0])
        if not counterpart:
            errors.append(f"{name}: no translation")
            continue
        lang = "es" if name.startswith("learn/es/") else "en"
        address = urljoin(BASE + name, counterpart[2])
        if not address.startswith(BASE) or counterpart[1] == lang or f'<html lang="{lang}"' not in content:
            errors.append(f"{name}: incorrect language selector")
        article = content.split('<article class="md-content__inner md-typeset">', 1)[1].split('</article>', 1)[0]
        documents[name] = (address.removeprefix(BASE), set(IDENTIFIER.findall(content)), article)
        check_rendered_examples(name, article, errors)

    protected = {src.removesuffix(".md").removesuffix("/index") + "/" for src in sources}
    protected.add("python/reference/")
    if not documents or not protected.issubset(documents):
        errors.append(f"Missing bilingual pages: {sorted(protected.difference(documents))}")
    counts = Counter()
    for name, (target, ids, article) in documents.items():
        if target not in documents or documents[target][0] != name:
            errors.append(f"{name}: broken round trip to {target}")
            continue
        if name in protected:
            other = documents[target][2]
            left, right = PROTECTED.findall(article), PROTECTED.findall(other)
            if left != right:
                errors.append(f"{name}: code or mathematics differs in {target} ({len(left)}, {len(right)})")
            if name.startswith("reference/") and name != "reference/reference/":
                def command(body):
                    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
                    return html.unescape(re.sub(r"<[^>]*>", "", title[1]))
                if command(article) != command(other):
                    errors.append(f"{name}: command spelling differs in {target}")
            counts["protected"] += len(left)
        if not name.startswith("learn/es/"):
            continue
        for match in HTML_LINK.finditer(article):
            href = html.unescape(match[1])
            absolute = urljoin(BASE + name, href)
            # The deployment assembles the separate Rust experiment after
            # MkDocs builds the manuals. Its live test runs in docs.yml.
            if absolute == BASE + "rust-lab/":
                continue
            if not absolute.startswith(BASE):
                continue
            url = urlsplit(absolute[len(BASE):])
            dest = unquote(url.path)
            if dest.endswith(".ipynb") and not dest.startswith("learn/es/cuadernos/"):
                errors.append(f"{name} links to an English notebook at {href}")
            if dest in documents:
                if not dest.startswith("learn/es/") and 'hreflang="en"' not in match[0]:
                    errors.append(f"{name} links to the English article {href}")
                if url.fragment and unquote(url.fragment) not in documents[dest][1]:
                    errors.append(f"{name} links to a missing heading at {href}")
                counts["links"] += 1
            elif not (site / dest).is_file():
                errors.append(f"{name} links to a missing asset at {href}")
            else:
                counts["assets"] += 1

    directory = site / "learn/es/cuadernos"
    for original in site.rglob("*.ipynb"):
        if directory in original.parents:
            continue
        source = original.relative_to(site)
        localized = directory / source
        if not localized.exists():
            localized = directory / original.name
        if not localized.is_file():
            errors.append(f"{source}: missing Spanish notebook")
            continue
        en, es = (json.loads(p.read_bytes()) for p in (original, localized))
        for before, after in zip(en["cells"], es["cells"], strict=True):
            if before["cell_type"] == "markdown":
                for link in re.findall(re.escape(BASE) + r"([a-zA-Z0-9_/-]+/)", "".join(after["source"])):
                    if link in documents and not link.startswith("learn/es/"):
                        errors.append(f"{source}: notebook links to English page {link}")
                before["source"] = after["source"]
            elif before["cell_type"] == "code":
                counts["code_cells"] += 1
        if en != es:
            errors.append(f"{source}: translated notebook changes more than instructions")
        counts["notebooks"] += 1

    print(len(documents), "pages", dict(counts))
    if errors:
        print("\n".join(errors))
        raise SystemExit(f"{len(errors)} bilingual documentation errors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    check(parser.parse_args().site)
