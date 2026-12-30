"""The make-believe world in which the setup is tried: a user folder of its own, a server on this PC that plays python.org, PyPI and the others, and a desktop of Windows that nobody sees.

Nothing here touches the user's own folders: the setup gets --trial, which moves the desktop, the start menu, the temporary files and the registry into the folder of the trial."""
import _winapi
import ctypes
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTALLER = HERE.parent
JARVIS = INSTALLER.parent                                    # only read
PYTHON = Path(sys.base_prefix)
TRIAL = Path(os.environ.get("JARVIS_SETUP_TRIAL") or INSTALLER / "trial")
SOURCES = TRIAL / "sources"
user, kernel, gdi = (ctypes.WinDLL(name, use_last_error=True) for name in ("user32", "kernel32", "gdi32"))


def sha(content):
    return hashlib.sha256(content).hexdigest()


# ---------------------------------------------------------------------------------------------------------------- the server

class Server:
    """Plays every maker at once: http://127.0.0.1:{port}/{host}/{path}. faults: a part of the address, and what goes wrong with it:
    "gone", "dead" (hangs up at once), "busy" (503), "wrong" (one byte), ("cut", after how many bytes) or ("slow", bytes in a second)."""

    def __init__(self, files):
        self.files, self.asked, self.faults, self._lock = files, [], {}, threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                outer.answer(self)

            def log_message(self, *_):
                pass

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._http.daemon_threads = True
        self.address = f"http://127.0.0.1:{self._http.server_port}/"
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def answer(self, request):
        path = request.path.lstrip("/")
        fault = next((how for part, how in self.faults.items() if part in path), None)
        begin = int(request.headers.get("Range", "bytes=0-")[6:].split("-")[0])
        note = {"path": path, "from": begin, "sent": 0, "headers": str(request.headers)}
        with self._lock:
            self.asked.append(note)
        file = self.files.get(path)
        request.close_connection = True
        if fault == "dead":
            request.connection.shutdown(2)
            return
        if fault in ("gone", "busy") or file is None:
            request.send_response(503 if fault == "busy" else 404)
            request.send_header("Content-Length", "0")
            request.end_headers()
            return
        size = file.stat().st_size
        request.send_response(206 if "Range" in request.headers else 200)
        if "Range" in request.headers:
            request.send_header("Content-Range", f"bytes {begin}-{size - 1}/{size}")
        request.send_header("Content-Length", str(size - begin))
        request.end_headers()
        kind, number = fault if isinstance(fault, tuple) else (fault, 0)
        end = min(size, number) if kind == "cut" else size
        at = begin
        try:
            with file.open("rb") as f:
                f.seek(begin)
                while at < end and (piece := f.read(min(1 << 16, end - at))):
                    if kind == "wrong" and at == 0:
                        piece = bytes([piece[0] ^ 1]) + piece[1:]
                    if kind == "slow":
                        time.sleep(len(piece) / number)
                    request.wfile.write(piece)
                    at += len(piece)
                    note["sent"] += len(piece)
            request.wfile.flush()
            if at < size:
                request.connection.shutdown(2)
        except OSError:                                     # the setup has hung up
            pass

    def forget(self):
        self.asked.clear()
        self.faults.clear()

    def loaded(self):
        """The last part of every address that was asked for, in order of the alphabet."""
        return sorted({note["path"].rpartition("/")[2] for note in self.asked})

    def sent(self):
        return sum(note["sent"] for note in self.asked)


# ---------------------------------------------------------------------------------------------------------------- what the makers publish

def zipped(target, files, level=1):
    """files: (name in the zip, path or content)"""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as made:
        for name, content in files:
            made.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), content if isinstance(content, bytes) else content.read_bytes(), zipfile.ZIP_DEFLATED, level)


def unpacked(file):
    if file.suffix not in (".zip", ".whl"):
        return file.stat().st_size
    with zipfile.ZipFile(file) as z:
        return sum(i.file_size for i in z.infolist())


def host_and_path(url):
    return url.partition("//")[2]


