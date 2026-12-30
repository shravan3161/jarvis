"""Which pages are listed under a reply: section 3.10."""
from __future__ import annotations

from typing import Any

from jarvis.brain.mind import Reply
from jarvis.brain.sources import Source, collect_sources


def reply(*content: dict[str, Any]) -> Reply:
    return Reply(content=list(content), stop_reason="end_turn", model="claude-opus-5-6", usage={}, container=None)


def cited(*pages: tuple[str | None, str]) -> dict[str, Any]:
    return {"type": "text", "text": "x", "citations": [
        {"type": "web_search_result_location", "title": t, "url": u, "cited_text": "...", "encrypted_index": "x"} for t, u in pages]}


def searched(*pages: tuple[str | None, str]) -> dict[str, Any]:
    return {"type": "web_search_tool_result", "tool_use_id": "s", "content": [
        {"type": "web_search_result", "title": t, "url": u, "encrypted_content": "x"} for t, u in pages]}


def fetched(url: str, title: str | None = None) -> dict[str, Any]:
    return {"type": "web_fetch_tool_result", "tool_use_id": "f", "content": {
        "type": "web_fetch_result", "url": url, "retrieved_at": "x",
        "content": {"type": "document", "title": title, "source": {"type": "text", "media_type": "text/plain", "data": "x"}}}}


A, B, C = ("A", "https://a.example/1"), ("B", "https://b.example/2"), ("C", "http://c.example/3")


def test_cited_pages_come_first() -> None:
    replies = [reply(searched(C)), reply(fetched("https://f.example/"), cited(B, A), {"type": "text", "text": "y", "citations": None}, cited(B))]
    assert collect_sources(replies) == [Source(*B), Source(*A)]


def test_then_pages_that_were_read() -> None:
    replies = [reply(searched(A, B)), reply(fetched("https://f.example/x", "F")), reply(fetched("https://g.example/y"), {"type": "text", "text": "x"})]
    assert collect_sources(replies) == [Source("F", "https://f.example/x"), Source("g.example", "https://g.example/y")]


def test_then_the_first_five_results() -> None:
    pages = [(f"P{n}", f"https://p{n}.example/") for n in range(9)]
    assert collect_sources([reply(searched(*pages[:3])), reply(searched(*pages[3:]))]) == [Source(*p) for p in pages[:5]]


def test_at_most_eight_each_once_and_only_web_addresses() -> None:
    pages = [(f"P{n}", f"https://p{n}.example/") for n in range(12)]
    bad = [("J", "javascript:alert(1)"), ("F", "file:///C:/x"), ("D", "data:text/html,x"), ("E", "")]
    assert collect_sources([reply(cited(*bad, *pages, *pages))]) == [Source(*p) for p in pages[:8]]
    assert collect_sources([reply(cited(*bad), searched(A))]) == [Source(*A)]


def test_a_page_without_a_title_shows_its_host() -> None:
    assert collect_sources([reply(cited((None, "https://www.a.example/x"), ("", "https://b.example/")))]) == [
        Source("www.a.example", "https://www.a.example/x"), Source("b.example", "https://b.example/")]


def test_lists_of_abbreviations_come_last() -> None:
    weak = [("W", "https://www.acronymfinder.com/SGI.html"), ("V", "https://allacronyms.com/SGI")]
    assert collect_sources([reply(cited(*weak, A, B))]) == [Source(*A), Source(*B), *[Source(*w) for w in weak]]
    pages = [(f"P{n}", f"https://p{n}.example/") for n in range(5)]
    assert collect_sources([reply(searched(*weak, *pages))]) == [Source(*p) for p in pages], "with enough better pages they aren't shown at all"
    assert collect_sources([reply(cited(*weak))]) == [Source(*w) for w in weak], "nothing better was found"
    assert collect_sources([reply(cited(("N", "https://notallacronyms.com/"), A))])[0].title == "N"


def test_errors_and_replies_without_the_web() -> None:
    wrong_search = {"type": "web_search_tool_result", "tool_use_id": "s", "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"}}
    wrong_fetch = {"type": "web_fetch_tool_result", "tool_use_id": "f", "content": {"type": "web_fetch_tool_result_error", "error_code": "url_not_accessible"}}
    assert collect_sources([]) == []
    assert collect_sources([reply(wrong_search, wrong_fetch, {"type": "text", "text": "x"}, {"type": "thinking", "thinking": "", "signature": "x"})]) == []
    assert collect_sources([reply(wrong_search, wrong_fetch, searched(A))]) == [Source(*A)]
