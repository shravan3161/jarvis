"""The web pages an answer rests on."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from jarvis.safety.levels import Level
from jarvis.safety.urls import host_of, judge_url

if TYPE_CHECKING:
    from jarvis.brain.mind import Reply

MOST_SOURCES = 8
MOST_RESULTS = 5
# Lists of what letters may stand for. They say little, so they come behind every other page.
WEAK_HOSTS = ("acronymfinder.com", "allacronyms.com", "acronyms.thefreedictionary.com", "abbreviations.com")


@dataclass(frozen=True)
class Source:
    title: str
    url: str


def collect_sources(replies: list[Reply]) -> list[Source]:
    """What was quoted; if nothing was, what was read; if nothing was read, what was found. Weak pages come last."""
    blocks = [block for reply in replies for block in reply.content]
    for find, most in ((_quoted, MOST_SOURCES), (_read, MOST_SOURCES), (_found, MOST_RESULTS)):
        sources: dict[str, Source] = {}
        for source in _usable(find(blocks)):
            sources.setdefault(source.url, source)
        if sources:
            return sorted(sources.values(), key=_is_weak)[:most]
    return []


def _is_weak(source: Source) -> bool:
    host = host_of(source.url).lower()
    return any(host == weak or host.endswith(f".{weak}") for weak in WEAK_HOSTS)


def _quoted(blocks: list[dict[str, Any]]) -> Iterator[tuple[Any, Any]]:
    for block in blocks:
        if block["type"] == "text":
            for citation in block.get("citations") or []:
                yield citation.get("title"), citation.get("url")


def _read(blocks: list[dict[str, Any]]) -> Iterator[tuple[Any, Any]]:
    for block in blocks:
        result = block.get("content")
        if block["type"] == "web_fetch_tool_result" and isinstance(result, dict):
            document = result.get("content")
            yield document.get("title") if isinstance(document, dict) else None, result.get("url")


def _found(blocks: list[dict[str, Any]]) -> Iterator[tuple[Any, Any]]:
    for block in blocks:
        results = block.get("content")
        if block["type"] == "web_search_tool_result" and isinstance(results, list):
            for result in results:
                yield result.get("title"), result.get("url")


def _usable(pages: Iterator[tuple[Any, Any]]) -> Iterator[Source]:
    for title, url in pages:
        if isinstance(url, str) and re.match("https?://", url, re.IGNORECASE):
            ruling, address = judge_url(url)
            if ruling.level != Level.BLOCK:
                yield Source(str(title or "").strip() or host_of(address), address)
