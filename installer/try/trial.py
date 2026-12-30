"""The checks J1 to J26 of FEATURE-7-INSTALL.md, in the make-believe world of world.py.

    python world.py toys          first, once: four versions of a toy that is set up in seconds
    python trial.py               every check that needs only the toy
    python trial.py J5 J12        some of them
    python world.py real          first, once: the real parts, put together again from what is installed here
    python trial.py R3 R8 ...     the checks with the real Jarvis (names with an R; the last argument of `real` is its setup file)"""
import ctypes
import gzip
import json
import os
import re
import subprocess
import sys
import time
import traceback
import zipfile
from contextlib import contextmanager
from pathlib import Path

import world
from world import INSTALLER, JARVIS, SOURCES, TRIAL, Desktop, Profile, Window, server, shortcut, user, wipe

sys.path.insert(0, str(INSTALLER))
import check

EXE = {v: SOURCES / f"toy/out/Jarvis-Setup-{v}.exe" for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0")}
KEY = "made-up-key-of-the-trial-0123456789"
OWN = {".env": f"ANTHROPIC_API_KEY={KEY}\n", "data/memory.json": '{"facts": ["दूध लाना है"]}', "data/reminders.json": "[]", "data/settings.json": '{"voice": true}', "data/logs/jarvis.log": "a line\n",
       "skills/one/skill.py": "print(1)\n", "skills/one/__pycache__/skill.pyc": "x"}
PICTURES = TRIAL / "pictures"
TAB, ENTER, ESCAPE, SPACE = 9, 13, 27, 32
mirror = desktop = None


def plant(folder, files=OWN):
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, "utf-8")


def own(folder):
    """What Jarvis knows, byte for byte."""
    return {name: (folder / name).read_bytes() if (folder / name).is_file() else None for name in OWN}


def right(result, *texts, code=0):
    got, said = result
    assert got == code, f"code {got} instead of {code}: {said[-1500:]}"
    for text in texts:
        assert text in said, f"{text!r} isn't in: {said[-1500:]}"
    assert KEY not in said
    return said


def profile(name, version=None, with_own=False):
    """A new person, who may have a version of the toy and something that it knows."""
    mirror.forget()
    p = Profile(name, mirror)
    if version:
        right(p.run(EXE[version]))
        assert p.version() == version, p.which()
        if with_own:
            plant(p.program)
        mirror.forget()
    return p


def is_silent(p):
    """J18: the key stands in none of the places where the setup writes or asks."""
    assert KEY not in p.log.read_text("utf-8", errors="replace") and not any(KEY in note["headers"] + note["path"] for note in mirror.asked)


def shows_right(w, name, percent=None):
    """Everything on the page is inside the window, and nothing lies on something else but what is a part of it, such as the headings of a list."""
    w.picture(PICTURES / f"{name}.png")
    size = ctypes.wintypes.RECT()
    w.desktop.do(lambda: user.GetClientRect(ctypes.wintypes.HWND(w.window), ctypes.byref(size)))
    parts = [(h, t, r) for h, t, r in w.parts() if r[2] > r[0]]
    for _, text, (left, top, right_, bottom) in parts:
        assert left >= 0 and top >= 0 and right_ <= size.right and bottom <= size.bottom, f"{name}: {text!r} reaches out of the window: {(left, top, right_, bottom)} in {(size.right, size.bottom)}"
    for n, (one, text, a) in enumerate(parts):
        for two, other, b in parts[n + 1:]:
            if a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]:
                continue
            assert w.desktop.do(lambda: user.IsChild(ctypes.wintypes.HWND(one), ctypes.wintypes.HWND(two))), f"{name}: {text[:60]!r} {a} lies on {other[:60]!r} {b}"


def names_of(folder):
    try:
        return sorted(os.listdir(folder))
    except OSError:
        return None


def owners_places():
    """Names only: what is on the real desktop, in the real start menu, Startup and Programs, and which programs Windows lists for this user."""
    import winreg
    app = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall") as key:
        listed = [winreg.EnumKey(key, n) for n in range(winreg.QueryInfoKey(key)[0])]
    return [names_of(f) for f in (Path.home() / "Desktop", app, app / "Startup", Path(os.environ["LOCALAPPDATA"]) / "Programs")] + [listed]


# ---------------------------------------------------------------------------------------------------------------- the file itself

