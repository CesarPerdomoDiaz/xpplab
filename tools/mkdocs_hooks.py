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
        versions = json.loads(Path(__file__).with_name("docs_versions.json").read_text(encoding="utf-8"))
        base = config["site_url"]
        links = [f"- [Latest stable ({versions[0][0]})]({base}stable/)",
                 f"- [Development]({base}dev/)"]
        links.extend(f"- [{version}]({base}{version}/) · [Release notes]({config['repo_url']}/releases/tag/v{version})"
                     for version, _ in versions)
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
    # "Was this page helpful?" without tracking anyone (#125): a link that
    # opens the feedback form about this page.
    markdown = markdown.rstrip() + (
        "\n\n---\n\n"
        "*Something wrong, unclear or missing on this page? "
        f"[Tell us]({feedback_link(page, config)}).*\n")
    return markdown
