"""Does this Windows still rename several folders as one step (transactions of NTFS)? In a folder of its own. Also: a process that is killed before the commit."""
import ctypes, shutil, subprocess, sys, tempfile
from ctypes import wintypes
from pathlib import Path

k, t = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ktmw32", use_last_error=True)
t.CreateTransaction.restype = wintypes.HANDLE
t.CreateTransaction.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR]
t.CommitTransaction.argtypes = [wintypes.HANDLE]
k.MoveFileTransactedW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE]


def swap(top, end):
    h = t.CreateTransaction(None, None, 0, 0, 0, 0, None)
    assert h not in (None, wintypes.HANDLE(-1).value), ctypes.WinError(ctypes.get_last_error())
    for a, b in (("jarvis", ".old/jarvis"), (".new/jarvis", "jarvis"), ("python", ".old/python"), (".new/python", "python")):
        if not k.MoveFileTransactedW(str(top / a), str(top / b), None, None, 0, h):
            raise ctypes.WinError(ctypes.get_last_error())
    if end == "kill":
        k.TerminateProcess(wintypes.HANDLE(-1), 9)
    if not t.CommitTransaction(h):
        raise ctypes.WinError(ctypes.get_last_error())
    k.CloseHandle(h)


if len(sys.argv) > 2:
    swap(Path(sys.argv[1]), sys.argv[2])
    sys.exit()
top = Path(tempfile.mkdtemp(prefix="txf-", dir=Path(__file__).parent))
for a in ("jarvis", "python", ".new/jarvis", ".new/python"):
    (top / a / "sub").mkdir(parents=True)
    (top / a / "sub" / "which.txt").write_text("new" if a.startswith(".new") else "old")
(top / ".old").mkdir()
state = lambda: [(top / a / "sub" / "which.txt").read_text() if (top / a).exists() else "-" for a in ("jarvis", "python", ".new/jarvis", ".new/python", ".old/jarvis", ".old/python")]
print("before      ", state())
print("killed, code", subprocess.run([sys.executable, __file__, str(top), "kill"]).returncode, state())
print("finished    ", subprocess.run([sys.executable, __file__, str(top), "commit"]).returncode, state())
shutil.rmtree(top)
