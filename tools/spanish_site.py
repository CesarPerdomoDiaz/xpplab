"""Spanish edition of generated documentation. No translation service at build time."""
from copy import deepcopy
from html import escape, unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

from mkdocs.plugins import event_priority
from mkdocs.structure.files import File
from mkdocs.utils import get_relative_url

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from spanish_text import Article, localize, slots

ROOT = HERE / "spanish"
API = "learn/es/python/reference.md"
API_MARKER = re.compile(r"^::: (xpplab\.[\w.]+)\n(?:    [^\n]*\n)*", re.M)
NOTEBOOK = re.compile(r"(\x60[^\x60]*\x60|\*\*|^#+\s+|\$\$?[^$]+\$\$?)")
FRAGMENTS = {
    ("learn/neuroscience/", "where-does-each-population-stop-changing"): "donde-deja-de-cambiar-cada-poblacion",
    ("learn/phase/", "measure-the-threshold"): "mide-el-umbral",
}
RESOURCE = re.compile(r'(?P<prefix>\s(?:href|src)=")(?P<url>[^"]*)"')
NOTICE = ('<aside class="xl-translation" lang="es">Traducción asistida. '
          'Los comandos y los menús conservan sus nombres originales. '
          'Para ver el original, pulsa <strong>English</strong>.</aside>')


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def catalogue():
    result = {}
    for path in sorted(ROOT.glob("*.es.json")):
        for key, text in read(path).items():
            if key in result or not text.strip() or slots(key) != slots(text):
                raise ValueError(f"{path.name}: duplicate, empty or incompatible translation for {key}")
            result[key] = text
    return result


def notebook_text(text, lookup, routes):
    lines = []
    for line in text.splitlines(keepends=True):
        ending = line[len(line.rstrip("\r\n")):]
        parts = NOTEBOOK.split(line.rstrip("\r\n"))
        translated = localize([(not i % 2, escape(v) if not i % 2 else v)
                               for i, v in enumerate(parts) if v], lookup)
        # Exercise links in a downloaded notebook still open the Spanish lesson.
        def lesson(match):
            path = match[2]
            return match[1] + routes.get(path, path)
        translated = re.sub(r"(https://cesarperdomodiaz\.github\.io/xpplab/dev/)([a-zA-Z0-9_/-]+/)", lesson, translated)
        lines.append(unescape(translated) + ending)
    return "".join(lines)


def notebook(content, lookup, routes):
    book = json.loads(content)
    for cell in book["cells"]:
        if cell["cell_type"] == "markdown":
            text = notebook_text("".join(cell["source"]), lookup, routes)
            cell["source"] = text.splitlines(keepends=True)
    return json.dumps(book, ensure_ascii=False, indent=1) + "\n"


def on_files(files, config):
    pairs = config.extra["spanish"]["pages"]
    templates = read(ROOT / "sources.json")
    for source in templates:
        target = pairs[source][0]
        if files.get_file_from_path(target):
            raise ValueError(f"Remove {source} from spanish/sources.json before hand-authoring it")
        files.append(File.generated(config, target, content=""))
    return files


def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri == API:
        # Reuse the English signatures and examples. A second mkdocstrings
        # invocation would register every Python identifier twice.
        return API_MARKER.sub(r"<!-- api-object \1 -->\n", markdown)


def objects(content):
    """Top-level mkdocstrings objects can contain nested classes and methods."""
    depth = 0
    for tag in re.finditer(r"</?div\b[^>]*>", content):
        if tag[0].startswith("</"):
            if depth:
                depth -= 1
                if depth == 0:
                    part = content[start:tag.end()]
                    name = re.search(r'<h\d id="([^"]+)"', part)[1]
                    yield name, part
        elif depth:
            depth += 1
        elif 'class="doc doc-object ' in tag[0]:
            start = tag.start()
            depth = 1
    if depth:
        raise ValueError("Unclosed Python API object")


def resources(html, page, origin, routes, notebooks):
    """Resolve the current page first. Keep fragments, queries and model paths."""
    def link(match):
        address = unescape(match["url"])
        if not address or address.startswith(("#", "/", "?")):
            return match[0]
        parts = urlsplit(address)
        if parts.scheme or parts.netloc:
            dev = "https://cesarperdomodiaz.github.io/xpplab/dev/"
            if not address.startswith(dev) or address[len(dev):] not in routes:
                return match[0]
            href = dev + routes[address[len(dev):]]
        else:
            path = urljoin("/" + origin, parts.path).lstrip("/")
            # Technical reports sometimes compare the two editions explicitly.
            tag = html[html.rfind("<", 0, match.start()):html.index(">", match.end())]
            target = path if 'hreflang="en"' in tag else routes.get(path, path)
            book = notebooks.get(unquote(path))
            if book:
                target = quote(book)
            fragment = FRAGMENTS.get((path, parts.fragment), parts.fragment)
            href = urlunsplit(("", "", get_relative_url(target, page.url), parts.query, fragment))
        return match["prefix"] + escape(href) + '"'
    return RESOURCE.sub(link, html)


