"""Wikilink parsing. The same vectors live in frontend/src/features/artefacts/wikilinks.test.ts;
the two parsers must agree, or the server's refs and the rendered links diverge."""

import pytest

from app.services.wikilinks import (
    MAX_REFS,
    WikiLink,
    excerpt,
    extract_wikilinks,
    normalize_title,
    title_key,
    valid_title,
)

SHARED_VECTORS: list[tuple[str, list[str]]] = [
    ("[[A]]", ["A"]),
    ("[[A|alias]]", ["A"]),
    ("[[A#heading]]", ["A"]),
    ("[[A#h|alias]]", ["A"]),
    ("[[ My   Note ]]", ["My Note"]),
    ("[[]] and [[  ]]", []),
    ("`[[code]]` but [[real]]", ["real"]),
    ("```\n[[fenced]]\n```\n[[after]]", ["after"]),
    ("~~~md\n[[tilde]]\n~~~", []),
    ("[[A]] [[a]] [[B]]", ["A", "B"]),
    ("[[line\nbreak]]", []),
    ("[[A[B]]", []),
    ("see [[Course syllabus]], then [[Week-4 retro|retro]].", ["Course syllabus", "Week-4 retro"]),
]


@pytest.mark.parametrize(("body", "titles"), SHARED_VECTORS)
def test_shared_vectors(body: str, titles: list[str]) -> None:
    assert [link.title for link in extract_wikilinks(body)] == titles


def test_links_carry_a_case_and_space_insensitive_key() -> None:
    assert extract_wikilinks("[[ My   Note ]]") == [WikiLink("My Note", "my note")]
    assert title_key("  Course   SYLLABUS ") == "course syllabus"
    assert normalize_title(" a \t b\n c ") == "a b c"


def test_caps_the_number_of_distinct_links() -> None:
    body = " ".join(f"[[n{i}]]" for i in range(MAX_REFS + 20))
    links = extract_wikilinks(body)
    assert len(links) == MAX_REFS
    assert links[0].title == "n0"


def test_valid_titles() -> None:
    assert valid_title("Course syllabus") is None
    assert valid_title("   ") == "Title can't be empty"
    assert valid_title("x" * 121) == "Keep titles to 120 characters"
    for bad in ["a[b", "a]b", "a|b", "a#b"]:
        assert valid_title(bad) == "Titles can't contain [ ] | or #"


def test_excerpt_strips_markdown() -> None:
    body = (
        "# Plan\n\n```py\nprint('hidden')\n```\n"
        "See [[Portfolio brief|the brief]] and [[Retro]], read [the docs](https://x.test).\n"
        "![diagram](file:abc)\n> quoted *bold* _it_\n- item one\n1. item two"
    )
    assert excerpt(body) == (
        "Plan See the brief and Retro, read the docs. quoted bold it item one item two"
    )


def test_excerpt_is_capped_on_a_word_boundary() -> None:
    text = excerpt("word " * 100, limit=22)
    assert text == "word word word word…"
    assert excerpt("") == ""
