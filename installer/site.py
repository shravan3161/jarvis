"""Puts together the whole website: the page to install from, the app for the browser, and the setup file for Windows.

    python site.py {folder of Jarvis} {folder with the setup file} {folder for the result}

The result can be put on any web space as it is, also below a domain. It looks into every file first, as check.py does with the setup, and stops when something in it doesn't belong there."""
import json
import re
import shutil
import sys
from pathlib import Path

import check

HERE = Path(__file__).resolve().parent
KINDS = {".html", ".css", ".js", ".png", ".woff2", ".txt", ".webmanifest", ".exe", ""}
NOT_ONLINE = {"READ ME.md", "_headers"}
FILLED = "index.html"


def headers(text):
    """The rules of the app, for the app in its own folder. Those for every page hold for all of them already."""
    everywhere, *rest = re.split(r"(?m)^(?=/)", text)[1:]
    return everywhere + "".join("/app" + rule for rule in rest) + "\n/\n  Cache-Control: no-cache\n"


def wrong_in(folder):
    names, found = check.makers(), []
    for file in sorted(f for f in folder.rglob("*") if f.is_file()):
        name, content = file.relative_to(folder).as_posix(), file.read_bytes()
        if file.suffix not in KINDS or (not file.suffix and file.name not in ("_headers", ".nojekyll")):
            found.append(f"{name} is a kind of file that doesn't belong online")
        if file.suffix == ".exe":
            found += [f"{name}: {line}" for line in check.look(file)[0]]
            continue
        found += [f"{name} has something in it that looks like {kind}" for kind, pattern in check.KEYS.items() if re.search(pattern, content)]
        found += [f"{name} names a folder of a user"] if re.search(check.FOLDER, content) else []
        found += [f"{name} names whoever built it"] if names.search(content) else []
    return found


def main():
    jarvis, setups, target = (Path(a).resolve() for a in sys.argv[1:4])
    version = re.search(r'__version__ = "(\d+\.\d+\.\d+)"', (jarvis / "jarvis" / "__init__.py").read_text("utf-8"))[1]
    setup = setups / f"Jarvis-Setup-{version}.exe"
    if not setup.is_file():
        sys.exit(f"{setup} is missing. Run build.py first.")
    if target.exists() and any(target.iterdir()) and not (target / ".nojekyll").is_file():
        sys.exit(f"{target} has something else in it. Choose an empty folder.")
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(jarvis / "site", target)
    shutil.copytree(jarvis / "app", target / "app", ignore=lambda _, names: NOT_ONLINE & set(names))
    shutil.copy(setup, target)
    load = sum(p["size"] for p in json.loads((HERE / "pieces.json").read_text("utf-8"))) >> 20
    page = (target / FILLED).read_text("utf-8")
    for name, value in {"setup": setup.name, "version": version, "size": f"{setup.stat().st_size / 1048576:.1f} MB", "load": str(round(load, -1))}.items():
        assert "{" + name + "}" in page, name
        page = page.replace("{" + name + "}", value)
    (target / FILLED).write_text(page, "utf-8", newline="\n")
    (target / "_headers").write_text(headers((jarvis / "app" / "_headers").read_text("utf-8")), "utf-8", newline="\n")
    (target / ".nojekyll").touch()                      # GitHub would leave out files that begin with _
    if wrong := wrong_in(target):
        shutil.rmtree(target)
        sys.exit("The website has been removed again:\n  " + "\n  ".join(wrong))
    files = [f for f in target.rglob("*") if f.is_file()]
    print(f"{target}: {len(files)} files, {sum(f.stat().st_size for f in files) >> 10} KB, Jarvis {version}")


if __name__ == "__main__":
    main()