def J1():
    """Only what belongs in it, and the check finds what doesn't (also J25)."""
    wrong, count, size = check.look(EXE["1.0.0"], SOURCES / "toy/1.0.0")
    assert not wrong and size < 5 << 20 and count == 6, (wrong, count, size)
    place = TRIAL / "users"
    place.mkdir(exist_ok=True)
    name = os.environ["USERNAME"]
    for inside, content, outside, reason in (
            ("data/memory.json", b"{}", b"", "doesn't belong"), ("jarvis/.env", b"A=1", b"", "doesn't belong"), ("tests/test_a.py", b"", b"", "doesn't belong"), ("jarvis/logs/a.py", b"", b"", "doesn't belong"),
            ("jarvis/a.py", b'KEY = "sk-ant-' + b"api03-abcdefghij0123456789" + b'"', b"", "a key of Anthropic"), ("jarvis/a.py", b"# written by " + name.upper().encode(), b"", "a name of whoever built it"),
            ("jarvis/a.py", b"", ("C:\\Users\\" + name + "\\x.pdb").encode("utf-16-le"), "a name of whoever built it"), ("jarvis/a.py", b"", b"C:\\Users\\somebody\\x.pdb", "a folder of a user"),
            ("jarvis/a/b.json.gz", gzip.compress(b'"sk-ant-' + b"api03-abcdefghij0123456789" + b'"'), b"", "a key of Anthropic"), ("jarvis/a/b.json", b"{}", b"", "doesn't belong"),
            ("jarvis/a/a-LICENSE.txt", b"someone@gmail.com", b"", None), ("jarvis/a/b-c.css", b"", b"", None),
            ("jarvis/a.py", b"mail = 'someone@gmail.com'", b"", "an e-mail address"), ("jarvis/a.py", b"x = 'C:/Users/somebody/a'", b"", "a folder of a user")):
        bad = place / "bad.exe"
        with zipfile.ZipFile(place / "bad.zip", "w") as z:
            z.writestr(inside, content)
        bad.write_bytes(b"MZ" + outside + b"\0" * 7 + (place / "bad.zip").read_bytes() + b"\0" * 100)
        found = check.look(bad)[0]
        assert any(reason in line for line in found) if reason else not found, (inside, content, outside, found)
    text = zipfile.ZipFile(__import__("io").BytesIO(EXE["1.0.0"].read_bytes()[slice(*check.packed(EXE["1.0.0"].read_bytes()))])).read("Read me.txt").decode("utf-8-sig")
    assert text == "Jarvis\r\n\r\nA toy with a*b.\r\n\r\nSay: It does\r\nhello: nothing\r\n\r\n• one point\r\n", repr(text)


def J22():
    """No path is longer than 240 characters, with a user name of 20."""
    longest = max(json.loads((INSTALLER / "pieces.json").read_text("utf-8")), key=lambda p: p["longest"])
    path = len("C:\\Users\\") + 20 + len("\\AppData\\Local\\Programs\\Jarvis\\.new\\.venv\\Lib\\site-packages\\") + longest["longest"]
    assert path <= 240, path
    return f"{path} characters, in {longest['name']}"


# ---------------------------------------------------------------------------------------------------------------- without a window

