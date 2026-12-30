"""Build the two reading lists and guide references from one local catalogue."""
from html import escape
import json
from pathlib import Path
import re

CATALOGUE = Path(__file__).with_name("video_catalogue.json")
LIBRARY = ("videos.md", "learn/es/videoteca.md")
COURSE = ("learn/video-course.md", "learn/es/curso-en-video.md")
HOME = ("index.md", "learn/es/index.md")
MODEL = re.compile(r"<!-- xpplab-model: ([a-z0-9_-]+\.ode) -->")


def validate(data, translations, paths):
    """Reject mistakes during a strict build, before they can become dead links."""
    def require(ok, message):
        if not ok:
            raise ValueError(f"{CATALOGUE.name}: {message}")

    def labels(pair):
        return isinstance(pair, list) and len(pair) == 2 and all(
            isinstance(s, str) and s.strip() for s in pair)

    require(re.fullmatch(r"https://www\.youtube\.com/channel/UC[\w-]{22}", data["channel"], re.ASCII),
            "expected the canonical channel URL")
    topics = data["topics"]
    for key, names in topics.items():
        require(re.fullmatch("[a-z][a-z0-9-]*", key) and labels(names), f"invalid topic {key}")
    for key, study in data["studies"].items():
        require(re.fullmatch("[a-z][a-z0-9-]*", key), f"invalid study key {key}")
        require(labels(study["titles"]) and study["category"] in topics, f"invalid study {key}")
        guide = study["tutorial"]
        require(guide in translations, f"pair the guide for {key} in mkdocs.yml")
        lab = study["lab"].partition("?")[0]
        require(lab in translations, f"pair the lab for {key} in mkdocs.yml")
        for path, suffix in [(guide, ".md"), (translations[guide][0], ".md"),
                             (study["model"], ".ode"), (study["notebook"], ".ipynb"),
                             (lab, ".md"), (translations[lab][0], ".md")]:
            require(path in paths and path.endswith(suffix), f"missing or invalid resource {path}")
        require(re.fullmatch(r"[^?#]+\.md(?:\?lesson=[a-z0-9_-]+)?", study["lab"]),
                f"invalid lab link for {key}")
    parts = set()
    seen = set()
    for video in data["videos"]:
        identifier = video["id"]
        require(re.fullmatch("[A-Za-z0-9_-]{11}", identifier) and identifier not in seen,
                f"invalid or duplicate video ID {identifier}")
        seen.add(identifier)
        require(video["language"] in ("en", "es") and video["category"] in topics,
                f"invalid language or category for {identifier}")
        require(all(isinstance(video[k], str) and video[k].strip() for k in ("title", "description")),
                f"missing text for {identifier}")
        if "part" in video:
            part = video["part"]
            require(type(part) is int and part > 0 and part not in parts,
                    f"invalid or duplicate course part for {identifier}")
            parts.add(part)
            require(COURSE[0] in translations and translations[COURSE[0]][0] == COURSE[1]
                    and all(path in paths for path in COURSE), "missing paired course")
            require(video["language"] == "en" and video.get("captions") in ("en", "auto-en"),
                    f"check course audio and captions for {identifier}")
            require(isinstance(video.get("duration"), str)
                    and re.fullmatch(r"[0-9]+:[0-5][0-9]", video["duration"]),
                    f"invalid duration for {identifier}")
            summary = video.get("es")
            require(isinstance(summary, dict) and all(isinstance(summary.get(k), str)
                    and summary[k].strip() for k in ("title", "description")),
                    f"missing Spanish course text for {identifier}")
        studies = video["studies"]
        require(isinstance(studies, list) and len(set(studies)) == len(studies)
                and all(s in data["studies"] for s in studies), f"unknown or duplicate study for {identifier}")


def on_config(config):
    config.extra["outreach"] = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    return config


def on_files(files, config):
    validate(config.extra["outreach"], config.extra["spanish"]["pages"], {f.src_uri for f in files})
    return files


