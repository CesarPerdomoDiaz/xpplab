"""MkDocs hooks: make the in-app manual pages read well on the web.

The desktop app's manual uses two special link targets:
    [Open the model](example:lecar.ode)   opens an example in the app
    [Run it](cmd:run)                      runs a command in the app
On the website the first becomes a link to the model file on GitHub, and
the second becomes the command shown as code.

Each page also ends with a link that opens a feedback issue about it, and
the reference pages rank first in a search. Both are added here, not in
the pages, which the app's Help window shows as they are.
"""

import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlencode

REPO = "https://github.com/CesarPerdomoDiaz/xpplab/blob/main/engine/xppaut/ode/"
ISSUES = "https://github.com/CesarPerdomoDiaz/xpplab/issues/new"


def on_config(config):
    manifest = Path(__file__).with_name("docs_versions.json")
    config.extra["docs_releases"] = [version for version, _ in json.loads(manifest.read_text(encoding="utf-8"))]
    spanish = config.extra["spanish"]

    def translated(items):
        result = []
        for item in items:
            (label, target), = item.items()
            if isinstance(target, list):
                children = translated(target)
                if children:
                    result.append({spanish["sections"][label]: children})
            elif target in spanish["pages"]:
                path, title = spanish["pages"][target]
                result.append({title: path})
        return result

    # Let MkDocs build real Page objects and validate every tracked path.
    config.nav = [*config.nav, {"Español": translated(config.nav)}]
    return config


def on_nav(nav, config, files):
    """Split before rendering any templates, including the 404 page."""
    from mkdocs.structure.nav import Navigation

    pages = {p.file.src_uri: p for p in nav.pages}
    pairs = config.extra["spanish"]["pages"]
    reverse = {path: source for source, (path, _) in pairs.items()}
    sources = {f.src_uri for f in files.documentation_pages() if f.src_uri.startswith("learn/es/")}
    if len(reverse) != len(pairs) or set(reverse) != sources:
        raise ValueError("Each Spanish page needs exactly one English counterpart")
    for source, (path, _) in pairs.items():
        pages[source].translation = pages[path]
        pages[path].translation = pages[source]

    # The synthetic parent groups pages for MkDocs only. Remove it from
    # breadcrumbs, active tabs and both ends of the previous/next chain.
    items = nav.items[-1].children
    for item in items:
        item.parent = None
    english = Navigation(nav.items[:-1], [p for p in nav.pages if p.file.src_uri not in reverse])
    spanish = Navigation(items, [p for p in nav.pages if p.file.src_uri in reverse])
    spanish.homepage = pages["index.md"].translation
    english.pages[-1].next_page = spanish.pages[0].previous_page = None
    english.spanish = spanish
    return english


def on_page_context(context, page, config, nav):
    """Localize the Material UI without changing the next page's settings."""
    es = page.file.src_uri.startswith("learn/es/")
    context["locale"] = "es" if es else "en"
    context["translation"] = getattr(page, "translation", None)
    context["spanish_index"] = nav.spanish.homepage.url
    if es:
        context["nav"] = nav.spanish
        modes = {"Dark mode": "Modo oscuro", "Light mode": "Modo claro"}
        palette = []
        for entry in config["theme"]["palette"]:
            toggle = entry["toggle"]
            localized = dict(toggle, name=modes.get(toggle["name"], toggle["name"]))
            palette.append(dict(entry, toggle=localized))
        theme = dict(config["theme"], language="es", palette=palette)
        context["config"] = dict(config, theme=theme, site_description=(
            "El motor de XPPAUT con una interfaz moderna y un paquete de Python"))
    return context


def on_post_build(config):
    """Ship the source-reviewed index alongside the manual, including offline builds."""
    source = Path(__file__).resolve().parents[1] / "examples/toolboxes/index.json"
    target = Path(config.site_dir) / "toolboxes/index.json"
    target.parent.mkdir(exist_ok=True)
    shutil.copyfile(source, target)
    build_search_workers(Path(config.site_dir))


def build_search_workers(site):
    """Keep the original Material index and worker intact for other consumers.

    Material sends a structured clone of the index in its setup message.
    Scope that copy before indexing, so counts, suggestions and keyboard
    results use the same documents. Preserve the worker's hashed suffix
    and path relative to the language plugins.
    """
    directory = site / "assets/javascripts/workers"
    prelude = Path(__file__).with_name("search-scope.js").read_text(encoding="utf-8")
    for worker in directory.glob("search.*js"):
        source = worker.read_bytes()
        for language in ("en", "es"):
            target = worker.with_name(worker.name.replace("search.", f"search-{language}.", 1))
            setup = prelude.replace("__XPPLAB_LOCALE__", language)
            target.write_bytes(setup.encode("utf-8") + b"\n" + source)

