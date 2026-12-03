# Copyright 2026 Grounder Labs, Inc.
# SPDX-License-Identifier: Apache-2.0

"""The tail of an answer in a raw terminal (GRO-1398): the two boxes under it, built from the shapes a 300-question comparison of every surface found wrong, with neutral
pages. Each test fails on plugin 0.11.2."""

import json

import pytest

from test_plugin import RESULT, ROUTED

CLASSIC = "Safari's user agent (Safari 27.3), a fresh logged-out session, HTTP 200, 1200 ms. Found by a Grounder direct search."


def _row(url, title, **extra):
    return {**RESULT, "url": url, "title": title, **extra}


def _answer(plugin, stub, rows, text, read=(), **body):
    """One turn: a search whose rows are shown to the model (the pages in ``read`` replaced by the text the Mac reader gives, which names no From), then the answer."""
    stub.search_body = {**ROUTED, "results": rows, **body}
    provider = plugin.GrounderWebSearchProvider()
    shown = provider.search("q")
    for row in shown["data"]["web"]:
        if row["url"] in read:
            row["description"] = f"[Grounder direct: read directly from {row['url'].split('/')[2]} on this Mac with {CLASSIC}]\nFormat: full-page. Give the page.\n\ntext"
    provider.after_tool("web_search", {"query": "q"}, json.dumps(shown), session_id="s", turn_id="t")
    return provider.after_answer(text, session_id="s", turn_id="t")


A, B = "https://one.example/film/1?cxt=top", "https://two.example/help.html"


def test_a_direct_read_cited_by_its_address_gets_its_box_and_the_unread_one_a_tried_line(plugin, stub, keyed):
    # The direct format ends the answer with the page's address, not a number, and the Mac reader's rows name no From: both made the box vanish.
    out = _answer(plugin, stub, [_row(A, "One page"), _row(B, "Two page")], "The answer.\n\nhttps://one.example/film/1", read=(A, B))
    assert out.endswith("\n\nSources, Grounder direct (2.4 s):\n- [1] [One page](https://one.example/film/1?cxt=top) (one.example) · full-page\n\n"
                        "Tried, not used:\n- two.example, Grounder direct: read, not cited")


@pytest.mark.parametrize("ending", ["See https://one.example/film/1?cxt=top.", "See [it](https://one.example/film/1?cxt=top).", "Source: (https://ONE.example/film/1/)", "<https://www.one.example/film/1>"])
def test_an_address_in_the_answer_counts_as_a_citation_however_it_is_written(plugin, stub, keyed, ending):
    out = _answer(plugin, stub, [_row(A, "One page")], f"Yes. {ending}")
    assert "- [1] [One page](https://one.example/film/1?cxt=top)" in out


def test_an_address_the_answer_does_not_give_is_no_citation(plugin, stub, keyed):
    assert _answer(plugin, stub, [_row(A, "One page")], "Yes, see https://one.example/film/2 instead.") is None


def test_each_entry_carries_the_number_the_answer_cites_it_by(plugin, stub, keyed):
    rows = [_row(f"https://s{n}.example/p", f"Page {n}") for n in range(1, 9)]
    out = _answer(plugin, stub, rows, "It is so [4], [5] and [8].")
    assert [line.split("] ")[0] for line in out.splitlines() if line.startswith("- [")] == ["- [4", "- [5", "- [8"]


def test_the_web_fallback_beside_another_list_does_not_say_no_source_fits(plugin, stub, keyed):
    note = plugin.provider.WEB_NOTES["no_site"]
    rows = [_row("https://web.example/a", "Web A", provenance={"provider": "tinyfish", "topic": "web"}), _row(A, "One page")]
    both = _answer(plugin, stub, rows, "Yes [1] [2].", read=(A,), note=note, usage={"latency_ms": 2000, "steps": [{"step": "web", "latency_ms": 1100}, {"step": "read", "latency_ms": 900}]})
    assert "Sources, Grounder direct (2.1 s):" in both and "Sources, web fallback (1.1 s):" in both and "no source fits" not in both
    alone = _answer(plugin, stub, rows[:1], "Yes [1].", note=note, usage={"latency_ms": 2000, "steps": [{"step": "web", "latency_ms": 1100}]})
    assert "Sources, web fallback (1.1 s, no source fits):" in alone


def test_a_page_a_search_returned_twice_is_one_source(plugin, stub, keyed):
    # The same page differing only by www., case, or a trailing slash (in the path or in the query) is one entry under one number.
    rows = [_row("https://www.wiki.example/wiki/The_Page_x?id=1", "The page - Wiki"), _row("https://wiki.example/wiki/the_page_x/?id=1/", "The page", provenance={"provider": "tinyfish"}),
            _row("https://other.example/y", "Other")]
    out = _answer(plugin, stub, rows, "Yes [1][2].")
    assert out.count("\n- [") == 2 and "- [1] [The page - Wiki]" in out and "- [2] [Other]" in out


def test_tried_has_no_list_to_sit_under_when_nothing_is_used(plugin, stub, keyed):
    closed = {"closed": [{"site": "nytimes.com", "reason": "x"}]}
    assert _answer(plugin, stub, [_row(A, "One page")], "No sources named here.", **closed) is None
    # A list the answer wrote itself is one for it to sit under.
    assert _answer(plugin, stub, [_row(A, "One page")], "Yes.\n\nSources:\n1. One page", **closed).endswith("Tried, not used:\n- nytimes.com: closed to Grounder")


def test_a_title_prints_no_backslash_in_a_terminal_that_shows_text_raw(plugin, stub, keyed):
    out = _answer(plugin, stub, [_row(A, "Example Show (TV) [PDF] (1978)")], "Yes [1].")
    assert "\\" not in out and "[Example Show (TV) (PDF) (1978)](" in out
