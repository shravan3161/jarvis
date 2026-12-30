"""Runs Jarvis on a Windows machine of GitHub and lists its flaws. The workflow jarvis-checkup.yml calls it:

    checkup.py models           fetches the speech models that installer/models.json names, and checks each one
    checkup.py check OUT        runs `python -m jarvis --check`
    checkup.py start OUT        starts the real Jarvis with its window, waits for the page, and shows its logs if none comes
    checkup.py animations       switches on the animations of Windows, which a server has off and a PC has on
    checkup.py tests N OF OUT   runs one share of all test files, each in a process of its own
    checkup.py report OUT       puts the results together as Markdown. The exit code is 1 if there are flaws.

It never uses a real key: the tests bring their own stand-ins for Claude and ElevenLabs.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
LONGEST_FILE = 40 * 60      # seconds. A single test already ends itself earlier (tests/limits.py).
LINES_IN_LOG = 25           # of what pytest says about a failed test
LONGEST_START = 100         # seconds. After 60, Jarvis itself writes down what it is doing.
LINES_PRINTED = 8           # of what the test itself has printed, such as what it has measured
MOST_SHOWN = 60             # GitHub cuts a summary off at 1 MB
# A machine of GitHub has no key and no sound, so these lines of --check say nothing about Jarvis.
ONLY_HERE = ("Key", "Microphone", "Loudspeaker")
# Tests that fail here for a reason that has been looked into and isn't Jarvis. The report still names them, but doesn't count them.
NO_SECOND_DESKTOP = "WebView2 opens no window on a second desktop of Windows here. The start check shows that it opens on the usual one"
TOO_FAST = "this machine reads the file sooner than the test looks"
KNOWN_HERE = {
    "test_with_windows::test_c23_opened_as_windows_does": NO_SECOND_DESKTOP,
    "test_with_windows::test_out_of_the_way_it_rests_and_comes_back_large[False]": NO_SECOND_DESKTOP,
    "test_with_windows::test_out_of_the_way_it_rests_and_comes_back_large[True]": NO_SECOND_DESKTOP,
    "test_reading::test_g05c_a_stop[photo.jpg]": TOO_FAST,
    "test_reading::test_g05c_a_picture_that_takes_too_long": TOO_FAST,
    "test_window::test_f20_the_message_box": NO_SECOND_DESKTOP,
    "test_window::test_f18_a_reminder_while_minimised[heard]": NO_SECOND_DESKTOP,
    "test_window::test_f18_a_reminder_while_minimised[not heard]": NO_SECOND_DESKTOP,
    "test_window::test_f14_how_much_it_uses": "without a graphics chip the processor has to draw the window",
    "test_tools::test_d11_an_ordinary_input[<a href='https://example.com/'>here</a>]": "the '/a' in it is a real folder here, D:\\a",
    "test_setup::test_without_a_window[J4]": "it wants a user who is no administrator, and here everything runs as one",
    "test_desk_look::test_the_traffic_is_the_one_that_psutil_counts": "a machine of Azure has two network cards for the same traffic, and psutil lists only one",
}
CHECK_LINE = re.compile(r"(OK|PROBLEM|NOT CHECKED)\s+(.{20})(.*)")


def test_files() -> list[Path]:
    return sorted(TESTS.glob("test_*.py"))


def share(number: int, of: int) -> list[Path]:
    """Share `number` (from 1) of the test files. The largest go first, each to the share that has least so far."""
    shares: list[list[Path]] = [[] for _ in range(of)]
    sizes = [0] * of
    for file in sorted(test_files(), key=lambda f: (-f.stat().st_size, f.name)):
        least = sizes.index(min(sizes))
        shares[least].append(file)
        sizes[least] += file.stat().st_size
    return shares[number - 1]


def fetch_models() -> int:
    for model in json.loads((ROOT / "installer" / "models.json").read_text(encoding="utf-8")):
        file = ROOT / "models" / model["file"]
        if not file.exists():
            file.parent.mkdir(parents=True, exist_ok=True)
            print("fetching", model["file"], flush=True)
            urllib.request.urlretrieve(model["url"], file)
        with file.open("rb") as content:
            if hashlib.file_digest(content, "sha256").hexdigest() != model["sha256"]:
                file.unlink()
                sys.exit(f"{model['file']} isn't the file that models.json describes.")
    return 0


def run_check(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "JARVIS_DRY_RUN": "1", "JARVIS_HIDDEN": "1", "JARVIS_DATA_DIR": str(out.resolve() / "root"), "PYTHONUTF8": "1"}
    try:
        done = subprocess.run([sys.executable, "-m", "jarvis", "--check"], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=600)
        text = done.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as late:
        text = (late.stdout or b"").decode("utf-8", "replace") + "\nPROBLEM      The check itself    It hadn't ended after ten minutes.\n"
    print(text)
    (out / "check.txt").write_text(text, encoding="utf-8")
    return 0


def page_at(port: int) -> str:
    """What the page of Jarvis's window says about itself, or nothing while there is none."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as answer:
            return ", ".join(repr(page["title"][:40]) for page in json.load(answer) if page["type"] == "page")
    except (OSError, ValueError):
        return ""