def real_sources():
    """The same files that the makers publish, put together again from what is installed here, because nothing may be loaded for a trial. Their names come from the makers' own lists
    (python pieces.py {folder of Jarvis} {pieces.json} {trial}/names.txt), so a file that is missing here or has another size shows up."""
    listed = {}
    for line in (TRIAL / "names.txt").read_text("utf-8").splitlines():
        owner, size, name = line.split("\t")
        listed.setdefault(owner, []).append((name, int(size)))
    pieces, files, odd = json.loads((TRIAL / "pieces.json").read_text("utf-8")), {}, []
    site, folder, system = JARVIS / ".venv/Lib/site-packages", SOURCES / "real", Path(r"C:\Windows\System32")
    folder.mkdir(parents=True, exist_ok=True)

    def found(p, name, size):
        """The file here that is the same as this one of the maker."""
        first, _, rest = name.partition("/")
        if p["kind"] == "runtime":
            here = system / name.rpartition("/")[2]
            return (here if here.is_file() else system / "msvcp140_1.dll").read_bytes() if name.endswith(".dll") else b"made up"       # each is signed by Microsoft, which is what counts here
        if p["kind"] == "python":
            here = PYTHON / name
        elif first.endswith(".data"):
            where, _, rest = rest.partition("/")
            here = {"purelib": site, "platlib": site, "data": JARVIS / ".venv", "scripts": JARVIS / ".venv/Scripts"}[where] / rest
        else:
            here = site / name
        if not here.is_file():
            odd.append(f"{p['name']}: {name} isn't here")
            return b"#" * min(size, 1000)
        content = here.read_bytes()
        if len(content) != size and not name.endswith("/RECORD"):
            odd.append(f"{p['name']}: {name} has {len(content)} instead of {size} bytes")
        return content

    made_before = folder / "made.json"                      # by a run that was ended before it had everything
    known = json.loads(made_before.read_text("utf-8")) if made_before.exists() else {}
    for p in pieces:
        if p["kind"] == "model":
            files[host_and_path(p["url"])] = JARVIS / "models" / p["file"]
            continue
        target, half = folder / p["file"], folder / "half"
        files[host_and_path(p["url"])] = target
        if p["file"] in known:
            p.update(known[p["file"]])
            continue
        if target.exists():
            pass
        elif p["kind"] == "source":
            with tarfile.open(half, "w:gz") as made:
                for name, here in (("PKG-INFO", site / f"{p['name']}-{p['version']}.dist-info/METADATA"), (f"{p['name']}/__init__.py", site / p["name"] / "__init__.py")):
                    made.add(here, f"{p['name']}-{p['version']}/{name}")
            half.replace(target)
        else:
            names = [(n, s) for n, s in listed[p["name"]] if p["kind"] != "python" or not n.startswith(("Doc/", "Lib/site-packages/"))]
            zipped(half, [(n, found(p, n, s)) for n, s in names] + ([("Doc/html/index.html", b"not wanted")] if p["kind"] == "python" else []))
            half.replace(target)
        known[p["file"]] = {"unpacked": unpacked(target), "size": target.stat().st_size, "sha256": sha(target.read_bytes())}
        p.update(known[p["file"]])
        made_before.write_text(json.dumps(known), "utf-8")
        print(p["file"], flush=True)
    (SOURCES / "real.json").write_text(json.dumps(pieces), "utf-8")
    (SOURCES / "real-files.json").write_text(json.dumps({k: str(v) for k, v in files.items()}), "utf-8")
    print(len(pieces), "pieces put together,", sum(p["size"] for p in pieces) >> 20, "MB. Files that differ from what the makers publish:", len(odd))
    for line in odd[:25]:
        print("  ", line)


# ---------------------------------------------------------------------------------------------------------------- a toy

SMALL_LIB = ("collections", "ctypes", "encodings", "importlib", "json", "logging", "re", "sysconfig", "venv", "pathlib")
TOY = {
    "requirements.txt": "beta==1.0  # and nothing else\n",
    "jarvis/paths.py": "",
    "README.md": "# Jarvis\n\nA **toy** with `a*b`.\n\n| Say | It does |\n|---|---|\n| hello | nothing |\n\n- one point\n",
    "jarvis/__main__.py": r'''
import ctypes, os, sys, time
from pathlib import Path
import jarvis, alpha, beta, gamma
program = Path(__file__).resolve().parent.parent
if "--check" in sys.argv:
    data = Path(os.environ["JARVIS_DATA_DIR"])
    assert data.is_relative_to(program) and os.environ["JARVIS_DRY_RUN"] == "1" and "PYTHONPATH" not in os.environ
    for part in ("Folder", "Settings", "Key", "Voice", "Speech recognition", "Wake word", "Microphone", "Window"):
        broken = part == jarvis.BROKEN
        print(f"{'PROBLEM' if part == 'Key' or broken else 'OK':<13}{part:<20}" + ("It makes no sound." if broken else "fine"))
elif "--which" in sys.argv:
    print(jarvis.__version__, alpha.VERSION, beta.VERSION, (program / "models/small/one.bin").stat().st_size, sys.prefix, sep="|")
else:
    user = ctypes.WinDLL("user32")
    window = user.CreateWindowExW(0, "STATIC", "Jarvis", 0x10CF0000, 50, 50, 300, 200, None, None, None, None)
    (program / "data").mkdir(exist_ok=True)
    (program / "data" / "window.txt").write_text(f"{window} {sys.argv[1:]}")
    message = ctypes.create_string_buffer(64)
    while user.IsWindow(window):
        while user.PeekMessageW(message, None, 0, 0, 1):
            user.DispatchMessageW(message)
        time.sleep(0.02)
    (program / "data" / "window.txt").unlink()
    sys.exit(7)
''',
}


