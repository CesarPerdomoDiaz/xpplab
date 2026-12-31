"""Localize rendered prose while retaining the English page's executable content.

Only literal text is translated. Inline elements and scientific literals occupy
numbered slots. A translation cannot introduce markup, URLs or new slot IDs.
"""
from html import escape, unescape
from html.parser import HTMLParser
import re


SLOT = re.compile(r"\[(\d+)\]")
# One vocabulary entry serves all numerical values and inline code examples.
LITERAL = re.compile(
    r"https?://[^\s<>]+|\b(?:[a-zA-Z0-9_-]+\.)+(?:ode|py|ipynb|ani|csv|json|dat|md|zip|wasm|txt|svg|png|exe|so|dll|mjs|toml|h|c|yml|mat|xml|app)\b"
    r"|\b(?:[A-Za-z0-9]+_)+\w+\b|\b[0-9a-f]{7,40}\b"
    r"|\b(?:XPP Lab|XPPAUT|AUTO(?:-07p)?|NumPy|SciPy|Matplotlib|ModelDB|GitHub|CMake|PyPI|macOS|Python|Rust|Windows|Linux|WebAssembly|NeuroML|SBML|jLEMS|CVODE|MCP|Jupyter|MATLAB|JavaScript|XPPLab|Gillespie|Wilson.Cowan|Morris.Lecar|Hodgkin.Huxley|Lotka.Volterra|van der Pol|Lyapunov|Floquet|Hopf|Lorenz|Poincaré|Rössler|Runge.Kutta)\b"
    r"|\b[A-Z][A-Z_0-9]{1,}\b|\b[a-zA-Z]+[0-9][a-zA-Z0-9]*\b"
    r"|[+-−]?(?:\d+(?:[.,]\d+)*|\.\d+)(?:[eE][+−-]?\d+)?%?"
    r"|(?<!['’])\b[b-zB-Z]\b|[α-ωΑ-Ωλπ∞∂∇δΔμσβ→←↔±×≤≥≠≈√∫∑∏∈φθω²³⁻¹]+"
)
OPAQUE = {"pre", "code", "kbd", "script", "style", "svg", "math", "samp", "var", "textarea"}
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
INLINE = {"a", "abbr", "b", "em", "i", "strong", "sup", "sub", "span", "small", "mark", "del"}
ATTR = re.compile(r'(\s(?:alt|title|aria-label|placeholder)=")([^"]+)(")')
WORDS = re.compile(r"[A-Za-zÀ-ž]{2,}")


def slots(text):
    return SLOT.findall(text)


def localize(parts, lookup):
    """Keep the original space around prose, including inside inline tags."""
    if not parts:
        return ""
    literals = []

    def store(value):
        literals.append(value)
        return f"[{len(literals) - 1}]"

    def segment(text):
        return LITERAL.sub(lambda m: store(escape(m[0], quote=False)), unescape(text))

    template = "".join(segment(value) if prose else store(value) for prose, value in parts)
    source = " ".join(template.split())
    # A glossary term inside emphasis can leave only its English article
    # outside the inline slot, e.g. <strong>A <abbr>Hopf point</abbr></strong>.
    # A standalone variable or a numerical expression stays untouched.
    if not WORDS.search(source) and not (source == "A [0]" and literals[0].startswith("<abbr ")):
        return "".join(value for _, value in parts)
    target = lookup(source)
    if slots(target) != slots(source):
        raise ValueError(f"Different literal slots for {source!r}")
    text = SLOT.sub(lambda m: literals[int(m[1])], escape(target, quote=False))
    return (" " if template[:1].isspace() else "") + text + (" " if template[-1:].isspace() else "")


class Article(HTMLParser):
    """Walk HTML from MkDocs, preserving raw tags, code and MathJax input."""

    def __init__(self, source, lookup):
        super().__init__(convert_charrefs=False)
        self.lookup = lookup
        self.source = source
        self.lines = [0] + [m.end() for m in re.finditer("\n", source)]
        self.parts = []
        self.output = []
        self.inline = []
        self.protected = []
        self.start = 0

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def text(self, end):
        if self.start < end:
            self.parts.append((True, self.source[self.start:end]))

    def flush(self):
        self.output.append(localize(self.parts, self.lookup))
        self.parts = []

    def raw(self, end):
        if self.protected:
            return
        self.text(self.position())
        self.parts.append((False, self.source[self.position():end]))
        self.start = end

    def handle_comment(self, data):
        self.raw(self.source.index("-->", self.position()) + 3)

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        end = self.position() + len(raw)
        if self.protected:
            if tag == self.protected[-1]:
                self.protected.append(tag)
            return
        self.text(self.position())
        self.start = end
        classes = (dict(attrs).get("class") or "").split()
        if tag in OPAQUE or set(classes) & {"arithmatex", "headerlink", "doc-symbol", "doc-label", "doc-object-name"}:
            self.protected.append(tag)
            self.start = self.position()
            return
        raw = ATTR.sub(lambda m: m[1] + escape(unescape(localize([(True, m[2])], self.lookup))) + m[3], raw)
        if tag in INLINE:
            self.inline.append((tag, self.parts, raw))
            self.parts = []
        elif tag in VOID:
            self.parts.append((False, raw))
        else:
            self.flush()
            self.output.append(raw)

    def handle_startendtag(self, tag, attrs):
        if tag in VOID:
            self.handle_starttag(tag, attrs)
        else:
            self.raw(self.position() + len(self.get_starttag_text()))

    def handle_endtag(self, tag):
        end = self.source.index(">", self.position()) + 1
        if self.protected:
            if tag == self.protected[-1]:
                self.protected.pop()
                if not self.protected:
                    self.parts.append((False, self.source[self.start:end]))
                    self.start = end
            return
        self.text(self.position())
        self.start = end
        raw = self.source[self.position():end]
        if self.inline and self.inline[-1][0] == tag:
            _, outer, opening = self.inline.pop()
            outer.append((False, opening + localize(self.parts, self.lookup) + raw))
            self.parts = outer
        else:
            self.flush()
            self.output.append(raw)

    def render(self):
        self.feed(self.source)
        self.close()
        if self.inline or self.protected:
            raise ValueError("Unbalanced protected or inline markup")
        self.text(len(self.source))
        self.flush()
        return "".join(self.output)
