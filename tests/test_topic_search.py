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
