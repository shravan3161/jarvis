"""Makes one file that sets Jarvis up on another Windows 11 PC: Jarvis-Setup-{version}.exe

    python build.py {folder of Jarvis} {folder for the result} [{another pieces.json, for a trial}]

It needs Python and the C# compiler that every Windows has (.NET Framework 4.8), and loads nothing. What the file loads later on the other PC stands in pieces.json, which pieces.py makes
from requirements.txt. At the end it looks into the finished file (check.py) and removes it when there is anything in it that doesn't belong there."""
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import check

HERE = Path(__file__).resolve().parent
COMPILER = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
LICENCE = "Made for private use, and not for earning money."
NOTE = "Send this with the file.txt"


def own_files(jarvis):
    """Everything in the folder of the program, so that nothing is forgotten. A kind of file that check.py doesn't know stops the build, so nothing gets in by mistake either."""
    return sorted(f for f in (jarvis / "jarvis").rglob("*") if f.is_file() and "__pycache__" not in f.parts)


def not_listed(jarvis, pieces):
    """The lines of requirements.txt for which pieces.json has no package in that version."""
    here = {(re.sub(r"[-_.]+", "-", p["name"]).lower(), p["version"]) for p in pieces}
    wanted = re.findall(r"^([A-Za-z0-9._-]+)==([^\s;]+)", (jarvis / "requirements.txt").read_text("utf-8"), re.MULTILINE)
    return [f"{name}=={version}" for name, version in wanted if (re.sub(r"[-_.]+", "-", name).lower(), version) not in here]


def plain(text):
    """README.md for a person whose Windows can't open such a file: headings without #, no stars and backticks, a row of a table as "left: right", a dot for each point of a list.
    The part about other devices is about folders that a Jarvis from the setup doesn't have."""
    text, lines = re.sub(r"^## Jarvis on other devices\n.*?(?=^## )", "", text, flags=re.MULTILINE | re.DOTALL), []
    for line in text.splitlines():
        if re.fullmatch(r"[\s|:\-]*-[\s|:\-]*", line) and "|" in line:
            continue                                                                # the line below the head of a table
        code = []                                                                   # what is between backticks stays as it is
        line = re.sub(r"`([^`]+)`", lambda m: code.append(m[1]) or f"\0{len(code) - 1}\0", line)
        if line.startswith("|"):
            left, *rest = [cell.strip() for cell in line.strip().strip("|").split("|")]
            line = ": ".join(part for part in (left, ", ".join(cell for cell in rest if cell)) if part)
        line = re.sub(r"^#+\s*", "", line)
        line = re.sub(r"^(\s*)[-*]\s+", r"\1• ", line)
        line = re.sub(r"\*\*(.+?)\*\*|(?<!\w)\*(?!\s)(.+?)\*(?!\w)", lambda m: m[1] or m[2], line)
        line = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: m[1] if m[1] == m[2] else f"{m[1]} ({m[2]})", line)
        lines.append(re.sub(r"\0(\d+)\0", lambda m: code[int(m[1])], line))
    return "\n".join(lines) + "\n"


def licences(version, pieces, own):
    """own: the names of the files that come from the folder of Jarvis."""
    of_others = ["    " + name.replace("/", "\\") for name in own if re.fullmatch(check.LICENCES_OF_OTHERS, name)]
    lines = [f"Jarvis {version}", LICENCE, "",
             *(["Others have made some parts of it, such as the letters of its window. Their licences:", *of_others, ""] if of_others else []),
             "Jarvis uses the following. None of it is in the setup file: each piece is loaded from the address of its maker, under the licence of its maker.", ""]
    said = set()
    for p in pieces:
        title = f"{p['name']} {p['version']}".strip()
        if title not in said:
            said.add(title)
            size = sum(q["size"] for q in pieces if (q["name"], q["version"]) == (p["name"], p["version"]))
            lines += [title, f"    Licence: {p['licence']}", f"    {p['page']}", f"    {size / 1048576:.1f} MB from {p['url'].split('/')[2]}", ""]
    return "\n".join(lines)


def main():
    jarvis, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    pieces = json.loads(Path(sys.argv[3] if len(sys.argv) > 3 else HERE / "pieces.json").read_text("utf-8"))
    if missing := not_listed(jarvis, pieces):
        sys.exit(f"pieces.json doesn't know {', '.join(missing)}. Run pieces.py first.")
    version = re.search(r'__version__ = "(\d+\.\d+\.\d+)"', (jarvis / "jarvis" / "__init__.py").read_text("utf-8"))[1]
    work = target / "parts"
    work.mkdir(parents=True, exist_ok=True)
    own = {f.relative_to(jarvis).as_posix(): f.read_bytes() for f in own_files(jarvis)}
    texts = {"LICENCES.txt": licences(version, pieces, own), "Read me.txt": plain((jarvis / "README.md").read_text("utf-8"))}
    with zipfile.ZipFile(work / "jarvis.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as packed:
        for name, content in [*own.items(), *((name, text.replace("\n", "\r\n").encode("utf-8-sig")) for name, text in texts.items())]:
            packed.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), content, zipfile.ZIP_DEFLATED)       # the same files always make the same zip
    (work / "version.txt").write_text(version, "utf-8")
    keys = ("kind", "name", "version", "licence", "page", "file", "url", "size", "sha256", "unpacked")
    (work / "pieces.txt").write_text("".join("\t".join(str(p[k]) for k in keys) + "\n" for p in pieces), "utf-8", newline="\n")
    (work / "Version.cs").write_text(f'[assembly: System.Reflection.AssemblyVersion("{version}.0")]\n[assembly: System.Reflection.AssemblyFileVersion("{version}.0")]\n', "utf-8")
    exe = target / f"Jarvis-Setup-{version}.exe"
    exe.unlink(missing_ok=True)
    done = subprocess.run([str(COMPILER), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/warn:4", "/warnaserror+", "/nowarn:0649,0169", "/utf8output", f"/out:{exe}",
                           f"/win32icon:{jarvis / 'jarvis' / 'ui' / 'jarvis.ico'}", f"/win32manifest:{HERE / 'source' / 'app.manifest'}",
                           *(f"/resource:{work / name},{name}" for name in ("jarvis.zip", "version.txt", "pieces.txt")),
                           *(f"/reference:{name}.dll" for name in ("System.Core", "System.Drawing", "System.Windows.Forms", "System.IO.Compression")),
                           str(work / "Version.cs"), *map(str, sorted((HERE / "source").glob("*.cs")))], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=work)
    if done.returncode:
        sys.exit("The compiler says:\n" + "\n".join((done.stdout + done.stderr).splitlines()[:40]))
    wrong, count, size = check.look(exe, jarvis)
    if wrong:
        exe.unlink()
        sys.exit("The file has been removed again:\n  " + "\n  ".join(wrong))
    shutil.rmtree(work)
    shutil.copy(HERE / NOTE, target / NOTE)
    print(f"{exe}: {size >> 10} KB, Jarvis {version} in {count} files; {len(pieces)} pieces with {sum(p['size'] for p in pieces) >> 20} MB are loaded later.")


if __name__ == "__main__":
    main()