def J4():
    """An empty profile: the folder, two icons, one entry, and nothing else, neither here nor in the owner's own places."""
    assert not ctypes.windll.shell32.IsUserAnAdmin()
    before = owners_places()
    p = profile("new")
    right(p.run(EXE["1.0.0"]))
    assert owners_places() == before
    assert p.which() == f"1.0.0|1.0|1.0|{3 << 20}|{p.program / '.venv'}", p.which()
    outside = set(p.tree(None, "AppData/Local/Programs/Jarvis/", "registry"))
    assert outside == {"Desktop/Jarvis.lnk", "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Jarvis.lnk", "AppData/Local/Temp/Jarvis-setup.log"}, outside
    assert sorted(os.listdir(p.program)) == [".venv", "LICENCES.txt", "Read me.txt", "jarvis", "models", "python", "setup"], os.listdir(p.program)
    files = p.tree(p.program)
    assert not [n for n in files if "not wanted" in n or n.endswith(("alpha.exe", "Doc/index.html", "setup.py")) or "/pip/" in n]
    for name in ("python/msvcp140_1.dll", ".venv/COPYING-alpha", ".venv/Lib/site-packages/gamma-3.0.dist-info/METADATA", ".venv/Lib/site-packages/alpha/deep/deep/deep/deep/deep/deep/file.txt"):
        assert name in files, name
    keys = p.registry()
    entry = keys.pop(r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Jarvis")
    assert all(not values for values in keys.values()), keys
    assert entry["DisplayName"] == "Jarvis" and entry["DisplayVersion"] == "1.0.0" and "Publisher" not in entry and entry["UninstallString"] == f'"{p.program}\\setup\\Jarvis setup.exe" --remove', entry
    J26(p)


def J26(p=None):
    """Both icons start this Jarvis and carry the identity of its window."""
    p = p or profile("icons", "1.0.0")
    identity = re.search(r'^APP_ID = "([^"]+)"', (JARVIS / "jarvis/ui/window.py").read_text("utf-8"), re.M)[1]
    for place in (p.desktop, p.menu):
        program, arguments, folder, icon, carried = shortcut(place / "Jarvis.lnk")
        assert (program, arguments, folder, carried) == (str(p.program / ".venv/Scripts/pythonw.exe"), "-m jarvis", str(p.program), identity), (program, arguments, folder, carried)
        assert icon == f"{p.program}\\jarvis\\ui\\jarvis.ico,0" and Path(icon[:-2]).is_file(), icon


def J5():
    """A wrong byte: the part isn't used."""
    p = profile("wrong")
    mirror.faults["alpha"] = "wrong"
    right(p.run(EXE["1.0.0"]), "PROBLEM: alpha 1.0 isn't what it should be, so it wasn't used. Nothing was changed.", code=1)
    assert names_of(p.program) in (None, []) and not (p.desktop / "Jarvis.lnk").exists(), names_of(p.program)
    mirror.forget()
    right(p.run(EXE["1.0.0"]))
    mirror.forget()
    mirror.faults["alpha"] = "wrong"
    right(p.run(EXE["1.1.0"]), "alpha 2.0 isn't what it should be, so it wasn't used. Your Jarvis 1.0.0 is as it was.", code=1)
    assert p.version() == "1.0.0"


def J6():
    """The connection breaks in the middle: the second try loads only the rest."""
    p = profile("broken")
    whole = sum(f.stat().st_size for name, f in mirror.files.items() if "alpha-2.0" not in name)
    mirror.faults["one.bin"] = ("cut", 1_000_000)
    right(p.run(EXE["1.0.0"]), "PROBLEM: The connection was lost while A small model was loading. What is already here is kept.", code=1)
    assert names_of(p.program) in (None, []), names_of(p.program)
    first, tries = mirror.sent(), len([n for n in mirror.asked if "one.bin" in n["path"]])
    assert tries == 4, tries
    mirror.faults.clear()
    right(p.run(EXE["1.0.0"]))
    assert mirror.sent() == whole and [n["from"] for n in mirror.asked if "one.bin" in n["path"]][-1] == 1_000_000, (first, mirror.sent(), whole)
    assert not p.loaded.exists()
    return f"{first >> 10} KB in the first try, {(whole - first) >> 10} KB in the second"


def J7():
    """A part is gone, or its server is busy."""
    p = profile("gone")
    mirror.faults["beta"] = "gone"
    right(p.run(EXE["1.0.0"]), "PROBLEM: beta 1.0 is no longer where it was. This setup file is too old for it.", "Nothing was changed.", code=1)
    assert names_of(p.program) in (None, []), names_of(p.program)
    mirror.faults["beta"] = "busy"
    right(p.run(EXE["1.0.0"]), "files.example.com doesn't hand out beta 1.0 at the moment (it answers 503).", code=1)
    assert names_of(p.program) in (None, []), names_of(p.program)


def J9():
    """Too little space, another Windows, another processor: said before anything is loaded."""
    p = profile("full")
    for pretend, text in (("free=10", "There isn't enough room on drive C:. Setting up takes 0.1 GB, and 0.1 GB are free. Nothing was changed."), ("build=18363", "This PC has an old version of Windows 10. Update Windows, or use the Jarvis for the browser"),
                          ("arm=1", "This Jarvis is only made for PCs with an Intel or AMD processor, and this one has another kind."), ("webview=0", "Microsoft Edge WebView2. Get it from Microsoft, then press Try again.")):
        right(p.run(EXE["1.0.0"], "--pretend", pretend), text, code=1)
    assert not mirror.asked and not p.program.exists()
    right(p.run(EXE["1.0.0"], "--pretend", "build=19045"))                 # Windows 10 as it was last
    assert p.version() == "1.0.0"


def J10():
    """An update: only the changed part is loaded, and what Jarvis knows stays as it was."""
    p = profile("update", "1.0.0", True)
    before = own(p.program)
    right(p.run(EXE["1.1.0"]))
    assert mirror.loaded() == ["alpha-2.0-py3-none-any.whl"], mirror.loaded()
    assert p.which().startswith("1.1.0|2.0|1.0|") and own(p.program) == before, p.which()
    assert not (p.program / ".venv/Lib/site-packages/alpha-1.0.dist-info").exists() and not (p.program / ".old").exists() and not (p.program / ".new").exists()
    assert p.registry()[r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Jarvis"]["DisplayVersion"] == "1.1.0"
    is_silent(p)
    (p.desktop / "Jarvis.lnk").unlink()                     # the person doesn't want it there
    mirror.forget()
    right(p.run(EXE["1.3.0"]))
    assert not mirror.asked and p.version() == "1.3.0" and not (p.desktop / "Jarvis.lnk").exists() and (p.menu / "Jarvis.lnk").exists()


def open_toy(p):
    """The toy in a window, as its icon starts it."""
    command, env = p.start(exe="pythonw.exe")
    toy = desktop.start(command, p.program, env)
    began = time.monotonic()
    while not (p.program / "data/window.txt").is_file():
        assert time.monotonic() - began < 30 and toy.poll() is None, "the toy doesn't open"
        time.sleep(0.05)
    time.sleep(0.2)
    return toy


def close_toy(p, toy):
    handle = int((p.program / "data/window.txt").read_text().split()[0])
    desktop.do(lambda: user.PostMessageW(ctypes.wintypes.HWND(handle), 0x0010, 0, 0))
    assert toy.wait(15) == 7, "the toy didn't end by itself"


def J11(remove=False):
    """An update while Jarvis is open: it waits, and nobody ends Jarvis but the person."""
    p = profile("open", "1.0.0", True)
    before, toy = own(p.program), open_toy(p)
    setup = subprocess.Popen(p.command(EXE["1.1.0"], "--quiet", *(["--remove"] if remove else [])), stdout=subprocess.PIPE, text=True, encoding="utf-8")
    line = ""
    while "Jarvis is open" not in line:
        line = setup.stdout.readline()
        assert line, "it didn't notice"
    time.sleep(3)
    assert setup.poll() is None and toy.poll() is None and (p.program / "jarvis").is_dir()
    close_toy(p, toy)
    said = setup.communicate(timeout=60)[0]
    assert setup.returncode == 0, said
    assert own(p.program) == before and p.version() == ("no program" if remove else "1.1.0"), p.which()


def J16():
    """Removing while Jarvis is open: the same."""
    J11(remove=True)


def J12():
    """The setup is ended at each of its steps: afterwards there is the whole old one or the whole new one."""
    p = profile("ended", "1.0.0", True)
    before, versions = own(p.program), []
    for step in [*range(1, 10), -1, 10, 11, 12]:
        code, said = p.run(EXE["1.1.0"], "--stop-at", step)
        assert code not in (0, 1, 2), f"step {step}: code {code}, {said[-600:]}"
        versions.append(p.version())
        assert own(p.program) == before
        if versions[-1] == "1.1.0":
            assert step >= 10, step
            right(p.run(EXE["1.1.0"]))                      # setting up again tidies up what was left
            assert p.version() == "1.1.0" and not (p.program / ".old").exists() and not (p.program / ".new").exists()
            right(p.run(EXE["1.1.0"], "--remove"))
            right(p.run(EXE["1.0.0"]))
    assert versions == ["1.0.0"] * 10 + ["1.1.0"] * 3, versions
    # A Windows without transactions: then the next start of the setup puts it right.
    code, said = p.run(EXE["1.1.0"], "--one-by-one", "--stop-at", -1)
    halfway = p.version()
    p.run(EXE["1.1.0"], "--one-by-one", "--stop-at", 1)
    assert halfway != "1.0.0" and p.version() == "1.0.0" and own(p.program) == before, (halfway, p.version())
    right(p.run(EXE["1.1.0"], "--one-by-one"))
    assert p.version() == "1.1.0" and own(p.program) == before
    return f"{len(versions)} places"


def J13():
    """An older file over a newer Jarvis changes nothing."""
    p = profile("newer", "1.1.0", True)
    before = p.tree(p.program)
    right(p.run(EXE["1.0.0"]), "PROBLEM: This PC has Jarvis 1.1.0, and this file holds 1.0.0. Nothing was changed.", code=1)
    assert p.tree(p.program) == before and not mirror.asked


def J14():
    """Removing: what Jarvis knows stays, and a new setup finds it. Started like Windows does it, from Jarvis' own folder."""
    p = profile("removed", "1.0.0", True)
    before = own(p.program)
    from_folder = p.program / "setup/Jarvis setup.exe"
    done = subprocess.run(p.command(from_folder, "--remove", "--quiet"), capture_output=True, text=True, encoding="utf-8", cwd=TRIAL)
    assert done.returncode == 0, done.stdout
    began = time.monotonic()
    while "removed" not in p.log.read_text("utf-8").split("removing ")[-1]:
        assert time.monotonic() - began < 60, p.log.read_text("utf-8")[-800:]
        time.sleep(0.1)
    assert set(p.tree(p.program)) == set(OWN) and own(p.program) == before, sorted(p.tree(p.program))[:10]
    assert not (p.desktop / "Jarvis.lnk").exists() and not (p.menu / "Jarvis.lnk").exists() and not any("Uninstall\\Jarvis" in key for key in p.registry())
    is_silent(p)
    time.sleep(0.5)
    right(p.run(EXE["1.1.0"]))
    assert p.version() == "1.1.0" and own(p.program) == before


def J15():
    """Removing everything, also Startup's shortcut and its switch; but not what the person has put there or anywhere else."""
    p = profile("everything", "1.0.0", True)
    plant(p.home, {"Documents/letter.txt": "mine", "Desktop/other.txt": "mine too"})
    link(p.startup / "Jarvis.lnk", p.program / ".venv/Scripts/pythonw.exe", p.program)
    right(p.run(EXE["1.0.0"], "--remove", "--with-data"))
    left = set(p.tree(None, "registry", "AppData/Local/Temp"))
    assert not p.program.exists() and left == {"Documents/letter.txt", "Desktop/other.txt"}, left
    right(p.run(EXE["1.0.0"]))
    plant(p.program, {"my notes.txt": "mine"})
    link(p.startup / "Jarvis.lnk", TRIAL / "somewhere else/pythonw.exe", TRIAL)
    right(p.run(EXE["1.0.0"], "--remove", "--with-data"))
    assert set(p.tree(p.program)) == {"my notes.txt"} and (p.startup / "Jarvis.lnk").exists()


def link(file, program, folder):
    """A shortcut as anybody makes one. Every account of Windows has the folder for it."""
    file.parent.mkdir(parents=True, exist_ok=True)
    world.powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($args[0]); $s.TargetPath = $args[1]; $s.Arguments = '-m jarvis --minimized'; $s.WorkingDirectory = $args[2]; $s.Save()",
                     str(file), str(program), str(folder))
    assert file.is_file()


def an_older_one(p):
    old = p.drive / "my jarvis"
    plant(old, OWN | {"jarvis/__main__.py": "", "jarvis/paths.py": "", "data/webview/cache.bin": "x", "data/old.pack": "x"})
    return old


def J17():
    """Taking over what a Jarvis in a folder knows, or not."""
    p = profile("takes over")
    old = an_older_one(p)
    link(p.startup / "Jarvis.lnk", old / ".venv/Scripts/pythonw.exe", old)
    before = p.tree(old)
    right(p.run(EXE["1.0.0"], "--take-over"), "taken over: 5 of 5 files")
    wanted = {".env", "data/memory.json", "data/reminders.json", "data/settings.json", "skills/one/skill.py"}
    mine = p.tree(p.program, "jarvis/", "python/", ".venv/", "models/", "setup/", "LICENCES", "Read me")
    assert mine == {k: v for k, v in before.items() if k in wanted} and p.tree(old) == before, sorted(mine)
    program, arguments, folder, *_ = shortcut(p.startup / "Jarvis.lnk")
    assert (program, arguments, folder) == (str(p.program / ".venv/Scripts/pythonw.exe"), "-m jarvis --minimized", str(p.program))
    is_silent(p)
    p = profile("starts fresh")
    old = an_older_one(p)
    link(p.startup / "Jarvis.lnk", old / ".venv/Scripts/pythonw.exe", old)
    right(p.run(EXE["1.0.0"]))
    assert not any((p.program / name).exists() for name in ("data", ".env", "skills")) and p.tree(old) == before and shortcut(p.startup / "Jarvis.lnk")[2] == str(old)


def J17B():
    """What belongs to somebody else isn't offered. The owner is a made-up one here: a second account would need an administrator."""
    for stranger in ("my jarvis", "data", ".env", "skills"):
        p = profile("stranger")
        old = an_older_one(p)
        link(p.startup / "Jarvis.lnk", old / ".venv/Scripts/pythonw.exe", old)
        said = right(p.run(EXE["1.0.0"], "--take-over", "--pretend", f"stranger={stranger}"), "another Jarvis, which belongs to somebody else")
        assert "taken over" not in said and not any((p.program / name).exists() for name in ("data", ".env", "skills")), stranger
        assert shortcut(p.startup / "Jarvis.lnk")[2] == str(old)
    p = profile("one strange file")
    an_older_one(p)
    right(p.run(EXE["1.0.0"], "--take-over", "--pretend", "stranger=skill.py"), "it belongs to somebody else", "taken over: 4 of 5 files")
    assert not (p.program / "skills").exists() and (p.program / ".env").exists()
    p = profile("only a link")
    old = an_older_one(p)
    (old / "skills").rename(p.home / "elsewhere")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(old / "skills"), str(p.home / "elsewhere")], check=True, capture_output=True)
    right(p.run(EXE["1.0.0"], "--take-over"), "another Jarvis, which belongs to somebody else")
    assert not (p.program / "skills").exists() and (p.home / "elsewhere/one/skill.py").is_file()