def start(out: Path) -> int:
    """Once hidden, as the tests do it, and once as the owner sees it."""
    import psutil

    failed = 0
    for port, hidden in ((9333, "1"), (9334, "0")):
        root = out.resolve() / f"start-{port}"
        root.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "JARVIS_DRY_RUN": "1", "JARVIS_HIDDEN": hidden, "JARVIS_DATA_DIR": str(root), "JARVIS_BASE_URL": "http://127.0.0.1:9", "PYTHONPATH": str(TESTS / "quiet"),
               "JARVIS_AUDIO_IN": str(root / "in.wav"), "JARVIS_AUDIO_OUT": str(root / "out.wav"),
               "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={port}"}
        began, page = time.monotonic(), ""
        with (root / "errors.txt").open("wb") as errors:
            jarvis = subprocess.Popen([sys.executable, "-m", "jarvis"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=errors, stderr=errors)
            while not page and jarvis.poll() is None and time.monotonic() - began < LONGEST_START:
                time.sleep(0.5)
                page = page_at(port)
            seconds = time.monotonic() - began
            how = "hidden" if hidden == "1" else "shown"
            print(f"{'OK' if page else 'PROBLEM'}: the window ({how}) has {f'a page, titled {page},' if page else 'no page'} after {seconds:.0f} s, exit code {jarvis.poll()}")
            children = psutil.Process(jarvis.pid).children(recursive=True) if jarvis.poll() is None else []
            if not page:
                failed = 1
                for each in children:
                    print("   process", each.pid, " ".join(each.cmdline())[:700])
            for each in children:
                each.kill()
            jarvis.kill()
            jarvis.wait()
        if not page:
            for file in (root / "errors.txt", *sorted((root / "data" / "logs").glob("*"))):
                print(f"--- {file.name}\n{file.read_text(encoding='utf-8', errors='replace')[-12_000:]}")
    return failed


def animations() -> int:
    import ctypes

    ask, change, is_on = 0x1042, 0x1043, ctypes.c_int()
    settings = ctypes.windll.user32.SystemParametersInfoW
    settings(ask, 0, ctypes.byref(is_on), 0)
    print("they were", "on" if is_on.value else "off")
    settings(change, 0, ctypes.c_void_p(1), 3)
    settings(ask, 0, ctypes.byref(is_on), 0)
    print("they are", "on" if is_on.value else "off")
    return 0


def run_tests(number: int, of: int, out: Path) -> int:
    """A file that crashes, or never ends, takes no other file with it."""
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for file in share(number, of):
        with (out / f"{file.stem}.txt").open("wb") as output:
            command = [sys.executable, "-m", "pytest", "-q", "-o", "junit_logging=system-out", f"--junitxml={out / file.stem}.xml", str(file)]
            try:
                code = subprocess.run(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, timeout=LONGEST_FILE).returncode
                ended = f"exit code {code & 0xFFFFFFFF:#x}"
            except subprocess.TimeoutExpired:
                ended = f"stopped after {LONGEST_FILE // 60} minutes"
        (out / f"{file.stem}.end").write_text(ended, encoding="utf-8")
        print(f"{file.name}: {ended}", flush=True)
        for test, part, printed in failures(out / f"{file.stem}.xml"):
            print(f"    FAILED {test}: {first_line(part)}", flush=True)
            for line in (part.text or "").strip().splitlines()[-LINES_IN_LOG:]:
                print("        " + (line if len(line) < 500 else f"{line[:300]} ... {line[-190:]}"), flush=True)
            for line in printed.strip().splitlines()[-LINES_PRINTED:]:
                print(f"        printed: {line[:1500]}", flush=True)
    return 0


def failures(results: Path) -> list[tuple[str, ET.Element, str]]:
    """The tests that failed, for the log of a part: it can be read before the other parts have ended."""
    if not results.exists():
        return []
    cases = ET.parse(results).getroot().iter("testcase")
    return [(case.get("name", ""), part, case.findtext("system-out") or "") for case in cases for part in case if part.tag in ("failure", "error")]


def first_line(part: ET.Element) -> str:
    message = part.get("message") or part.text or part.tag
    if message == "collection failure":     # pytest says why only in the text, in its last line that begins with E
        whys = [line[1:].strip() for line in (part.text or "").splitlines() if line.startswith("E ")]
        message = f"The file can't be loaded: {whys[-1]}" if whys else message
    lines = message.strip().splitlines()
    return lines[0][:300] if lines else part.tag


def quoted(text: str) -> str:
    return "`" + text.replace("`", "'") + "`"


def missing_from_groups() -> list[str]:
    groups = (TESTS / "run_groups.py").read_text(encoding="utf-8")
    return [file.name for file in test_files() if f'"{file.name}"' not in groups]


def report(out: Path) -> int:
    check = next(iter(out.rglob("check.txt")), None)
    lines = [m.groups() for m in map(CHECK_LINE.match, check.read_text(encoding="utf-8").splitlines()) if m] if check else []
    problems = [(name.strip(), found) for status, name, found in lines if status == "PROBLEM" and name.strip() not in ONLY_HERE]
    if not lines:
        problems = [("The check itself", "It has printed no results.")]

    results = {file.stem: file for file in out.rglob("test_*.xml")}
    ends = {file.stem: file.read_text(encoding="utf-8") for file in out.rglob("test_*.end")}
    passed = skipped = failed = 0
    reasons: dict[str, list[str]] = {}
    skips: dict[str, int] = {}
    broken: list[str] = []
    known: list[str] = []
    for file in test_files():
        if file.stem not in results:
            broken.append(f"{quoted(file.name)}: {ends.get(file.stem, 'never ran')}, no results")
            continue
        for case in ET.parse(results[file.stem]).getroot().iter("testcase"):
            bad = [part for part in case if part.tag in ("failure", "error")]
            skip = case.find("skipped")
            name = f"{file.stem}::{case.get('name')}"
            if bad and name in KNOWN_HERE:
                known.append(f"{quoted(name)} failed: {KNOWN_HERE[name]}")
            elif bad:
                failed += 1
                reasons.setdefault(first_line(bad[0]), []).append(name)
            elif skip is not None:
                skipped += 1
                skips[first_line(skip)] = skips.get(first_line(skip), 0) + 1
            else:
                passed += 1

    flaws = len(problems) + len(broken) + len(reasons)
    page = ["# Jarvis checkup", "", f"**{flaws} flaws.** Tests: {passed} passed, {failed} failed, {skipped} skipped.", ""]
    if problems:
        page += ["## Jarvis's own check", "", *(f"- **{name}**: {found}" for name, found in problems), ""]
    if broken:
        page += ["## Test files that crashed or never ended", "", *(f"- {line}" for line in broken), ""]
    if reasons:
        page += ["## Failed tests, by reason", "", "A machine of GitHub is slower than a PC and has no sound or graphics chip, so read the reason before blaming Jarvis.", ""]
        ordered = sorted(reasons.items(), key=lambda item: -len(item[1]))
        for reason, tests in ordered[:MOST_SHOWN]:
            more = f" and {len(tests) - 5} more" if len(tests) > 5 else ""
            page.append(f"- {quoted(reason)}  \n  {', '.join(map(quoted, tests[:5]))}{more}")
        if len(ordered) > MOST_SHOWN:
            page.append(f"- and {len(ordered) - MOST_SHOWN} more reasons, in the files of this run")
        page.append("")
    forgotten = missing_from_groups()
    if forgotten or skips or known:
        page += ["## Not counted as flaws", ""]
        if forgotten:
            page.append(f"- `run_groups.py` leaves out {len(forgotten)} test files: {', '.join(map(quoted, forgotten))}")
        page += [f"- {line}" for line in known]
        page += [f"- skipped {count}: {quoted(reason)}" for reason, count in skips.items()]
    print("\n".join(page))
    return 1 if flaws else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")     # type: ignore[union-attr]
    match sys.argv[1:]:
        case ["models"]:
            sys.exit(fetch_models())
        case ["check", folder]:
            sys.exit(run_check(Path(folder)))
        case ["start", folder]:
            sys.exit(start(Path(folder)))
        case ["animations"]:
            sys.exit(animations())
        case ["tests", number, of, folder]:
            sys.exit(run_tests(int(number), int(of), Path(folder)))
        case ["report", folder]:
            sys.exit(report(Path(folder)))
    sys.exit(__doc__)
