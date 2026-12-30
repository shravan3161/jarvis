"""Looks into a finished setup file: is there anything in it that doesn't belong there?

    python check.py {Jarvis-Setup.exe} [{folder of Jarvis that it was made from}]

It opens the file itself and doesn't ask how it was made. By name: only Jarvis' own program files may be in it. By content: nothing that looks like a key, and no name, folder or address of
whoever made it. With the folder it also compares every file with the original. The exit code is 0 when all is well."""
import ctypes
import gzip
import io
import os
import re
import struct
import sys
import zipfile
from pathlib import Path

LARGEST = 5 * 1024 * 1024
LICENCES_OF_OTHERS = r"jarvis/(?:[a-z0-9_]+/)*(?:[A-Za-z0-9_\-]*LICENSE|OFL(?:-[a-z]+)?)\.txt"
ALLOWED = re.compile(r"jarvis/(?:[a-z0-9_]+/)*[A-Za-z0-9_\-]+\.(?:py|js|html|css|ico|svg|png|woff2|ttf|json\.gz)|Read me\.txt|LICENCES\.txt|" + LICENCES_OF_OTHERS)
NEVER = re.compile(r"^(?:data|skills|tests|docs|backups|webview|work|home)/|(?:^|/)(?:logs?|\.[^/]*|__pycache__)(?:/|$)|\.(?:env|log|json|jsonl|pack|pyc|wav|onnx|bin|pem|key|pfx)$", re.IGNORECASE)
KEYS = {
    "a key of Anthropic": rb"sk-ant-[A-Za-z0-9_\-]{16,}", "a key of ElevenLabs": rb"\bsk_[A-Za-z0-9]{16,}", "a key of OpenAI": rb"\bsk-(?!ant-)[A-Za-z0-9_\-]{20,}",
    "a key of GitHub": rb"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", "a key of Amazon": rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "a key of Google": rb"\bAIza[0-9A-Za-z_\-]{30,}|\bya29\.[0-9A-Za-z_\-]{20,}", "a key of Slack": rb"\bxox[abeoprs]-[A-Za-z0-9\-]{10,}", "a key of Hugging Face": rb"\bhf_[A-Za-z0-9]{25,}",
    "a private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----", "a login": rb"\beyJ[A-Za-z0-9_\-]{12,}\.eyJ[A-Za-z0-9_\-]{12,}\.[A-Za-z0-9_\-]*",
    "a key": rb"(?i)(?:api[_-]?key|secret|token|passw(?:or)?d)[\"']?\s*[:=]\s*[\"']?(?=[^\"'\s]*\d)(?=[^\"'\s]*[a-z])[A-Za-z0-9+/_\-]{32,}={0,2}",
}
ADDRESS = rb"[A-Za-z0-9._%+\-]{2,}@(?!example\.|localhost)[A-Za-z0-9\-]+\.[A-Za-z]{2,}"
FOLDER = rb"(?i)[A-Z]:[\\/]{1,2}Users[\\/]{1,2}(?!(?:you|name|public|default)\b)[^\\/\"'<>|{}\s%]{2,}"


def makers():
    """Whoever builds this: the names under which Windows knows them, their PC and their folders, as whole words. Never printed."""
    length = ctypes.c_ulong(256)
    shown = ctypes.create_unicode_buffer(256)
    ctypes.WinDLL("secur32").GetUserNameExW(3, shown, ctypes.byref(length))
    words = {os.environ.get("USERNAME", ""), os.environ.get("COMPUTERNAME", ""), Path.home().name, "jarviss", "scratchpad", *shown.value.split()}
    words = {w for w in words if len(w) >= 4 and w.lower() not in {"user", "admin", "administrator", "owner", "jarvis"}}
    return re.compile(rb"(?i)(?<![a-z0-9])(?:" + b"|".join(re.escape(w.encode()) for w in sorted(words)) + rb")(?![a-z])")


def packed(exe):
    """The zip file inside the program, found by its own table of contents."""
    for match in reversed(list(re.finditer(rb"PK\x05\x06", exe))):
        end = match.start()
        if len(exe) < end + 22:
            continue
        length, start, comment = struct.unpack_from("<IIH", exe, end + 12)
        begin = end - length - start
        if begin >= 0 and exe[begin:begin + 4] == b"PK\x03\x04":
            return begin, end + 22 + comment
    raise SystemExit("There is no zip file in it.")


def look(exe, source=None):
    """Everything that is wrong with it, one line each."""
    wrong, whole = [], Path(exe).read_bytes()
    if len(whole) >= LARGEST:
        wrong.append(f"it has {len(whole) >> 20} MB")
    begin, end = packed(whole)
    contents = {"the program around it": whole[:begin] + whole[end:]}
    with zipfile.ZipFile(io.BytesIO(whole[begin:end])) as inside:
        assert inside.testzip() is None
        for name in inside.namelist():
            contents[name] = inside.read(name)
            if not ALLOWED.fullmatch(name) or NEVER.search(name):
                wrong.append(f"{name} doesn't belong in it")
            if source and not name.endswith(".txt") and (not (Path(source) / name).is_file() or (Path(source) / name).read_bytes() != contents[name]):
                wrong.append(f"{name} isn't the file of {source}")
    names = makers()
    for name, content in contents.items():
        # The words of a .NET program are UTF-16, which begins at any byte.
        texts = {content, content[::2], content[1::2]} if name == "the program around it" else {gzip.decompress(content)} if name.endswith(".gz") else {content}
        may_name_its_maker = re.fullmatch(LICENCES_OF_OTHERS, name)                 # and has to stay as it is
        for text in texts:
            found = [kind for kind, pattern in KEYS.items() if re.search(pattern, text)] + (["an e-mail address"] if not may_name_its_maker and re.search(ADDRESS, text) else []) + (["a folder of a user"] if re.search(FOLDER, text) else [])
            found += ["a name of whoever built it"] if names.search(text) else []
            for kind in found:
                line = f"{name} has something in it that looks like {kind}"
                if line not in wrong:
                    wrong.append(line)
    return wrong, len(contents) - 1, len(whole)


if __name__ == "__main__":
    wrong, count, size = look(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"{count} files in {size >> 10} KB.", "Nothing in it that doesn't belong there." if not wrong else "NOT FIT TO BE GIVEN AWAY:\n  " + "\n  ".join(wrong))
    sys.exit(1 if wrong else 0)