_example = re.compile(r"\[([^\]]+)\]\(example:([^)]+)\)")
_command = re.compile(r"\[([^\]]+)\]\(cmd:([^)]+)\)")


def feedback_link(page, config):
    """The address of a feedback issue about this page, its title and the
    page's address filled in (the feedback form's field is `feedback`)."""
    title = page.title or page.file.src_uri
    url = config.get("site_url", "") + page.url
    query = urlencode({"template": "feedback.yml", "title": f"Docs: {title}",
                       "feedback": f"About {url}\n\n"})
    return f"{ISSUES}?{query}"


def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri == "versions.md":
        versions = config.extra["docs_releases"]
        base = config["site_url"]
        links = [f"- [Latest stable ({versions[0]})]({base}stable/)",
                 f"- [Development]({base}dev/)"]
        links.extend(f"- [{version}]({base}{version}/) · [Release notes]({config['repo_url']}/releases/tag/v{version})"
                     for version in versions)
        markdown = markdown.replace("<!-- documentation versions -->", "\n".join(links))
    # A search for a command finds its reference page first (#125). Set
    # here, not in the page's front matter, which the app's Help window
    # would show as text.
    if page.file.src_uri.startswith("reference/"):
        page.meta.setdefault("search", {}).setdefault("boost", 2)
    markdown = _example.sub(lambda m: f"[{m.group(1)}]({REPO}{m.group(2)})",
                            markdown)
    markdown = _command.sub(lambda m: f"{m.group(1)} (`{m.group(2)}`)",
                            markdown)
    if page.file.src_uri in {"gallery/index.md", "gallery/xppaut.md"}:
        # Both pages are generated. Link the edit action to their tracked source.
        page.edit_url = f"{config.repo_url}/edit/main/tools/make_gallery.py"
    spanish = page.file.src_uri.startswith("learn/es/")
    if page.file.src_uri == "learn/es/neurociencia.md":
        # Native Help embeds the lesson verbatim. The website also offers
        # the same downloadable studies as the English lesson.
        downloads = []
        for key, title in (("leak", "Membrana pasiva"), ("theta", "Neurona theta"),
                           ("fhn", "FitzHugh y Nagumo")):
            downloads.append(f'- {title} · [Modelo {key}.ode](../worked/{key}/{key}.ode)'
                             f'{{ download="{key}.ode" }} · [Cuaderno {key}](cuadernos/{key}.ipynb)'
                             f'{{ download="{key}.ipynb" }}')
        markdown = "\n\n".join(('<div lang="es" markdown>', markdown.rstrip(),
                                "## Modelos y cuadernos",
                                "Cada cuaderno incluye el modelo y las instrucciones en español. "
                                "Las etiquetas de las figuras y los mensajes del código se conservan en inglés.",
                                "\n".join(downloads),
                                "\n\n".join(f"<!-- worked comparison: {key} -->" for key in ("leak", "theta", "fhn")),
                                "</div>"))
    prompt = "¿Te ha resultado útil esta página?" if spanish else "Was this page helpful?"
    feedback = "Enviar comentarios" if spanish else "Give feedback"
    edit = "Editar esta página" if spanish else "Edit this page"
    footer = f"{prompt} [{feedback}]({feedback_link(page, config)})"
    if page.edit_url:
        footer += f" · [{edit}]({page.edit_url})"
    if spanish:
        # Page.render constructs a Markdown instance after this hook. Give
        # only this page a translated glossary and permalink title. Keep
        # the original configuration for nested mkdocstrings fragments.
        original = config["mdx_configs"]
        page.xpplab_mdx_configs = original
        config["mdx_configs"] = {
            **original,
            "toc": dict(original["toc"], permalink_title="Enlace permanente"),
            "pymdownx.snippets": dict(original["pymdownx.snippets"], auto_append=["abbreviations-es.md"]),
        }
    return f"{markdown.rstrip()}\n\n---\n\n{footer}\n"


def on_page_content(html, page, config, files):
    if hasattr(page, "xpplab_mdx_configs"):
        config["mdx_configs"] = page.xpplab_mdx_configs
        del page.xpplab_mdx_configs
    return html
