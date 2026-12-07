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
    return config


def on_post_build(config):
    """Ship the source-reviewed index alongside the manual, including offline builds."""
    source = Path(__file__).resolve().parents[1] / "examples/toolboxes/index.json"
    target = Path(config.site_dir) / "toolboxes/index.json"
    target.parent.mkdir(exist_ok=True)
    shutil.copyfile(source, target)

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
            downloads.append(f"- {title} · [Modelo {key}.ode](../worked/{key}/{key}.ode) "
                             f"· [Cuaderno {key}](../worked/{key}/{key}.ipynb)")
        markdown = "\n\n".join(('<div lang="es" markdown>', markdown.rstrip(),
                                "## Modelos y cuadernos", "\n".join(downloads),
                                '[Versión en inglés](../neuroscience.md){ lang=en hreflang=en }',
                                "</div>"))
    prompt = "¿Te ha resultado útil esta página?" if spanish else "Was this page helpful?"
    feedback = "Enviar comentarios" if spanish else "Give feedback"
    edit = "Editar esta página" if spanish else "Edit this page"
    footer = f"{prompt} [{feedback}]({feedback_link(page, config)})"
    if page.edit_url:
        footer += f" · [{edit}]({page.edit_url})"
    return f"{markdown.rstrip()}\n\n---\n\n{footer}\n"
