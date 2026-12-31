"""The names of the window's colours. Every start begins with others, unless the owner keeps one."""

from __future__ import annotations

import random
import re
from functools import cache
from pathlib import Path

LOOKS = ("blue", "cyan", "orange", "green", "violet", "pink", "gold", "red", "ice", "lime", "indigo", "aurora")


@cache
def neon_of(look: str) -> str:
    """The main colour of a look, such as "#1E9BFF". It stands in the page's styles and nowhere else."""
    styles = (Path(__file__).parents[1] / "ui" / "page.css").read_text(encoding="utf-8")
    found = re.search(rf'\[data-look="{re.escape(look)}"\] \{{ --neon: (#[0-9A-F]{{6}});', styles)
    return found[1] if found else "#1E9BFF"


def next_look(last: str) -> str:
    """Blue for the very first start, afterwards another one than the last."""
    return random.choice([look for look in LOOKS if look != last]) if last else LOOKS[0]
