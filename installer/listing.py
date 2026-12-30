"""Reads the table of contents of every zip file in pieces.json where its maker publishes it: how much it unpacks to, and its longest path.

It asks the server only for the end of each file, keeps nothing of it, and so also proves that every address works and has the right size."""
import struct
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def part(url, start, end):
    ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={start}-{end}"})
    with urllib.request.urlopen(ask, timeout=60) as answer:
        assert answer.status == 206, f"{url}: {answer.status}"
        return answer.read(), int(answer.headers["Content-Range"].rpartition("/")[2])


def names(piece):
    """(path, size) of every file in the archive"""
    size = piece["size"]
    tail, total = part(piece["url"], max(0, size - 70_000), size - 1)
    assert total == size, f"{piece['name']}: {total} instead of {size} bytes"
    end = tail.rfind(b"PK\x05\x06")
    count, length, start = struct.unpack_from("<HII", tail, end + 10)
    first = size - len(tail)
    table = tail[start - first:start - first + length] if start >= first else part(piece["url"], start, start + length - 1)[0]
    found, at = [], 0
    for _ in range(count):
        assert table[at:at + 4] == b"PK\x01\x02"
        flags, unpacked, n, extra, comment = *struct.unpack_from("<H", table, at + 8), *struct.unpack_from("<IHHH", table, at + 24)
        found.append((table[at + 46:at + 46 + n].decode("utf-8" if flags & 0x800 else "cp437"), unpacked))
        at += 46 + n + extra + comment
    return found


def fill(pieces):
    """Writes "unpacked" and "longest" into each piece. Gives back a line for every file of every archive."""
    zips = [p for p in pieces if p["file"].endswith((".zip", ".whl"))]
    with ThreadPoolExecutor(6) as pool:
        tables = dict(zip([p["sha256"] for p in zips], pool.map(names, zips)))
    lines = []
    for p in pieces:
        table = tables.get(p["sha256"], [(p["file"], p["size"])])
        wanted = [(n, size) for n, size in table if p["kind"] != "python" or not n.startswith(("Doc/", "Lib/site-packages/"))]         # as in source/Work.cs
        p["unpacked"], p["longest"] = sum(size for _, size in wanted), max(len(n) for n, _ in wanted)
        lines += [f"{p['name']}\t{size}\t{name}" for name, size in table]
    return lines
