"""Pure [[wikilink]] parsing, title rules and plain-text excerpts.

Mirrors frontend/src/features/artefacts/wikilinks.ts; both are tested against the same vectors.
"""

import re
from dataclasses import dataclass

from app.models.artefact import MAX_TITLE_LENGTH

MAX_REFS = 200
FORBIDDEN_TITLE_CHARS = frozenset("[]|#")

# A fenced block runs to its closing fence, or to the end of the text when never closed.
_FENCE = re.compile(r"^(`{3,}|~{3,})[^\n]*\n.*?(?:^\1[ \t]*$|\Z)", re.M | re.S)
_INLINE_CODE = re.compile(r"`[^`\n]+`")
# [[Title]], [[Title#heading]], [[Title|alias]]; no brackets, pipes or newlines in the title.
_WIKILINK = re.compile(r"\[\[([^\[\]|#\n]{1,120})(?:#[^\[\]|\n]*)?(?:\|([^\[\]\n]{0,120}))?\]\]")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_LINE_MARKERS = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|>[ \t]?|[-*+][ \t]+|\d+[.)][ \t]+)", re.M)
_EMPHASIS = re.compile(r"[*_~`]")


@dataclass(frozen=True)
class WikiLink:
    title: str  # as first written, whitespace-normalised
    key: str  # title_key(title), what resolution matches on


def normalize_title(title: str) -> str:
    return " ".join(title.split())


def title_key(title: str) -> str:
    return normalize_title(title).lower()


def valid_title(title: str) -> str | None:
    """None when usable as an artefact title, else the reason it isn't."""
    clean = normalize_title(title)
    if not clean:
        return "Title can't be empty"
    if len(clean) > MAX_TITLE_LENGTH:
        return f"Keep titles to {MAX_TITLE_LENGTH} characters"
    if FORBIDDEN_TITLE_CHARS & set(clean):
        return "Titles can't contain [ ] | or #"
    return None


def _without_code(body: str) -> str:
    return _INLINE_CODE.sub("", _FENCE.sub("", body))


def extract_wikilinks(body: str) -> list[WikiLink]:
    """Distinct targets in first-seen order, ignoring code; at most MAX_REFS."""
    seen: dict[str, WikiLink] = {}
    for match in _WIKILINK.finditer(_without_code(body)):
        title = normalize_title(match.group(1))
        key = title.lower()
        if title and key not in seen:
            seen[key] = WikiLink(title, key)
            if len(seen) == MAX_REFS:
                break
    return list(seen.values())


def excerpt(body: str, limit: int = 160) -> str:
    """Readable plain text for list previews: no code, images, link syntax or markup."""
    text = _IMAGE.sub("", _FENCE.sub("", body))
    text = _WIKILINK.sub(lambda m: (m.group(2) or m.group(1)).strip(), text)
    text = _LINK.sub(r"\1", text)
    text = _EMPHASIS.sub("", _LINE_MARKERS.sub("", text))
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip() + "…"
