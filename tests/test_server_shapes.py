"""The plugin's fake server against what Grounder's server really answers (GRO-1154).

api_shapes.json ``settings`` and ``search`` are recorded from the server by workers/router/test/surface-parity.test.ts, in memory, never by hand. These tests replay
each recorded exchange against conftest's Stub and feed the recorded search to the plugin, so a change on either side fails here or there until the other follows.
"""
import json
from pathlib import Path

import pytest
from conftest import SETTINGS, Stub

SHAPES = json.loads((Path(__file__).parent / "api_shapes.json").read_text())


def test_a_fresh_account_reads_the_settings_the_server_answers():
    assert Stub().settings("GET", None) == (200, SETTINGS["answer"])


@pytest.mark.parametrize("exchange", SETTINGS["exchanges"], ids=lambda exchange: json.dumps(exchange["body"]))
def test_the_fake_server_answers_each_settings_change_as_the_server_does(exchange):
    status, answer = Stub().settings("PUT", json.dumps(exchange["body"]))
    assert status == exchange["status"]
    if status == 200:
        assert {key: answer[key] for key in exchange["answer"]} == exchange["answer"]
    else:
        assert answer["error"]["message"] == exchange["message"]


def test_the_plugin_reads_the_search_the_server_answers(plugin, stub, free):
    recorded = SHAPES["search"]
    stub.search_body = recorded["answer"]
    found = plugin.GrounderWebSearchProvider().search(recorded["query"])
    assert found["success"]
    rows = found["data"]["web"]
    assert [(row["url"], row["title"]) for row in rows] == [(row["url"], row["title"]) for row in recorded["answer"]["results"]]


# What every surface shows a person under an answer, in the server's words (GRO-1183, GRO-1290): the two boxes Hermes writes under an answer, their headings and a citation
# in its Sources lists are the server's, recorded into api_shapes.json `display` by workers/router/test/surface-parity.test.ts. The MCP card and the LiteLLM provider say the same.
DISPLAY = SHAPES["display"]


@pytest.mark.parametrize("case", DISPLAY["headings"], ids=lambda case: case["name"])
def test_the_headings_are_the_servers(plugin, case):
    assert plugin.provider._headings(case["answer"]) == case["headings"]


@pytest.mark.parametrize("case", DISPLAY["citations"], ids=lambda case: case["result"]["url"])
def test_a_citation_is_the_servers(plugin, case):
    result = case["result"]
    source = {"title": result["title"], "url": result["url"], "date": result["published_date"] or ""}
    assert plugin.provider._citation(source, result["url"]) == case["citation"]


# Where each source came from and what was tried and not used (GRO-1258, GRO-1290): the plugin builds the server's boxes from the same answer.
@pytest.mark.parametrize("case", DISPLAY["source_lists"], ids=lambda case: case["name"])
def test_the_source_lists_are_the_servers(plugin, case):
    provider = plugin.provider
    answer = case["answer"]
    results = answer["results"]
    assert [provider._from(result, provider._format_of(answer)) for result in results] == case["from"]
    assert provider._tried(answer) == case["tried"]
    assert provider._headings(answer) == case["headings"]
    # A surface that cites by number gives each entry its number (GRO-1398); the case says whether this one does.
    used = [(provider._citation({"title": result["title"], "url": result["url"], "date": result["published_date"] or ""}, result["url"]), origin, *([i + 1] if case.get("numbered") else []))
            for i, (result, origin) in enumerate(zip(results, case["from"]))]
    assert provider._source_lists(used, case["tried"], case["headings"]) == case["lists"]