def toy_python():
    """A Python with little in it, so that a trial takes seconds."""
    names = ["python.exe", "pythonw.exe", "python3.dll", "python313.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"]
    names += [f"DLLs/{n}" for n in ("_ctypes.pyd", "libffi-8.dll", "_socket.pyd", "select.pyd", "unicodedata.pyd")]
    lib = PYTHON / "Lib"
    names += [f"Lib/{f.name}" for f in lib.glob("*.py")]
    names += [f.relative_to(PYTHON).as_posix() for folder in SMALL_LIB for f in (lib / folder).rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    return [(n, PYTHON / n) for n in names] + [("Doc/index.html", b"not wanted"), ("Lib/site-packages/pip/__init__.py", b"")]


def wheel(name, version):
    info = f"{name}-{version}.dist-info"
    return [(f"{name}/__init__.py", f'VERSION = "{version}"\n'.encode()), (f"{name}/{'deep/' * 6}file.txt", b"x"), (f"{info}/METADATA", f"Name: {name}\nVersion: {version}\n".encode()), (f"{info}/RECORD", b""),
            (f"{name}-{version}.data/scripts/{name}.exe", b"not wanted"), (f"{name}-{version}.data/data/COPYING-{name}", b"a licence")]


def toys():
    """Four versions of a toy, each as a setup file made by build.py. 1.1.0 has a newer alpha, in 1.2.0 the voice doesn't work, and 1.3.0 is 1.1.0 with nothing to load."""
    folder = SOURCES / "toy"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    zipped(folder / "python-toy.zip", toy_python())
    dll = Path(r"C:\Windows\System32\msvcp140_1.dll")
    zipped(folder / "runtime-1-any.whl", [("runtime-1.data/data/msvcp140_1.dll", dll), ("runtime-1.data/data/Scripts/msvcp140_1.dll", dll), ("runtime-1.dist-info/LICENSE", b"Microsoft's")])
    for name, version in (("alpha", "1.0"), ("alpha", "2.0"), ("beta", "1.0")):
        zipped(folder / f"{name}-{version}-py3-none-any.whl", wheel(name, version))
    with tarfile.open(folder / "gamma-3.0.tar.gz", "w:gz") as made:
        for name, content in (("PKG-INFO", b"Name: gamma\nVersion: 3.0\n"), ("gamma/__init__.py", b""), ("setup.py", b"not wanted")):
            info = tarfile.TarInfo(f"gamma-3.0/{name}")
            info.size = len(content)
            made.addfile(info, io.BytesIO(content))
    (folder / "one.bin").write_bytes(os.urandom(3 << 20))
    files = {}

    def one(kind, name, version, file, licence="MIT"):
        url = f"https://{'models' if kind == 'model' else 'files'}.example.com/{kind}/{file}"
        files[host_and_path(url)] = place = folder / file
        return {"kind": kind, "name": name, "version": version, "licence": licence, "page": f"https://example.com/{file}", "file": "small/one.bin" if kind == "model" else file, "url": url,
                "size": place.stat().st_size, "sha256": sha(place.read_bytes()), "unpacked": unpacked(place)}

    same = [one("python", "Python", "3.13.5", "python-toy.zip", "PSF-2.0"), one("runtime", "Runtime", "1", "runtime-1-any.whl"), one("package", "beta", "1.0", "beta-1.0-py3-none-any.whl", "GPL-3.0-or-later"),
            one("source", "gamma", "3.0", "gamma-3.0.tar.gz"), one("model", "A small model", "", "one.bin", "CC BY-NC-SA 4.0")]
    for version, alpha, broken in (("1.0.0", "1.0", ""), ("1.1.0", "2.0", ""), ("1.2.0", "2.0", "Voice"), ("1.3.0", "2.0", "")):
        source = folder / version
        for name, content in TOY.items():
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            (source / name).write_text(content, "utf-8")
        (source / "jarvis/__init__.py").write_text(f'__version__ = "{version}"\nBROKEN = "{broken}"\n', "utf-8")
        (source / "jarvis/ui").mkdir()
        shutil.copy(JARVIS / "jarvis/ui/jarvis.ico", source / "jarvis/ui/jarvis.ico")
        listed = folder / f"pieces-{version}.json"
        listed.write_text(json.dumps([*same, one("package", "alpha", alpha, f"alpha-{alpha}-py3-none-any.whl")]), "utf-8")
        done = subprocess.run([sys.executable, "-B", "-X", "utf8", str(INSTALLER / "build.py"), str(source), str(folder / "out"), str(listed)], capture_output=True, text=True, encoding="utf-8")
        print(done.stdout.strip() or done.stderr.strip()[-3000:])
        if done.returncode:
            sys.exit(1)
    (SOURCES / "toy-files.json").write_text(json.dumps({k: str(v) for k, v in files.items()}), "utf-8")


def server(which):
    return Server({k: Path(v) for k, v in json.loads((SOURCES / f"{which}-files.json").read_text("utf-8")).items()})


# ---------------------------------------------------------------------------------------------------------------- one make-believe person

class Profile:
    """Their folders, their registry, and the setup with them."""

    def __init__(self, name, mirror):
        self.home, self.mirror = TRIAL / "users" / name, mirror
        wipe(self.home)
        self.home.mkdir(parents=True)
        self.program = self.home / "AppData/Local/Programs/Jarvis"
        self.desktop, self.menu = self.home / "Desktop", self.home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs"
        self.startup, self.drive = self.menu / "Startup", self.home / "drive"
        self.log = self.home / "AppData/Local/Temp/Jarvis-setup.log"
        self.loaded = self.home / "AppData/Local/Temp/Jarvis-setup/loaded"

    def command(self, exe, *more):
        return [str(exe), "--trial", str(self.home), "--mirror", self.mirror.address, *map(str, more)]

    def run(self, exe, *more, seconds=300):
        """Without a window. Gives back the exit code and what it said."""
        done = subprocess.run(self.command(exe, "--quiet", *more), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, cwd=TRIAL)
        return done.returncode, done.stdout + done.stderr

    def start(self, *more, exe="python.exe", **settings):
        """The command and the environment of the Jarvis that is set up here."""
        return [str(self.program / ".venv/Scripts" / exe), "-m", "jarvis", *more], {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "JARVIS", "ANTHROPIC", "ELEVENLABS"))} | {
            "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", **settings}

    def which(self):
        """Starts the Jarvis that is set up here and asks for its version. Only the toy can tell it."""
        if not self.program.is_dir():
            return "no folder"
        command, env = self.start("--which")
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", cwd=self.program, env=env)
        except FileNotFoundError:
            return "no program"
        return done.stdout.strip() if done.returncode == 0 else f"code {done.returncode}: {done.stderr.strip()[-400:]}"

    def version(self):
        return self.which().split("|")[0]

    def tree(self, below=None, *leave_out):
        """Every file below a folder with its content's hash. leave_out: parts of paths."""
        top = Path(below or self.home)
        files = ((f.relative_to(top).as_posix(), f) for f in top.rglob("*") if f.is_file())
        return {name: sha(f.read_bytes()) for name, f in files if not any(part in name for part in leave_out)}

    def registry(self):
        """Everything in the trial's own registry, as {key: {name: value}}."""
        import winreg
        handle = wintypes.HANDLE()
        error = ctypes.WinDLL("advapi32").RegLoadAppKeyW(str(self.home / "registry"), ctypes.byref(handle), 0x20019, 0, 0)
        assert error == 0, ctypes.WinError(error)
        found = {}

        def walk(key, path):
            count, values, _ = winreg.QueryInfoKey(key)
            found[path] = {name: value for name, value, _ in (winreg.EnumValue(key, n) for n in range(values))}
            for n in range(count):
                name = winreg.EnumKey(key, n)
                with winreg.OpenKey(key, name) as inner:
                    walk(inner, f"{path}\\{name}" if path else name)

        walk(handle.value, "")
        winreg.CloseKey(handle.value)
        return found


