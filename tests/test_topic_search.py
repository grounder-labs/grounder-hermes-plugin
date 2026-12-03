# Copyright 2026 Grounder Labs, Inc.
# SPDX-License-Identifier: Apache-2.0

import json

NEWS = "https://news.example/story"
DOCS = "https://docs.example/article"


def calls(stub):
    return [json.loads(r["body"]) for r in stub.requests if r["path"] == "/v1/search"]


def test_hermes_reads_candidates_by_topic_and_keeps_feed_rows(plugin, free, stub, reads, monkeypatch):
    monkeypatch.setattr(plugin.direct_dev, "_installed", lambda: True)
    stub.search_body = {
        "results": [{"url": "https://feed.example/score", "title": "A score", "provenance": {"topic": "sports"}}],
        "topics": [
            {"id": "news", "source": "news.example", "reached": "direct"},
            {"id": "docs", "source": "docs.example", "reached": "direct"},
            {"id": "sports", "source": "feed.example", "reached": "feed"},
        ],
        "direct": {"candidates": [{"topic": "news", "url": NEWS}, {"topic": "docs", "url": DOCS}]},
    }
    answer = plugin.GrounderWebSearchProvider().search("news and docs and sports")
    assert [row["url"] for row in answer["data"]["web"]] == [NEWS, DOCS, "https://feed.example/score"]
    assert reads == [NEWS, DOCS]
    assert calls(stub) == [{"query": "news and docs and sports", "reader": "mac"}]
    assert "Found by a Grounder direct search" in answer["data"]["web"][0]["description"]
    assert "No search provider was called" not in answer["data"]["web"][0]["description"]


def test_named_page_stays_on_the_mac_and_is_free(plugin, free, stub, reads, monkeypatch):
    monkeypatch.setattr(plugin.direct_dev, "_installed", lambda: True)
    answer = plugin.GrounderWebSearchProvider().search(f"read {NEWS}")
    assert reads == [NEWS] and calls(stub) == []
    assert "No search provider was called" in answer["data"]["web"][0]["description"]


def test_named_site_uses_mac_reader_instead_of_the_legacy_domain_filter(plugin, free, stub, reads, monkeypatch):
    monkeypatch.setattr(plugin.direct_dev, "_installed", lambda: True)
    stub.search_body = {"results": [], "direct": {"candidates": [{"topic": "site", "url": NEWS}, {"topic": "site", "url": DOCS}]}}
    reply = json.loads(plugin.GrounderWebSearchProvider().search_tool({"query": "Latest headlines", "site": "news.example"}))
    assert [row["url"] for row in reply["data"]["web"]] == [NEWS]
    assert reads == [NEWS]
    assert calls(stub) == [{"query": "Latest headlines", "reader": "mac", "format": "summary", "site": "news.example"}]


def test_with_no_program_a_search_says_no_mac_reader_and_reads_nothing_here(plugin, free, stub, reads):
    plugin.GrounderWebSearchProvider().search_tool({"query": "weather"})
    assert calls(stub) == [{"query": "weather"}] and reads == []


def test_no_topic_is_a_grounder_notice_with_no_local_read_or_payment(plugin, free, stub, reads):
    stub.search_body = {"topics": [], "results": [], "no_topic": True, "usage": {"cost_usd": 0}}
    data = plugin.GrounderWebSearchProvider().search("ordinary sentence")["data"]
    assert data["grounder_notice"] == "no_topic"
    assert "nothing was charged" in data["web"][0]["description"]
    assert "grounder_payment" not in data and reads == []


def test_a_closed_source_is_named_with_why_on_a_no_topic_answer_and_beside_results(plugin, free, stub):
    """GRO-1214: a site the question named that its owner keeps Grounder from, and the note of a no-topic answer whose best source is closed, reach the model."""
    reason = "its owner's terms do not allow Grounder to reach it without a licence"
    note = f"No source Grounder can reach fits this question. The source that best fits it is closed to Grounder: {reason}."
    stub.search_body = {"topics": [], "results": [], "no_topic": True, "closed": [{"site": "apnews.com", "reason": reason}], "note": note, "usage": {"cost_usd": 0}}
    text = plugin.GrounderWebSearchProvider().search("ask apnews")["data"]["web"][0]["description"]
    assert f"apnews.com is closed to Grounder: {reason}." in text and note in text
    stub.search_body = {"topics": [], "results": [{"url": "https://x.com/a", "title": "A post", "content": "words"}], "closed": [{"site": "apnews.com", "reason": reason}], "usage": {"cost_usd": 0}}
    assert f"apnews.com is closed to Grounder: {reason}." in plugin.GrounderWebSearchProvider().search("ask apnews")["data"]["note"]


def test_a_search_read_and_an_extract_read_come_back_in_the_same_format(plugin, free, stub, reads, monkeypatch):
    # One rule for every read (GRO-1395): the search's candidate read used to be left without a format and came back as the whole page, while an extract read got the saved one.
    monkeypatch.setattr(plugin.direct_dev, "_installed", lambda: True)
    stub.search_body = {"results": [], "topics": [{"id": "news", "source": "news.example", "reached": "direct"}],
                        "direct": {"candidates": [{"topic": "news", "url": NEWS}]}}
    for saved in (None, "highlights", "full-page"):
        monkeypatch.setattr(plugin.direct_formats, "saved", lambda saved=saved: saved)
        want = saved or "summary"
        searched = plugin.GrounderWebSearchProvider().search("news")["data"]["web"][0]["description"]
        extracted = plugin.GrounderWebSearchProvider().extract([NEWS])[0]["content"]
        assert f"\nFormat: {want}." in searched and f"\nFormat: {want}." in extracted, saved


def test_the_turn_note_names_no_setting_and_the_not_read_notice_gives_no_order(plugin, monkeypatch):
    monkeypatch.setattr(plugin.direct_dev, "_installed", lambda: True)
    monkeypatch.setattr(plugin.direct_formats, "saved", lambda: "summary")
    note = plugin.direct_dev.turn_note("what is the capital of France")["context"]
    assert "/search-direct-format" not in note and "runtime note" not in note and "user's" not in note.split("Pass URLs")[1].split("If a page")[0]
    assert "first line reading AI summary" in note and "applies only to a page Grounder direct read" in note
    assert "Tell the user" not in plugin.direct_dev.not_read("https://x.example/", "the site answered HTTP 403")