def J23():
    """A second setup at the same time shows the first one."""
    p = profile("twice")
    w = Window(desktop, p.command(EXE["1.0.0"]))
    try:
        w.wait_for("Set up Jarvis 1.0.0")
        desktop.do(lambda: user.ShowWindow(ctypes.wintypes.HWND(w.window), 6))
        second = desktop.start(p.command(EXE["1.0.0"]), TRIAL)
        assert second.wait(20) == 1
        w.until(lambda: not user.IsIconic(ctypes.wintypes.HWND(w.window)), "the first window", 5)
        right(p.run(EXE["1.0.0"]), "PROBLEM: The setup is already running.", code=1)
        w.key(ESCAPE)
        assert w.process.wait(10) == 0
    finally:
        w.process.kill()


def E1():
    """The same version once more puts a damaged one right, and trusts nothing that is there."""
    p = profile("damaged", "1.0.0", True)
    before = own(p.program)
    (p.program / "python/python313.dll").write_bytes(b"broken")
    (p.program / ".venv/Lib/site-packages/beta/__init__.py").unlink()
    right(p.run(EXE["1.0.0"]))
    assert p.version() == "1.0.0" and len(mirror.loaded()) == 6 and own(p.program) == before, mirror.loaded()
    (p.program / ".venv/Lib/site-packages/beta/__init__.py").unlink()
    mirror.forget()
    right(p.run(EXE["1.1.0"]))
    assert mirror.loaded() == ["alpha-2.0-py3-none-any.whl", "beta-1.0-py3-none-any.whl"] and p.version() == "1.1.0", mirror.loaded()