def wipe(folder):
    """Removes a folder of the trial, and nothing else."""
    folder = Path(folder).resolve()
    assert folder.is_relative_to(TRIAL.resolve()) and folder != TRIAL.resolve(), folder
    for _ in range(40):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.25)
    raise OSError(f"{folder} can't be removed")


def powershell(script, *arguments):
    """For what Windows can tell better than Python. arguments come in as $args."""
    given = " ".join("'" + a.replace("'", "''") + "'" for a in arguments)
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", f"[Console]::OutputEncoding = [Text.Encoding]::UTF8; & {{ {script} }} {given}"], capture_output=True, text=True, encoding="utf-8",
                          env={k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"})
    assert done.returncode == 0 and not done.stderr.strip(), (script[:200], done.stderr[-800:])
    return done.stdout.strip()


def shortcut(path):
    """program, arguments, folder, icon and identity of a shortcut, as Windows itself reads them."""
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($args[0]); $f = (New-Object -ComObject Shell.Application).NameSpace((Split-Path $args[0])); "
              "$i = $f.ParseName((Split-Path $args[0] -Leaf)); ConvertTo-Json -Compress @($s.TargetPath, $s.Arguments, $s.WorkingDirectory, $s.IconLocation, $i.ExtendedProperty('System.AppUserModel.ID'))")
    return json.loads(powershell(script, str(path)))