def render(data, translations, source, href):
    """Return a fragment. href resolves a docs source path relative to the output page."""
    es = source.startswith("learn/es/")
    language = "es" if es else "en"
    channel = data["channel"]
    library = LIBRARY[es]
    library_title = "Videoteca" if es else "Video Library"
    videos = [v for v in data["videos"] if v["language"] == language or (es and "part" in v)]
    studies = data["studies"]

    def guide(item):
        key = item["tutorial"]
        return translations[key][0] if es else key

    def link(path, label, *, anchor="", download=False, context=""):
        extra = f' download="{escape(Path(path).name)}"' if download else ""
        if context:
            # Preserve the visible label first for voice control. Include
            # the experiment when screen readers list links out of context.
            extra += f' aria-label="{escape(label)} · {escape(context)}"'
        return f'<a href="{escape(href(path) + anchor)}"{extra}>{escape(label)}</a>'

    def resources(key):
        item = studies[key]
        title = item["titles"][es]
        links = []
        if source != guide(item):
            links.append(link(guide(item), "Guía" if es else "Guide", context=title))
        lab, sep, query = item["lab"].partition("?")
        if es:
            lab = translations[lab][0]
        links.extend([link(lab + sep + query, "Laboratorio" if es else "Open lab", context=title),
                      link(item["model"], "Modelo .ode" if es else "Model .ode", download=True, context=title),
                      link(item["notebook"], "Cuaderno" if es else "Notebook", download=True, context=title)])
        return (f'<div class="xl-study-links" role="group" aria-label="{escape(title)}">'
                + "".join(links) + "</div>")

    def card(video):
        identifier = video["id"]
        label = "Ver en YouTube" if es else "Watch on YouTube"
        action = "Cargar reproductor de YouTube" if es else "Load YouTube player"
        part = video.get("part")
        summary = video["es"] if es and part else video
        title = escape(summary["title"])
        paired = " data-paired" if part else ""
        details = exercise = ""
        if part:
            title = f"{part}. {title}"
            audio = "Audio en inglés" if es else "English audio"
            if video["captions"] == "auto-en":
                captions = "Subtítulos automáticos en inglés" if es else "English captions (automatic)"
            else:
                captions = "Subtítulos en inglés" if es else "English captions"
            details = f'<p class="xl-video-language">{video["duration"]} · {audio} · {captions}</p>'
            exercise = link(COURSE[es], f"Prueba la parte {part}" if es else f"Try part {part}",
                            anchor=f"#part-{part}")
        related = "".join(f'<p><strong>{escape(studies[key]["titles"][es])}</strong></p>' + resources(key)
                          for key in video["studies"])
        return (f'<section class="xl-video" id="video-{identifier}" data-youtube="{identifier}"{paired}>'
                f'<h3>{title}</h3>{details}<p class="xl-video-summary">{escape(summary["description"])}</p>'
                f'<a href="https://www.youtube.com/watch?v={identifier}" aria-label="{label} · {title}">{label}</a> '
                f'<button type="button" hidden aria-label="{action} · {title}">{action}</button>'
                f' {exercise}{related}</section>')

    if source in HOME:
        heading = ("Explora la belleza de las matemáticas y la física" if es else
                   "Explore the Beauty of Mathematics and Physics")
        intro = ("Del péndulo doble a los ciclos límite. Mira los cuatro vídeos de Strange Lab "
                 "en inglés y prueba los experimentos en español desde tu navegador." if es else
                 "Why does a double pendulum become hard to predict? Why does an oscillator recover "
                 "its rhythm? Watch four Strange Lab lessons and test your ideas in the browser.")
        action = "Strange Lab en YouTube" if es else "Strange Lab on YouTube"
        image = escape(href("gallery/img/classic-lorenz-dark.png"))
        caption = "Atractor de Lorenz" if es else "Lorenz attractor"
        return (f'<section class="xl-outreach" aria-labelledby="xl-outreach-title"><div>'
                f'<h2 id="xl-outreach-title">{heading}</h2><p>{intro}</p>'
                f'<div class="xl-study-links"><a class="xl-channel" href="{channel}">{action}</a>'
                f'{link(library, library_title)}</div></div><figure><img loading="lazy" src="{image}" '
                f'alt=""><figcaption>{caption} · X–Z</figcaption></figure></section>')

    if source == library:
        action = "Suscríbete en YouTube" if es else "Subscribe on YouTube"
        text = [f'<a class="md-button md-button--primary" href="{channel}?sub_confirmation=1">{action}</a>']
        if not videos:
            text.append("<p>" + ("Aquí reuniremos los vídeos en español. Mientras tanto, prueba estos experimentos."
                                if es else "English videos will appear here. In the meantime, try these experiments.") + "</p>")
        course = sorted((v for v in videos if "part" in v), key=lambda v: v["part"])
        if course:
            text.append("<h2>" + ("Curso en vídeo" if es else "Video course") + "</h2>")
            text.extend(card(v) for v in course)
        text.append("<h2>" + ("Experimentos para explorar" if es else "Experiments to explore") + "</h2>")
        text.append('<div class="xl-studies">')
        for key, item in studies.items():
            text.append(f'<section id="study-{key}"><small>{escape(data["topics"][item["category"]][es])}</small>'
                        f'<h3>{escape(item["titles"][es])}</h3>{resources(key)}</section>')
        text.append("</div>")
        text.append("<h2>" + ("Temas del canal" if es else "Channel topics") + "</h2>")
        text.append('<ul class="xl-topics">')
        for key, names in data["topics"].items():
            title = escape(names[es])
            recordings = [v for v in videos if v["category"] == key]
            if recordings:
                anchor = (f"topic-{key}" if any("part" not in v for v in recordings)
                          else f'video-{recordings[0]["id"]}')
                title = f'<a href="#{anchor}">{title}</a>'
            text.append(f"<li>{title}</li>")
        text.append("</ul>")
        for key, names in data["topics"].items():
            entries = [card(v) for v in videos if v["category"] == key and "part" not in v]
            if entries:
                text.append(f'<h2 id="topic-{key}">{escape(names[es])}</h2>' + "".join(entries))
        return "\n".join(text)

    keys = [key for key, item in studies.items() if guide(item) == source]
    if not keys:
        return ""
    related = [card(v) for v in videos if any(key in v["studies"] for key in keys)]
    # Keep downloads available for every experiment, even if only one has a video.
    uncovered = [k for k in keys if not any(k in v["studies"] for v in videos)]
    anchor = "#study-" + keys[0] if len(keys) == 1 else ""
    return ('<aside class="xl-companion"><strong>' + link(library, library_title, anchor=anchor)
            + '</strong>' + "".join(related) + "".join(map(resources, uncovered)) + '</aside>')