def downloads(content):
    # A bare HTML download attribute works too, but specifying the file name
    # avoids browser-dependent names when following localized routes.
    def named(m):
        tag = m[0]
        link = re.search(r' href="([^"]+\.(?:ode|py|ipynb))"', tag)
        if not link or ":" in link[1] or "download=" in tag:
            return tag
        clean = re.sub(r'\sdownload(?=\s|>)', "", tag)
        return clean[:-1] + ' download="' + escape(unquote(link[1].split("/")[-1])) + '">'
    return re.sub(r'<a\s[^>]*>', named, content)


def translated_toc(toc, content):
    headings = {}
    for h in re.finditer(r'<h[1-6]\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</h[1-6]>', content, re.S):
        body = re.sub(r'<a class="headerlink".*?</a>', "", h[2], flags=re.S)
        headings[h[1]] = " ".join(unescape(re.sub(r"<[^>]*>", "", body)).split())
    result = deepcopy(toc)

    def visit(items):
        for item in items:
            if not item.id.startswith("xpplab.") and headings.get(item.id):
                item.title = headings[item.id]
            visit(item.children)
    visit(result)
    return result


@event_priority(-100)  # Resolve mkdocstrings cross-references first.
def on_env(env, config, files):
    # The source pages and all hook-generated tabs, figures and API objects
    # are available now, before the theme renders pages and indexes search.
    pages = {f.src_uri: f.page for f in files.documentation_pages()}
    pairs = config.extra["spanish"]["pages"]
    routes = {pages[src].url: pages[dst].url for src, (dst, _) in pairs.items()}
    templates = set(read(ROOT / "sources.json"))
    translations = catalogue()
    missing = {}

    def lookup(source):
        if source not in translations:
            missing.setdefault(source, current)
        return translations.get(source, source)

    reviewed = read(HERE / "learner_notebooks_es.json")["notebooks"]
    books = {path: "learn/es/cuadernos/" + Path(path).name for path in reviewed}
    for file in list(files):
        current = file.src_uri
        if current.endswith(".ipynb") and current.startswith(("reference/", "gallery/")) and current not in books:
            dest = "learn/es/cuadernos/" + current
            data = notebook(file.content_string, lookup, routes)
            files.append(File.generated(config, dest, content=data.encode("utf-8")))
            books[current] = dest

    for source, (target, title) in pairs.items():
        current = source
        original, page = pages[source], pages[target]
        original.content = downloads(original.content)
        if source in templates or target == API:
            content = Article(original.content, lookup).render()
            if source.startswith("reference/") and source != "reference/reference.md":
                # A command can also be a glossary term (e.g. nullclines).
                # The command heading is always the literal spelling to type.
                content = re.sub(r'(<h1\b[^>]*>).*?(?=<a class="headerlink"|</h1>)',
                                 lambda m: m[1] + escape(title), content, count=1, flags=re.S)
            content = content.replace('title="Permanent link"', 'title="Enlace permanente"')
            content = resources(content, page, original.url, routes, books)
            if target == API:
                docs = dict(objects(content))
                content = re.sub(r"<!-- api-object ([\w.]+) -->", lambda m: docs.pop(m[1]), page.content)
                if docs:
                    raise ValueError(f"Missing Spanish API sections {list(docs)}")
            else:
                # The English edit action would point translators to a command
                # help file. Send them to the Spanish catalogue instead.
                page.edit_url = config.repo_url + "/tree/main/tools/spanish"
                if original.edit_url:
                    content = content.replace('href="' + original.edit_url + '"',
                                              'href="' + page.edit_url + '"')
            page.content = NOTICE + content
            page.toc = translated_toc(original.toc, page.content)
            page.present_anchor_ids = set(original.present_anchor_ids or ())
        page.content = downloads(resources(page.content, page, page.url, routes, books))
        if not source.startswith(("learn/", "lab/")) or source in (
            "learn/course.md", "learn/discover.md", "learn/research.md",
            "learn/projects.md", "learn/methods.md"
        ):
            english_ids = set(original.present_anchor_ids or ())
            spanish_ids = set(page.present_anchor_ids or ())
            for here, other in ((original, page), (page, original)):
                here.shared_anchors = bool(english_ids & spanish_ids)
                here.unpaired_ids = sorted((here.present_anchor_ids or set()) - (other.present_anchor_ids or set()))
    if missing:
        report = HERE.parent / "build/translate/missing.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(missing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise ValueError(f"Missing {len(missing)} Spanish translations. See {report}. "
                         f"First entries: {list(missing.items())[:3]}")
    return env