def E2():
    """A new version that doesn't work on this PC doesn't get its place."""
    p = profile("weak", "1.0.0", True)
    right(p.run(EXE["1.2.0"]), "PROBLEM: Jarvis was put together, but it doesn't work on this PC: Voice: It makes no sound. Your Jarvis 1.0.0 is as it was.", code=1)
    assert p.version() == "1.0.0" and not (p.program / ".new").exists()
    p = profile("weak and new")
    right(p.run(EXE["1.2.0"]), "Voice: It makes no sound. Nothing was changed.", code=1)
    assert names_of(p.program) in (None, []), names_of(p.program)


def E3():
    """Stop while the new version gets its place, and a list of Windows that can't be written to: Jarvis is set up all the same, and nobody hears that nothing has changed."""
    p = profile("stops late", "1.0.0", True)
    before = own(p.program)
    code, said = p.run(EXE["1.1.0"], "--pretend", "stop=8")
    assert code != 0 and p.version() == "1.0.0" and not (p.program / ".new").exists(), said
    for step in (10, 11, 12):
        right(p.run(EXE["1.0.0"], "--remove"))
        right(p.run(EXE["1.0.0"]))
        said = right(p.run(EXE["1.1.0"], "--pretend", f"stop={step}"), "finished")
        assert p.version() == "1.1.0" and own(p.program) == before and "is as it was" not in said, step
    p = profile("no entry")
    with locked_list(p):
        said = right(p.run(EXE["1.0.0"]), "not done: the entry", "finished")
    assert p.version() == "1.0.0" and (p.menu / "Jarvis.lnk").exists() and "PROBLEM" not in said


