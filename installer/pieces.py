"""Makes pieces.json: everything that the setup loads on the other PC, in the versions of this one, from where its makers publish it.

    python pieces.py {folder of Jarvis} [{another pieces.json}] [{file for the names of all files}]

What Jarvis needs stands in its requirements.txt, and what those packages need themselves is read from its .venv. Run this again whenever requirements.txt has changed.
It only reads the lists of python.org and PyPI. It loads no package."""
import importlib.metadata
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import listing

HERE = Path(__file__).resolve().parent
PYTHON = "3.13.5"
RUNTIME = ("msvc-runtime", "14.51.36231")
TAGS = re.compile(r"-(?:cp313-cp313|cp3\d+-abi3|(?:cp3\d+\.)*cp313(?:\.cp3\d+)*-none|cp3\d+-none|py3-none|py2\.py3-none|py2\.py3\.cp\w+-none)-(?:win_amd64|any|win_amd64\.\w+)\.whl$")
MODELS = {                                  # what they are called on the page about the licences
    "piper": ("Voice en_GB-vctk-medium for Piper", "CC BY 4.0, CSTR VCTK Corpus, University of Edinburgh", "https://huggingface.co/rhasspy/piper-voices"),
    "wake": ("\"Hey Jarvis\" and its helpers, from openWakeWord", "CC BY-NC-SA 4.0: not for commercial use. Silero VAD: MIT", "https://github.com/dscripka/openWakeWord"),
    "whisper-base.en": ("Whisper base.en for faster-whisper", "MIT", "https://huggingface.co/Systran/faster-whisper-base.en")}


def read(address):
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}), timeout=60) as answer:
        return json.load(answer)


def licence(info, site=None):
    named = (info.get("license_expression") or "").strip()
    listed = [c.rpartition(":: ")[2] for c in info.get("classifiers") or [] if c.startswith("License ::")]
    first = (info.get("license") or "").strip().splitlines()
    if not (named or listed or first) and site:                 # some name it only in the file itself
        texts = sorted(site.glob(f"{info['name'].replace('-', '_')}-{info['version']}.dist-info/licenses/*")) or sorted(site.glob(f"{info['name'].replace('-', '_')}-{info['version']}.dist-info/LICEN*"))
        first = [t for t in texts[0].read_text("utf-8").splitlines() if t.strip()] if texts else []
    return named or ", ".join(listed) or (first[0].strip()[:80] if first else "") or "see its page"


def plain(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def needed(jarvis):
    """(name, version) of the packages in requirements.txt and of all that they need."""
    from packaging.requirements import Requirement

    here = {plain(d.metadata["Name"]): d for d in importlib.metadata.distributions(path=[str(jarvis / ".venv" / "Lib" / "site-packages")])}
    lines = [line.partition("#")[0].strip() for line in (jarvis / "requirements.txt").read_text("utf-8").splitlines()]
    waiting, found = [(Requirement(line), "requirements.txt") for line in lines if line], {}
    while waiting:
        wanted, by = waiting.pop()
        one = here.get(plain(wanted.name))
        if one is None or not wanted.specifier.contains(one.version, prereleases=True):
            sys.exit(f"{by} needs {wanted}, and the .venv of {jarvis} has {one.version if one else 'none'}.")
        key = plain(wanted.name), frozenset(wanted.extras)
        if key in found:
            continue
        found[key] = one.metadata["Name"], one.version
        for line in one.requires or []:
            inner = Requirement(line)
            if inner.marker is None or any(inner.marker.evaluate({"extra": extra}) for extra in ("", *wanted.extras)):
                waiting.append((inner, one.metadata["Name"]))
    return sorted(set(found.values()), key=lambda p: p[0].lower())


def package(name, version, site=None):
    found = read(f"https://pypi.org/pypi/{name}/{version}/json")
    wheels = [u for u in found["urls"] if u["packagetype"] == "bdist_wheel" and TAGS.search(u["filename"])]
    wheels.sort(key=lambda u: ("cp313-cp313" not in u["filename"], "win_amd64" not in u["filename"]))
    file = (wheels or [u for u in found["urls"] if u["packagetype"] == "sdist"])[0]
    return {"kind": "package" if wheels else "source", "name": found["info"]["name"], "version": version, "licence": licence(found["info"], site), "page": f"https://pypi.org/project/{name}/{version}/",
            "file": file["filename"], "url": file["url"], "size": file["size"], "sha256": file["digests"]["sha256"]}


def main():
    jarvis, target = Path(sys.argv[1]).absolute(), Path(sys.argv[2] if len(sys.argv) > 2 else HERE / "pieces.json")
    index = read(f"https://www.python.org/ftp/python/{PYTHON}/windows-{PYTHON}.json")
    entry = next(v for v in index["versions"] if v["url"].endswith(f"/python-{PYTHON}-amd64.zip"))
    with urllib.request.urlopen(urllib.request.Request(entry["url"], method="HEAD", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as answer:
        size = int(answer.headers["Content-Length"])
    pieces = [{"kind": "python", "name": "Python", "version": PYTHON, "licence": "PSF-2.0", "page": "https://www.python.org/", "file": entry["url"].rpartition("/")[2], "url": entry["url"], "size": size,
               "sha256": entry["hash"]["sha256"]}]
    # onnxruntime and CTranslate2 need msvcp140.dll and msvcp140_1.dll, which a fresh Windows may lack and no other package brings (try/needs.py).
    pieces.append(package(*RUNTIME) | {"kind": "runtime", "name": "Microsoft Visual C++ runtime", "licence": "Microsoft's own terms for its runtime"})
    site = jarvis / ".venv" / "Lib" / "site-packages"
    with ThreadPoolExecutor(6) as pool:
        pieces += pool.map(lambda p: package(*p, site), needed(jarvis))
    for model in json.loads((HERE / "models.json").read_text("utf-8")):
        name, terms, page = MODELS[model["file"].partition("/")[0]]
        pieces.append({"kind": "model", "name": name, "version": "", "licence": terms, "page": page, **model})
    names = listing.fill(pieces)
    target.write_text(json.dumps(pieces, ensure_ascii=False, indent=1), "utf-8", newline="\n")
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text("\n".join(names), "utf-8", newline="\n")
    print(len(pieces), "pieces,", sum(p["size"] for p in pieces) >> 20, "MB to load,", sum(p["unpacked"] for p in pieces) >> 20, "MB unpacked;", [f"{p['name']} {p['version']}" for p in pieces if p["kind"] == "source"],
          "without a wheel; longest path", max((p["longest"], p["name"]) for p in pieces))
    print("largest:", ", ".join(f"{p['name']} {p['size'] >> 20}" for p in sorted(pieces, key=lambda p: -p["size"])[:12]))
    odd = {p["licence"] for p in pieces if "not for" in p["licence"] or not re.search(r"MIT|BSD|Apache|PSF|Python Software|CC0", p["licence"])}
    print("licences that aren't MIT, BSD, Apache or PSF:", odd)


if __name__ == "__main__":
    main()