# ---------------------------------------------------------------------------------------------------------------- a desktop that nobody sees

class _Startup(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("r", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR), ("numbers", wintypes.DWORD * 8), ("show", wintypes.WORD), ("size", wintypes.WORD),
                ("more", ctypes.c_void_p), ("streams", wintypes.HANDLE * 3)]


class _Process(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


class Started:
    def __init__(self, info):
        self.pid, self._handle = info.pid, info.process

    def poll(self):
        return None if _winapi.WaitForSingleObject(self._handle, 0) else _winapi.GetExitCodeProcess(self._handle)

    def wait(self, seconds):
        assert _winapi.WaitForSingleObject(self._handle, int(seconds * 1000)) == 0, "it is still running"
        return _winapi.GetExitCodeProcess(self._handle)

    def kill(self):
        if self.poll() is None:
            _winapi.TerminateProcess(self._handle, 9)
            self.wait(10)


class Desktop:
    """Everything that looks at its windows or sends them something has to run in a thread of this desktop: do(work)."""

    def __init__(self):
        self.name = f"jarvis-setup-trial-{os.getpid()}"
        user.CreateDesktopW.restype = wintypes.HANDLE
        self._handle = wintypes.HANDLE(user.CreateDesktopW(self.name, None, None, 0, 0x10000000, None))
        assert self._handle, ctypes.WinError(ctypes.get_last_error())

    def start(self, command, folder, env=None):
        startup, info = _Startup(lpDesktop=self.name), _Process()
        startup.cb = ctypes.sizeof(startup)
        block = ctypes.create_unicode_buffer("".join(f"{k}={v}\0" for k, v in sorted((env or dict(os.environ)).items(), key=lambda i: i[0].upper())) + "\0")
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
        assert kernel.CreateProcessW(None, line, None, None, False, 0x400, block, str(folder), ctypes.byref(startup), ctypes.byref(info)), ctypes.WinError(ctypes.get_last_error())
        _winapi.CloseHandle(info.thread)
        return Started(info)

    def do(self, work):
        answers = []

        def run():
            assert user.SetThreadDesktop(self._handle), ctypes.WinError(ctypes.get_last_error())
            try:
                answers.append((work(), None))
            except Exception as error:
                answers.append((None, error))

        thread = threading.Thread(target=run)
        thread.start()
        thread.join()
        value, error = answers[0]
        if error:
            raise error
        return value


_Each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user.SendMessageW.argtypes = user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user.GetDC.argtypes, user.GetDC.restype = [wintypes.HWND], wintypes.HDC
user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
gdi.CreateCompatibleBitmap.argtypes, gdi.CreateCompatibleBitmap.restype = [wintypes.HDC, ctypes.c_int, ctypes.c_int], wintypes.HBITMAP
gdi.SelectObject.argtypes, gdi.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
gdi.DeleteObject.argtypes, gdi.DeleteDC.argtypes = [wintypes.HGDIOBJ], [wintypes.HDC]
gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]


def words(handle):
    text = ctypes.create_unicode_buffer(user.SendMessageW(handle, 0x000E, 0, 0) + 1)
    user.SendMessageW(handle, 0x000D, len(text), ctypes.addressof(text))
    return text.value


