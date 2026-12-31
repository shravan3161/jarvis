"""Rules 1 to 3 of FEATURE-6, section 3: what may name the maker of a model, and what the rest of Jarvis may take from the brain."""
from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

LIBRARY = "anthropic"
MAKER = "jarvis.brain.claude"
MAY_TAKE = {
    "jarvis.brain.mind": {"connect", "Mind", "Request", "Reply", "CallFailed", "Model", "Item", "TextDelta", "BlockStart", "STAYS", "cost_of", "model_for_steps", "quick_model"},
    "jarvis.brain.loop": {"Brain", "NewTalk", "Planned"},
    "jarvis.brain.cost": {"Meter"},
    "jarvis.brain.prompts": {"system_prompt"},
    "jarvis.brain.tool": {"tool"},
    "jarvis.brain.problems": {"Problem", "problem", "problem_from", "TEXTS"},
    "jarvis.brain.history": {"replayable", "tool_calls", "visible_text", "is_blank"},
}
WORDS = re.compile(r"cache_control|output_config|context_management|fallbacks|anthropic-beta|web_search_20|web_fetch_20|compact_20|eager_input_streaming")
NAME_OF_A_MODEL = re.compile(r"claude-[a-z]+-[0-9]")
MAY_NAME_MODELS = ("brain/claude/prices.py", "settings.py", "trial/")
WAY = "Use what jarvis/brain/mind.py offers, or put it into jarvis/brain/claude."


def broken_rules(package: Path) -> list[str]:
    """One line for each place that breaks a rule: file, line, what is wrong and which way is allowed."""
    found = []
    for file in sorted(package.rglob("*.py")):
        name = file.relative_to(package).as_posix()
        found += [f"{name}:{line}: {what}" for line, what in _in_file(name, file.read_text(encoding="utf-8"))]
    return found


def _in_file(name: str, text: str) -> Iterator[tuple[int, str]]:
    of_maker, in_brain = name.startswith("brain/claude/"), name.startswith("brain/")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        for module, taken in _imports(node, name):
            if module.split(".")[0] == LIBRARY and not (of_maker or name == "brain/tool.py"):
                yield node.lineno, f"imports {LIBRARY}. {WAY}"
            if f"{module}.".startswith(f"{MAKER}.") and not (of_maker or name == "brain/mind.py"):
                yield node.lineno, f"imports {module}. {WAY}"
            elif not in_brain and f"{module}.".startswith("jarvis.brain."):
                wrong = sorted(taken - MAY_TAKE.get(module, set())) if taken else [module]
                if wrong:
                    yield node.lineno, f"takes {', '.join(wrong)} from {module}. Allowed are {_allowed(module)}"
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if not of_maker and name != "brain/tool.py" and (word := WORDS.search(node.value)):
                yield node.lineno, f'says "{word[0]}". {WAY}'
            if not name.startswith(MAY_NAME_MODELS) and (model := NAME_OF_A_MODEL.search(node.value)):
                yield node.lineno, f'names the model "{model[0]}". Ask jarvis/modelchoice.py for the model.'
        if isinstance(node, ast.keyword) and node.arg and not of_maker and name != "brain/tool.py" and WORDS.search(node.arg):
            yield node.value.lineno, f'says "{node.arg}". {WAY}'


def _imports(node: ast.AST, name: str) -> Iterator[tuple[str, set[str]]]:
    """Each imported module, with the names taken from it, or none for the whole module."""
    if isinstance(node, ast.Import):
        yield from ((alias.name, set()) for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        # Jarvis has no relative imports. One would hide where it leads.
        module = f"{'.' * node.level}{node.module or ''}"
        for alias in node.names:
            whole = f"{module}.{alias.name}"
            yield (whole, set()) if whole in MAY_TAKE or whole == MAKER or module == "jarvis" else (module, {alias.name})


def _allowed(module: str) -> str:
    names = MAY_TAKE.get(module)
    return f"{', '.join(sorted(names))}." if names else f"none; what may be taken is in {', '.join(sorted(m.removeprefix('jarvis.brain.') for m in MAY_TAKE))}."