@contextmanager
def locked_list(p):
    """The trial's own registry, in which nobody can add a program. Windows allows no other rights in such a registry, but this one: what lasts can't be put into a key that doesn't last."""
    api, registry, key = ctypes.WinDLL("advapi32"), ctypes.wintypes.HANDLE(), ctypes.wintypes.HANDLE()
    assert api.RegLoadAppKeyW(str(p.home / "registry"), ctypes.byref(registry), 0xF003F, 0, 0) == 0
    try:
        assert api.RegCreateKeyExW(registry, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", 0, None, 1, 0xF003F, None, ctypes.byref(key), None) == 0
        api.RegCloseKey(key)
        yield
    finally:
        api.RegCloseKey(registry)


# ---------------------------------------------------------------------------------------------------------------- with the window

def J2():
    """The pages up to Install: every part is named, and nobody has been asked for anything."""
    p = profile("looks")
    w = Window(desktop, p.command(EXE["1.0.0"]))
    try:
        w.wait_for("Set up Jarvis 1.0.0")
        shows_right(w, "1 needs")
        w.click("Next")
        w.wait_for("What is loaded")
        shows_right(w, "3 parts")
        parts = next(h for h, _, _ in w.parts() if desktop.do(lambda: class_of(h)).upper().find("LISTVIEW") >= 0)
        assert desktop.do(lambda: user.SendMessageW(parts, 0x1004, 0, 0)) == 6 and any("6 parts" in t for t in w.shown()), w.shown()
        assert any("“Hey Jarvis” may not be used to earn money. The built-in voice is under the GPL, version 3." in t for t in w.shown()), w.shown()
        time.sleep(2)
        assert not mirror.asked and not p.program.exists()
        w.click("Install")
        w.wait_for("Jarvis is ready")
        shows_right(w, "5 ready")
        assert mirror.asked
    finally:
        w.process.kill()


def class_of(handle):
    name = ctypes.create_unicode_buffer(200)
    user.GetClassNameW(ctypes.wintypes.HWND(handle), name, 200)
    return name.value


def J24():
    """All pages at 100, 150 and 200 percent, and the whole way with the keyboard only."""
    p = profile("keys")
    old = an_older_one(p)
    link(p.startup / "Jarvis.lnk", old / ".venv/Scripts/pythonw.exe", old)
    mirror.faults["one.bin"] = ("slow", 1_500_000)
    w = Window(desktop, p.command(EXE["1.0.0"], "--percent", 100, "--pretend", "memory=4"))
    try:
        w.wait_for("Set up Jarvis 1.0.0")
        shows_right(w, "100 1 needs")
        assert words_with_focus(w) == "Next"
        reach(w, "Put an icon on the desktop")
        w.key(SPACE)
        reach(w, "Next")
        w.key(ENTER)
        w.wait_for("Take over what Jarvis knows?")
        shows_right(w, "100 2 take over")
        assert any(t == "The old one starts with Windows. From now on the new one does." for t in w.shown())
        w.key(ENTER)
        w.wait_for("What is loaded")
        shows_right(w, "100 3 parts")
        reach(w, "Back")
        w.key(SPACE)
        w.wait_for("Take over what Jarvis knows?")
        w.key(ENTER)
        w.wait_for("What is loaded")
        w.key(ENTER)
        w.wait_for("Setting up Jarvis")
        w.wait_for("Loading ")
        shows_right(w, "100 4 loading")
        w.key(ESCAPE)
        w.wait_for("Stop setting up Jarvis?")
        shows_right(w, "100 4 stop")
        w.key(ENTER)
        w.wait_for("Setting up Jarvis")
        w.wait_for("Jarvis is ready", 90)
        shows_right(w, "100 5 ready")
        assert any("start menu" in t and "Your keys and everything Jarvis knew are there." in t for t in w.shown()), w.shown()
        reach(w, "Start Jarvis now")
        w.key(SPACE)
        reach(w, "Finish")
        w.key(ENTER)
        assert w.process.wait(10) == 0 and not (p.desktop / "Jarvis.lnk").exists() and p.version() == "1.0.0" and own(p.program)[".env"]
    finally:
        w.process.kill()


def words_with_focus(w):
    handle = w.focus()
    return next((t for h, t, _ in w.parts() if h == handle), None)


def reach(w, text):
    for _ in range(12):
        if words_with_focus(w) == text:
            return
        w.key(TAB)
    raise AssertionError(f"Tab doesn't get to {text!r}")


def pages(percent):
    """Every other page, at one size."""
    p = profile(f"pages {percent}", "1.0.0", True)
    size = ("--percent", percent)

    def see(name, title, *more, version="1.0.0", steps=(), texts=()):
        w = Window(desktop, p.command(EXE[version], *size, *more))
        try:
            w.wait_for(title)
            shows_right(w, f"{percent} {name}")
            for press, expected in steps:
                w.click(press)
                w.wait_for(expected)
                shows_right(w, f"{percent} {name}, {expected[:20]}")
            for text in texts:
                assert any(text in t for t in w.shown()), (text, w.shown())
        finally:
            w.process.kill()
            w.process.wait(10)

    see("same", "Jarvis 1.0.0 is already here", steps=[("Set up again", "What is loaded"), ("Back", "Jarvis 1.0.0 is already here")])
    see("update", "Update Jarvis", version="1.1.0", steps=[("Update", "What is loaded")], texts=["1 parts"])
    see("remove", "Remove Jarvis?", "--remove", "--with-data", steps=[("Remove", "Delete for good what Jarvis knows?")])
    for name, pretend, title in (("space", "free=10", "Jarvis couldn't be set up"), ("windows", "build=18363", "Jarvis couldn't be set up"), ("processor", "arm=1", "Jarvis couldn't be set up"),
                                 ("webview", "webview=0", "Jarvis couldn't be set up"), ("smart app control", "smart=1", "Smart App Control is on")):
        see(name, title, "--pretend", pretend)
    right(p.run(EXE["1.3.0"]))
    see("newer", "A newer Jarvis is already here")
    see("welcome back", "Set up Jarvis 1.0.0") if right(p.run(EXE["1.3.0"], "--remove")) else None
    if percent == 200:
        q = profile("looks at 200")
        an_older_one(q)
        w = Window(desktop, q.command(EXE["1.0.0"], *size, "--pretend", "memory=4"))
        try:
            w.wait_for("Set up Jarvis 1.0.0")
            shows_right(w, "200 1 needs")
            w.click("Next")
            w.wait_for("Take over what Jarvis knows?")
            shows_right(w, "200 2 take over")
            w.click("Next")
            w.wait_for("What is loaded")
            shows_right(w, "200 3 parts")
        finally:
            w.process.kill()


def P100():
    """The other pages at 100 percent."""
    pages(100)


def P150():
    """The other pages at 150 percent."""
    pages(150)


def P200():
    """The other pages at 200 percent."""
    pages(200)


def W1():
    """With the window: an update while Jarvis is open, asked twice, and a broken connection with Try again."""
    p = profile("window", "1.0.0", True)
    before, toy = own(p.program), open_toy(p)
    w = Window(desktop, p.command(EXE["1.1.0"]))
    try:
        w.wait_for("Update Jarvis")
        w.click("Update")
        w.wait_for("What is loaded")
        mirror.faults["alpha"] = "dead"
        w.click("Install")
        w.wait_for("Jarvis couldn't be updated", 90)
        shows_right(w, "connection")
        assert any(t.startswith("The connection was lost while alpha 2.0 was loading.") for t in w.shown()), w.shown()
        mirror.faults.clear()
        w.click("Try again")
        w.wait_for("Jarvis is open", 60)
        shows_right(w, "open")
        w.click("Go on")
        w.wait_for("Jarvis is still open.")
        shows_right(w, "still open")
        close_toy(p, toy)
        w.click("Go on")
        w.wait_for("Jarvis is now version 1.1.0", 60)
        shows_right(w, "updated")
        assert own(p.program) == before
        w.click("Finish")                                   # "Start Jarvis now" is ticked
        assert w.process.wait(10) == 0
        began = time.monotonic()
        while not (p.program / "data/window.txt").is_file():
            assert time.monotonic() - began < 30, "it hasn't started Jarvis"
            time.sleep(0.05)
        time.sleep(0.3)
        handle = int((p.program / "data/window.txt").read_text().split()[0])
        desktop.do(lambda: user.PostMessageW(ctypes.wintypes.HWND(handle), 0x0010, 0, 0))
        time.sleep(1)
        assert p.version() == "1.1.0"
    finally:
        w.process.kill()
        toy.kill()


def W2():
    """With the window: Stop in the middle, and removing with the tick and the second yes."""
    p = profile("stops")
    mirror.faults["one.bin"] = ("slow", 400_000)
    w = Window(desktop, p.command(EXE["1.0.0"]))
    try:
        w.wait_for("Set up Jarvis 1.0.0")
        w.click("Next")
        w.wait_for("What is loaded")
        w.click("Install")
        w.wait_for("Loading ")
        time.sleep(1.5)
        w.close()
        w.wait_for("Stop setting up Jarvis?")
        w.click("Stop")
        assert w.process.wait(20) == 0
    finally:
        w.process.kill()
    kept = sum(f.stat().st_size for f in p.loaded.iterdir())
    assert names_of(p.program) in (None, []) and kept > 0, names_of(p.program)
    mirror.forget()
    right(p.run(EXE["1.0.0"]))
    plant(p.program)
    link(p.startup / "Jarvis.lnk", p.program / ".venv/Scripts/pythonw.exe", p.program)
    w = Window(desktop, p.command(EXE["1.0.0"], "--remove"))
    try:
        w.wait_for("Remove Jarvis?")
        w.click(next(t for t in w.shown() if t.startswith("Also delete what Jarvis knows")))
        w.click("Remove")
        w.wait_for("Delete for good what Jarvis knows?")
        w.click("Delete it")
        w.wait_for("Jarvis is removed")
        shows_right(w, "removed")
        assert any("Your keys still exist at Anthropic and ElevenLabs." in t for t in w.shown()), w.shown()
        assert not p.program.exists() and not (p.startup / "Jarvis.lnk").exists()
        w.key(ESCAPE)
        assert w.process.wait(10) == 0
    finally:
        w.process.kill()
    return f"{kept >> 10} KB kept"


# ---------------------------------------------------------------------------------------------------------------- the real Jarvis

def real(folder):
    global mirror
    mirror = server("real")
    p = Profile(folder, mirror)
    exe = next((SOURCES / "real-out").glob("Jarvis-Setup-*.exe"))
    began = time.monotonic()
    right(p.run(exe, seconds=900))
    return p, exe, time.monotonic() - began


def checked(p):
    """Its own check, from where it is now."""
    data = p.home / "try"
    command, env = p.start("--check", JARVIS_DATA_DIR=str(data), JARVIS_DRY_RUN="1", JARVIS_HIDDEN="1", JARVIS_BASE_URL="http://127.0.0.1:9", JARVIS_AUDIO_IN=str(data / "in.wav"), JARVIS_AUDIO_OUT=str(data / "out.wav"))
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=p.program, env=env)
    lines = done.stdout.splitlines()
    wrong = [line for line in lines if line.startswith("PROBLEM") and "Key" not in line]
    assert len(lines) >= 10 and not wrong, (done.stdout[-1500:], done.stderr[-1500:])
    return lines