def windows_of(pid):
    """The windows of a process that can be seen."""
    found = []

    @_Each
    def each(handle, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(wintypes.HWND(handle)):
            found.append(handle)
        return True

    user.EnumWindows(each, 0)
    return found


class _Focus(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("flags", wintypes.DWORD), ("active", wintypes.HWND), ("focus", wintypes.HWND), ("a", wintypes.HWND), ("b", wintypes.HWND), ("c", wintypes.HWND), ("d", wintypes.HWND), ("e", wintypes.RECT)]


class Window:
    """The setup's window on the hidden desktop."""

    def __init__(self, desktop, command, folder=TRIAL):
        self.desktop, self.window = desktop, None
        self.process = desktop.start(command, folder)
        self.window = self.until(lambda: next(iter(windows_of(self.process.pid)), None), "its window")

    def until(self, look, what, seconds=60):
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            if found := self.desktop.do(look):
                return found
            assert self.process.poll() is None, f"it has ended with {self.process.poll()} before {what} came"
            time.sleep(0.05)
        raise AssertionError(f"{what} didn't come within {seconds} s. It shows: {self.shown() if self.window else '-'}")

    def _parts(self):
        found, origin = [], wintypes.POINT(0, 0)
        user.ClientToScreen(wintypes.HWND(self.window), ctypes.byref(origin))

        @_Each
        def each(handle, _):
            if user.IsWindowVisible(wintypes.HWND(handle)):
                r = wintypes.RECT()
                user.GetWindowRect(wintypes.HWND(handle), ctypes.byref(r))
                found.append((handle, words(handle), (r.left - origin.x, r.top - origin.y, r.right - origin.x, r.bottom - origin.y)))
            return True

        user.EnumChildWindows(wintypes.HWND(self.window), each, 0)
        return found

    def parts(self):
        """(handle, text, place) of everything in the window that can be seen."""
        return self.desktop.do(self._parts)

    def shown(self):
        return [text for _, text, _ in self.parts() if text.strip()]

    def wait_for(self, text, seconds=60):
        """Waits until some part of the page begins with this text."""
        return self.until(lambda: any(t.startswith(text) for _, t, _ in self._parts()), repr(text), seconds)

    def click(self, text):
        handle = next((h for h, t, _ in self.parts() if t == text), None)
        assert handle, f"there is no {text!r} among {self.shown()}"
        self.desktop.do(lambda: user.PostMessageW(handle, 0x00F5, 0, 0))

    def focus(self):
        """What has the focus."""
        def look():
            info = _Focus(cb=ctypes.sizeof(_Focus))
            assert user.GetGUIThreadInfo(user.GetWindowThreadProcessId(wintypes.HWND(self.window), None), ctypes.byref(info)), ctypes.WinError(ctypes.get_last_error())
            return info.focus or self.window
        return self.desktop.do(look)

    def key(self, code):
        """Presses a key where the focus is."""
        target = self.focus()

        def press():
            user.PostMessageW(target, 0x0100, code, 1)
            user.PostMessageW(target, 0x0101, code, 0xC0000001)
        self.desktop.do(press)
        time.sleep(0.15)

    def close(self):
        """What a click on the cross does."""
        self.desktop.do(lambda: user.PostMessageW(wintypes.HWND(self.window), 0x0010, 0, 0))

    def picture(self, file):
        """What the window looks like, although nobody sees it."""
        from PIL import Image

        def draw():
            r = wintypes.RECT()
            user.GetClientRect(wintypes.HWND(self.window), ctypes.byref(r))
            screen = user.GetDC(None)
            memory, bitmap = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, r.right, r.bottom)
            before = gdi.SelectObject(memory, bitmap)
            user.PrintWindow(wintypes.HWND(self.window), memory, 3)
            gdi.SelectObject(memory, before)
            head = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, r.right, -r.bottom, 1, 32, 0, 0, 0, 0, 0, 0), 64)
            content = ctypes.create_string_buffer(r.right * r.bottom * 4)
            gdi.GetDIBits(memory, bitmap, 0, r.bottom, content, head, 0)
            gdi.DeleteObject(bitmap)
            gdi.DeleteDC(memory)
            user.ReleaseDC(None, screen)
            return Image.frombuffer("RGB", (r.right, r.bottom), content.raw, "raw", "BGRX", 0, 1).copy()

        image = self.desktop.do(draw)
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        image.save(file)
        return image


if __name__ == "__main__":
    {"real": real_sources, "toys": toys}[sys.argv[1]]()