def gallery_links(data, model, href):
    """Keep the gallery compact. Link to the experiments and localized recordings."""
    links = []
    for key, study in data["studies"].items():
        if study["model"] != "gallery/models/" + model:
            continue
        links.append(f'<a href="{escape(href(study["tutorial"]))}">{escape(study["titles"][0])}</a>')
        links.append(f'<a href="{escape(href(LIBRARY[0]))}#study-{key}">Video Library</a>')
        for video in data["videos"]:
            if video["language"] == "en" and key in video["studies"]:
                links.append(f'<a href="{escape(href(LIBRARY[0]))}#video-{video["id"]}">'
                             f'{escape(video["title"])}</a>')
    if not links:
        return ""
    return f'<div class="xl-study-links" data-model-study="{model}">' + "".join(dict.fromkeys(links)) + "</div>"


def on_page_content(html, page, config, files):
    from mkdocs.utils import get_relative_url

    def href(path):
        source, sep, query = path.partition("?")
        if page.file.src_uri.startswith("learn/es/") and source.endswith(".ipynb"):
            source = "learn/es/cuadernos/" + Path(source).name
        target = files.get_file_from_path(source)
        if target is None:
            raise ValueError(f"Missing video resource {source}")
        return get_relative_url(target.url, page.url) + sep + query

    if page.file.src_uri == "gallery/index.md":
        return MODEL.sub(lambda m: gallery_links(config.extra["outreach"], m[1], href), html)

    fragment = render(config.extra["outreach"], config.extra["spanish"]["pages"],
                      page.file.src_uri, href)
    # MkDocs collected Markdown anchors before this hook ran. Register
    # only IDs actually emitted by the generated study and recording cards.
    if page.file.src_uri in LIBRARY and page.present_anchor_ids is not None:
        page.present_anchor_ids.update(re.findall(r' id="([^"]+)"', fragment))
    for marker in ("<!-- xpplab-videos -->", "<!-- xpplab-study -->"):
        if marker in html:
            return html.replace(marker, fragment)
    return html + fragment