def R3():
    """The real Jarvis in an empty profile."""
    p, exe, seconds = real("real")
    lines = checked(p)
    size = sum(f.stat().st_size for f in p.program.rglob("*") if f.is_file())
    print("\n".join("     " + line[:150] for line in lines))
    return f"{seconds:.0f} s, {size >> 20} MB"


def R8():
    """The real Jarvis in a folder with a space and Hindi letters."""
    p, exe, seconds = real("प्रिया शर्मा")
    lines = checked(p)
    print("\n".join("     " + line[:150] for line in lines))
    return f"{seconds:.0f} s"


# ---------------------------------------------------------------------------------------------------------------- running them

def begin():
    """The server with the toy, and the desktop that nobody sees."""
    global mirror, desktop
    mirror, desktop = server("toy"), Desktop()


def end():
    """Takes the make-believe people away again."""
    for folder in (TRIAL / "users").glob("*"):
        wipe(folder) if folder.is_dir() else folder.unlink()


def main():
    global desktop
    wanted = sys.argv[1:] or [name for name in globals() if re.fullmatch(r"[JEPW]\d+B?", name)]
    if any(not name.startswith("R") for name in wanted):
        begin()
    else:
        desktop = Desktop()
    failed = []
    for name in wanted:
        began = time.monotonic()
        try:
            more = globals()[name]() or ""
            result = "right"
        except Exception as error:
            failed.append(name)
            more, result = "", "WRONG " + "".join(traceback.format_exception(error, limit=-3)).replace(str(TRIAL), "TRIAL")[-1800:]
        print(f"{name:<5}{time.monotonic() - began:5.0f} s  {globals()[name].__doc__.splitlines()[0]} {more}\n      {result}" if failed and failed[-1] == name else
              f"{name:<5}{time.monotonic() - began:5.0f} s  {result}  {globals()[name].__doc__.splitlines()[0]} {more}", flush=True)
    print(f"{len(wanted) - len(failed)} of {len(wanted)} right" + (", wrong: " + ", ".join(failed) if failed else ""))
    if not failed:
        end()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
