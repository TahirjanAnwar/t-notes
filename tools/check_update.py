"""Checks ET-Notes' updates for real, without GitHub and without touching the real ET-Notes.

1. The built exe: a copy of dist\\ET-Notes.exe runs in a test folder (named T-Notes.exe, as a copy from before the
   new name is), and a little server on this PC plays GitHub with a release whose exe is called ET-Notes.exe.
   It offers version 9.9.9: these sources with only the version changed, built like dist\\ET-Notes.exe.
   - with a wrong checksum nothing is swapped: the exe stays as it was, and ET-Notes only says so when someone asked
   - neither is something that isn't a program
   - with the right checksum ET-Notes downloads it by itself, waits while the PC is used or something is half typed,
     swaps itself and restarts as 9.9.9; the old exe gets deleted, and the same release isn't installed once more
2. A copy from GitHub: a test clone (of a test repository made from these files) that is one commit behind,
   started through its own T-Notes.exe starter.
   - it pulls a new commit by itself, waits until nobody uses the PC and restarts, its window where it was
   - asked for, it shows what is new first; after a git pull from outside it restarts too
   - a new version that doesn't start is taken back, and changes made by hand in the folder stay
   - when an update changes the starter's code, the starter is built again

    .venv\\Scripts\\python.exe tools\\check_update.py [--skip-exe] [--skip-git] [--idle SECONDS]

The exe part builds the 9.9.9 test exe first (a minute or two, then it is reused until the sources change). The two
parts don't need each other: with --skip-git in one window and --skip-exe in another they can run at the same time.
Test windows and questions pop up for a moment while it runs, each when nobody has typed for --idle seconds (3). It
never touches the real ET-Notes data, the start-with-Windows list or dist\\ET-Notes.exe.
"""
from __future__ import annotations

import ctypes
import getpass
import hashlib
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import _winapi
from ctypes import wintypes
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtNetwork import QLocalSocket  # noqa: E402

ARGS = sys.argv[1:]
IDLE = float(ARGS[ARGS.index("--idle") + 1]) if "--idle" in ARGS else 3.0
OUT = ROOT / "test-output" / "update"
REAL_HOME = Path(os.environ.get("APPDATA") or Path.home()) / "T-Notes"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
DIST_EXE = ROOT / "dist" / "ET-Notes.exe"
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"
VERSION = re.search(r'^VERSION = "([^"]+)"', (ROOT / "tnotes.py").read_text(encoding="utf-8"), re.M).group(1)
SOURCES = ["tnotes.py", "draw.py", "record.py", "pictures.py", "icons.py", "store.py", "vault.py", "winkeys.py",
           "mackeys.py", "tnotes.spec", "requirements.txt", ".gitignore"]
FOLDERS = ["locales", "assets", "launcher"]
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="ET-Notes test", GIT_AUTHOR_EMAIL="test@example.invalid",
               GIT_COMMITTER_NAME="ET-Notes test", GIT_COMMITTER_EMAIL="test@example.invalid",
               GIT_TERMINAL_PROMPT="0")

kernel32, user32 = ctypes.windll.kernel32, ctypes.windll.user32
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetTickCount.restype = wintypes.DWORD

results: list[tuple[str, bool, str]] = []


class Stop(Exception):
    pass


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail else ""), flush=True)
    return ok


# ---------------------------------------------------------------- helpers

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def remove_tree(path: Path) -> None:
    """Deletes a test folder. A junction in it (the test clone's .venv) is unlinked first: its target, the real
    .venv, stays as it is."""
    if not path.exists():
        return
    for folder, subfolders, _ in os.walk(path):
        for name in list(subfolders):
            full = os.path.join(folder, name)
            if os.path.isjunction(full) or os.path.islink(full):
                os.rmdir(full)
                subfolders.remove(name)

    def make_writable(function, file, _error):         # git keeps its object files read-only
        os.chmod(file, stat.S_IWRITE)
        function(file)

    shutil.rmtree(path, onexc=make_writable)


def run(args, cwd: Path, what: str, timeout: int = 300, env=None) -> str:
    done = subprocess.run([str(a) for a in args], cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env or GIT_ENV)
    if done.returncode != 0:
        raise Stop(f"{what} failed: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout.strip()


def git(cwd: Path, *args) -> str:
    return run(["git", "-c", "commit.gpgsign=false", *args], cwd, "git " + " ".join(str(a) for a in args))


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def wait_until_idle() -> None:
    """Test windows come to the front: wait until nobody types, so no keystroke lands in them."""
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    end = time.time() + max(120, IDLE * 10)
    while True:
        user32.GetLastInputInfo(ctypes.byref(info))
        if (kernel32.GetTickCount() - info.dwTime) / 1000 >= IDLE:
            return
        if time.time() > end:
            raise Stop("the keyboard or mouse kept being used; try again later")
        time.sleep(0.5)


def pid_running(pid: int) -> bool:
    handle = kernel32.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT: still running
    finally:
        kernel32.CloseHandle(handle)


def wait_gone(pid: int, timeout: float) -> bool:
    end = time.time() + timeout
    while pid_running(pid) and time.time() < end:
        time.sleep(0.2)
    return not pid_running(pid)


def unpacked_folders() -> set[str]:
    """The _MEI... folders in the temp folder, where a one-file exe unpacks itself while it runs."""
    buffer = ctypes.create_unicode_buffer(400)
    kernel32.GetTempPathW(400, buffer)
    return {folder.name for folder in Path(buffer.value).glob("_MEI*")}


LIST_TEST_PROCESSES = (
    "$out = $env:T_NOTES_TEST_OUT.ToLower(); ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process | "
    "Where-Object { $_.ProcessId -ne $PID -and ("
    "($_.ExecutablePath -and $_.ExecutablePath.ToLower().StartsWith($out)) -or "
    "($_.CommandLine -and $_.CommandLine.ToLower().Contains($out))) } | "
    "Select-Object ProcessId, ParentProcessId, Name)")


def test_processes(work: Path) -> list[dict]:
    """Programs running from a part's test folder: their exe, or the script on their command line, is in it."""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", LIST_TEST_PROCESSES],
                            env=dict(os.environ, T_NOTES_TEST_OUT=str(work)), capture_output=True, text=True,
                            timeout=60)
    if result.returncode or result.stderr.strip():
        raise RuntimeError("couldn't list the running programs: " + result.stderr.strip()[:200])
    return json.loads(result.stdout or "[]")


def stop_leftovers(work: Path, wait: float = 10) -> list[str]:
    """Test copies still running after a part has ended. A failed step can leave one behind, maybe with an error
    box on the screen. After a short wait they are ended: a one-file exe's inner process first, so its outer one
    can still clear away the unpacked files."""
    end = time.time() + wait
    found = test_processes(work)
    while found and time.time() < end:
        time.sleep(1)
        found = test_processes(work)
    pids = {p["ProcessId"] for p in found}
    inner = [p for p in found if p["ParentProcessId"] in pids]
    for p in inner + [p for p in found if p not in inner]:
        if p in inner or not wait_gone(p["ProcessId"], 5):
            subprocess.run(["taskkill", "/F", "/PID", str(p["ProcessId"])], capture_output=True)
    return [f"{p['Name']} {p['ProcessId']}" for p in found]


def run_key_value() -> str:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            return winreg.QueryValueEx(key, "T-Notes")[0]
    except OSError:
        return ""


# ---------------------------------------------------------------- talking to a test copy

class TestCopy:
    """A ET-Notes with its own data folder (and so its own single-instance name), test shortcuts Ctrl+Alt+F11 and
    Ctrl+Alt+F12 (draw mode), so it never fights the real ET-Notes for Ctrl+Alt+N or Ctrl+Alt+D."""

    def __init__(self, home: Path, **env):
        remove_tree(home)
        home.mkdir(parents=True)
        (home / "settings.json").write_text(json.dumps({"shortcut": "Ctrl+Alt+F11", "draw_shortcut": "Ctrl+Alt+F12",
                                                        "language": "en"}),
                                            encoding="utf-8")
        self.home = home
        self.checks = 0
        self.env = dict(os.environ, T_NOTES_HOME=str(home), T_NOTES_TEST="1", **env)
        self.server = "T-Notes-" + hashlib.sha1(f"{getpass.getuser()}|{home}".lower().encode()).hexdigest()[:12]

    def start(self, program: list, cwd: Path) -> subprocess.Popen:
        return subprocess.Popen([str(p) for p in program], env=self.env, cwd=str(cwd))

    def command(self, line: str, timeout_ms: int = 3000):
        socket = QLocalSocket()
        socket.connectToServer(self.server)
        if not socket.waitForConnected(timeout_ms):
            raise ConnectionError("the test copy of ET-Notes doesn't answer")
        socket.write((line + "\n").encode("utf-8"))
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        data, end = bytes(socket.readAll()), time.time() + timeout_ms / 1000      # (a fast answer is here already)
        while not data.endswith(b"\n") and time.time() < end:
            socket.waitForReadyRead(100)
            data += bytes(socket.readAll())
        socket.disconnectFromServer()
        return json.loads(data.decode("utf-8")) if data.strip() else None

    def wait_for(self, test, timeout: float, what: str) -> dict:
        end, last = time.time() + timeout, None
        while time.time() < end:
            try:
                last = self.command("state")
                if last and test(last):
                    return last
            except (ConnectionError, ValueError):
                pass
            time.sleep(0.2)
        shown = {k: last.get(k) for k in ("pid", "version", "update", "checking", "quiet", "dialogs")} if last else None
        raise Stop(f"timed out waiting for: {what} (last state: {json.dumps(shown, ensure_ascii=False)[:400]})")

    def check_by_itself(self, timeout: float = 120) -> dict:
        """The check of every hour, which nobody asked for, and what ET-Notes then does by itself."""
        self.checks += 1
        self.command("update_check quiet")
        return self.wait_for(lambda s: not s["checking"] and s["update"] != "installing", timeout, "a check by itself")

    def idle(self, seconds: float) -> None:
        """Lets ET-Notes think that nobody has touched the keyboard and the mouse for so long."""
        self.command(f"pretend_idle {seconds}")

    def restarted(self, pid: int, what: str, timeout: float = 90) -> dict:
        """The state of the copy that took over from the one with this pid."""
        return self.wait_for(lambda s: s["pid"] != pid, timeout, what)

    def log(self) -> str:
        path = self.home / "t-notes.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def quit(self) -> None:
        """Quits whatever copy answers in this data folder, and waits until it is gone."""
        try:
            pid = (self.command("state", 1500) or {}).get("pid")
            self.command("quit", 1500)
        except (ConnectionError, ValueError):
            return
        if pid and not wait_gone(pid, 15):
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)

    def no_errors(self) -> None:
        problems = [line for line in self.log().splitlines() if ("Traceback" in line or "Error" in line)
                    and "update failed" not in line]                      # (those are the tests' own bad versions)
        check("no errors in the log", not problems, "; ".join(problems[:3]))


# ---------------------------------------------------------------- 1. the built exe

def build_test_exe(work: Path) -> Path:
    """These sources with VERSION 9.9.9, built like tools\\build_exe.cmd. Reused while the sources stay the same."""
    stamp = hashlib.sha256()
    for name in SOURCES:
        stamp.update((ROOT / name).read_bytes())
    for folder in FOLDERS:
        for file in sorted((ROOT / folder).rglob("*")):
            if file.is_file():
                stamp.update(file.relative_to(ROOT).as_posix().encode() + file.read_bytes())
    exe, stamp_file = work / "dist" / "ET-Notes.exe", work / "sources.sha256"
    if exe.exists() and stamp_file.exists() and stamp_file.read_text() == stamp.hexdigest():
        print("Using the 9.9.9 test exe built before (the sources are the same).", flush=True)
        return exe
    print("Building the 9.9.9 test exe (a minute or two)...", flush=True)
    remove_tree(work)
    src = work / "src"
    src.mkdir(parents=True)
    for name in SOURCES:
        shutil.copy2(ROOT / name, src / name)
    for folder in FOLDERS:
        shutil.copytree(ROOT / folder, src / folder)
    text = (src / "tnotes.py").read_text(encoding="utf-8")
    (src / "tnotes.py").write_text(re.sub(r'^VERSION = "[^"]+"', 'VERSION = "9.9.9"', text, count=1, flags=re.M),
                                   encoding="utf-8")
    root = os.environ.get("SystemRoot", r"C:\Windows")
    env = dict(os.environ, PATH=f"{root}\\System32;{root};{root}\\System32\\Wbem")    # as in build_exe.cmd
    run([PYTHON, "-m", "PyInstaller", src / "tnotes.spec", "--noconfirm", "--clean", "--distpath", work / "dist",
         "--workpath", work / "build"], src, "building the 9.9.9 test exe", timeout=900, env=env)
    stamp_file.write_text(stamp.hexdigest())
    return exe


class FakeGitHub:
    """Answers like GitHub's "latest release" (GET /latest) and serves the exe (GET /ET-Notes.exe), on 127.0.0.1."""

    def __init__(self):
        self.requests: list[str] = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                owner.requests.append(self.path)
                if self.path == "/latest":
                    body, kind = json.dumps(owner.release()).encode("utf-8"), "application/json"
                elif self.path == "/ET-Notes.exe":
                    body, kind = owner.data, "application/octet-stream"
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def offer(self, tag: str, data: bytes, digest: str = "") -> None:
        """The newest release from now on; digest: a wrong checksum."""
        self.tag, self.data = tag, data
        self.digest = "sha256:" + (digest or hashlib.sha256(data).hexdigest())

    def downloads(self) -> int:
        return self.requests.count("/ET-Notes.exe")

    def release(self) -> dict:
        return {"tag_name": self.tag, "html_url": self.base + "/release", "draft": False, "prerelease": False,
                "body": "What's new in 9.9.9:\n- A test version\n- Made by tools/check_update.py\n\nDownload ...",
                "assets": [{"name": "ET-Notes.exe", "size": len(self.data), "digest": self.digest,
                            "browser_download_url": self.base + "/ET-Notes.exe", "state": "uploaded"}]}

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def check_exe() -> None:
    print("\n== The built exe updates itself from a release", flush=True)
    if not DIST_EXE.exists():
        raise Stop(f"{DIST_EXE} doesn't exist: build it with tools\\build_exe.cmd")
    newest_source = max((ROOT / name).stat().st_mtime for name in SOURCES if name.endswith(".py"))
    if DIST_EXE.stat().st_mtime < newest_source:
        raise Stop(f"{DIST_EXE} is older than the sources: build it again with tools\\build_exe.cmd")
    work = OUT / "exe"
    test_exe = build_test_exe(work / "build-9.9.9")
    folder = work / "installed"
    remove_tree(folder)
    folder.mkdir(parents=True)
    installed = folder / "T-Notes.exe"
    shutil.copy2(DIST_EXE, installed)
    dist_sha, test_sha = sha256(DIST_EXE), sha256(test_exe)
    github = FakeGitHub()
    github.offer("v9.9.9", test_exe.read_bytes(), digest="0" * 64)
    copy = TestCopy(work / "home", T_NOTES_UPDATE_URL=github.base + "/latest")
    unpacked_before = unpacked_folders()
    process = copy.start([installed, "--tray"], folder)

    def files() -> list[str]:
        return sorted(p.name for p in folder.iterdir())

    def unchanged(state: dict) -> bool:
        """The old version goes on: the same program, and nobody was disturbed."""
        return state["pid"] == first_pid and sha256(installed) == dist_sha and not state["dialogs"] \
            and not state["visible"]

    try:
        state = copy.wait_for(lambda s: True, 30, "the exe to start")
        check(f"the installed exe runs version {VERSION}", state["version"] == VERSION, state["version"])
        first_pid = state["pid"]
        copy.idle(0)                                              # someone uses the computer

        # A damaged download: by itself nothing changes and nothing pops up; when someone asked, ET-Notes says so
        for _ in range(4):
            state = copy.check_by_itself()
        check("a damaged download is refused, without a word when nobody asked", unchanged(state)
              and files() == ["T-Notes.exe"], f"{files()} {state['dialogs']}")
        check("it isn't tried again and again (three times)", github.downloads() == 3, ", ".join(github.requests))
        check("the blue button says Update", state["update"] == "available" and state["update_button"] == "Update",
              f"{state['update']}, {state['update_button']}")
        wait_until_idle()
        copy.command("update_install")
        state = copy.wait_for(lambda s: s["dialogs"], 60, "the damaged download to be refused")
        text = state["dialogs"][0]
        check("a damaged download is refused", "damaged" in text and "download page is open" in text, text[:160])
        check("the exe stays as it was", sha256(installed) == dist_sha)
        check("nothing half-downloaded is left", files() == ["T-Notes.exe"], ", ".join(files()))
        check("the update can be tried again", state["update"] == "available" and state["pid"] == first_pid)
        copy.command("close_dialogs")
        copy.command("hide")

        # The checksum is right, but it isn't a program
        github.offer("v9.9.10", b"This is no program. " * 300_000)
        state = copy.check_by_itself()
        check("a new version that doesn't start isn't used", unchanged(state) and state["update"] == "available"
              and files() == ["T-Notes.exe"] and copy.log().count("update failed") == 5,
              f"{state['update']} {files()} {copy.log().splitlines()[-1]}")

        # The right download: it waits until nobody uses the computer; then swap, restart as 9.9.9, the old exe goes
        github.offer("v9.9.11", test_exe.read_bytes())
        before = github.downloads()
        state = copy.check_by_itself()
        check("a new version is downloaded by itself, and waits while the computer is used", unchanged(state)
              and state["update"] == "restart" and files() == ["T-Notes.exe", "T-Notes.new.exe"],
              f"{state['update']} {files()}")
        check("the blue button says Restart", state["update_button"] == "Restart", state["update_button"])
        state = copy.check_by_itself()
        check("the next check doesn't download it again", state["update"] == "restart"
              and github.downloads() == before + 1, ", ".join(github.requests))
        copy.command("type_task half typed")
        copy.idle(3600)
        time.sleep(3)
        state = copy.command("state")
        check("it waits too while a task is half typed", unchanged(state) and not state["quiet"], str(state["quiet"]))
        copy.command("type_task ")
        state = copy.restarted(first_pid, "ET-Notes to restart by itself")
        check("then ET-Notes restarts by itself as version 9.9.9", state["version"] == "9.9.9", state["version"])
        check("the exe file is now version 9.9.9", sha256(installed) == test_sha)
        check("the old copy closed", wait_gone(first_pid, 15))
        check("the new copy stays in the tray, like the old one", not state["visible"])
        check("the new copy knows it was updated", "started after an update, version 9.9.9" in copy.log())
        check("the new copy has no update waiting", state["update"] is None and not state["update_button"])
        end = time.time() + 25
        while len(files()) > 1 and time.time() < end:
            time.sleep(0.5)
        check("the old exe is deleted (only T-Notes.exe is left)", files() == ["T-Notes.exe"], ", ".join(files()))

        # The release says 9.9.11, and what came with it is still 9.9.9: installing it again wouldn't help
        copy.idle(3600)
        before = github.downloads()
        state = copy.check_by_itself()
        check("a release isn't installed a second time by itself", state["update"] == "available"
              and state["update_button"] == "Update" and github.downloads() == before, ", ".join(github.requests))
        check("the tests' own checks are the only ones", github.requests.count("/latest") == copy.checks,
              f"{copy.checks}: {', '.join(github.requests)}")
    except Stop as problem:
        check("exe update run", False, str(problem))
    finally:
        copy.quit()
        try:
            process.wait(15)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        github.close()
    leftovers = stop_leftovers(work)
    check("no test copy is left running", not leftovers, ", ".join(leftovers))
    end = time.time() + 15
    while unpacked_folders() - unpacked_before and time.time() < end:
        time.sleep(0.3)
    left = unpacked_folders() - unpacked_before
    check("no unpacked files are left in the temp folder", not left, ", ".join(sorted(left)))
    check("dist\\ET-Notes.exe is not touched", sha256(DIST_EXE) == dist_sha)
    copy.no_errors()


# ---------------------------------------------------------------- 2. a copy from GitHub

def build_starter(app: Path) -> None:
    run([CSC, "/nologo", "/target:winexe", "/optimize+", r"/win32icon:assets\t-notes.ico",
         "/reference:System.Windows.Forms.dll", "/out:T-Notes.exe", r"launcher\TNotesLauncher.cs"], app,
        "building the test clone's T-Notes.exe")


def commit(src: Path, message: str, file: Path, text: str) -> str:
    """A new commit in the test repository: text is added at the end of file."""
    with file.open("a", encoding="utf-8") as f:
        f.write(text)
    git(src, "add", "-A")
    git(src, "commit", "-q", "-m", message)
    return git(src, "rev-parse", "HEAD")


def publish(src: Path, origin: Path, message: str, file: Path, text: str) -> str:
    """A new commit, pushed to the test "GitHub" (a bare repository)."""
    head = commit(src, message, file, text)
    git(src, "push", "-q", str(origin), "main")
    return head


def check_git() -> None:
    print("\n== A copy from GitHub updates itself with git pull", flush=True)
    if not CSC.exists():
        raise Stop(f"{CSC} is missing (it comes with Windows' .NET Framework 4)")
    work = OUT / "git"
    remove_tree(work)
    src, origin, app = work / "src", work / "origin.git", work / "app"
    src.mkdir(parents=True)
    for name in SOURCES:
        shutil.copy2(ROOT / name, src / name)
    for folder in FOLDERS:
        shutil.copytree(ROOT / folder, src / folder)
    git(src, "init", "-q", "-b", "main")
    git(src, "add", "-A")
    git(src, "commit", "-q", "-m", "ET-Notes (test copy)")
    base = git(src, "rev-parse", "HEAD")
    first = commit(src, "Test update 1", src / "CHANGES-test.txt", "1\n")
    git(work, "clone", "-q", "--bare", src, origin)
    git(work, "clone", "-q", origin, app)
    git(app, "reset", "-q", "--hard", base)                       # one commit behind GitHub
    _winapi.CreateJunction(str(ROOT / ".venv"), str(app / ".venv"))     # the clone uses the real .venv
    build_starter(app)
    copy = TestCopy(work / "home")
    program = (src / "tnotes.py").read_bytes()
    with (app / "store.py").open("a", encoding="utf-8") as f:     # changed by hand, not known to git: it has to stay
        f.write("# my own line\n")

    def head() -> str:
        return git(app, "rev-parse", "HEAD")

    try:
        copy.start([app / "T-Notes.exe", "--tray"], app).wait(15)  # the starter starts ET-Notes and ends
        state = copy.wait_for(lambda s: s["version_text"] != VERSION, 30, "the test clone to start")
        check("the version line shows the commit", base[:7] in state["version_text"], state["version_text"])
        pid = state["pid"]
        copy.idle(0)                                              # someone uses the computer

        # Asked for: it shows what is new first
        wait_until_idle()
        copy.command("update_check")
        state = copy.wait_for(lambda s: s["dialogs"], 30, "the question to install")
        text = state["dialogs"][0]
        check("asking shows what is new", "A new version of ET-Notes is ready" in text and "Test update 1" in text,
              text[:160])
        copy.command("close_dialogs")
        copy.command("hide")
        state = copy.command("state")
        check("Later keeps the update waiting", state["update"] == "available" and state["update_button"] == "Update"
              and head() == base, f"{state['update']}, {state['update_button']}")

        # By itself: pulled at once, and it restarts when nobody uses the computer (30 seconds, its window is hidden)
        state = copy.check_by_itself()
        check("a new commit is pulled by itself, and waits while the computer is used", state["pid"] == pid
              and state["update"] == "restart" and head() == first and not state["dialogs"] and not state["visible"],
              f"{state['update']} {head()[:7]} {state['dialogs']}")
        check("the blue button says Restart", state["update_button"] == "Restart", state["update_button"])
        copy.idle(29)
        time.sleep(2.5)
        check("29 seconds aren't enough", copy.command("state")["pid"] == pid)
        copy.idle(30)
        state = copy.restarted(pid, "ET-Notes to restart by itself")
        check("after 30 seconds ET-Notes restarts by itself, still in the tray", not state["visible"]
              and state["update"] is None, f"{state['visible']} {state['update']}")
        check("the old copy closed", wait_gone(pid, 15))
        check("the new copy knows it was updated", "started after an update" in copy.log())
        pid = state["pid"]

        # With its window open (not in front), an older note in it: five minutes, and all of it comes back
        copy.idle(0)
        copy.command("type_note The older note")
        copy.command("type_note The newer note")
        copy.command("open_note The older note")
        wait_until_idle()
        copy.command("show_quietly")
        publish(src, origin, "Test update 2", src / "CHANGES-test.txt", "2\n")
        state = copy.check_by_itself()
        copy.idle(299)
        time.sleep(2.5)
        check("with its window open 299 seconds aren't enough", state["update"] == "restart"
              and copy.command("state")["pid"] == pid, str(state["update"]))
        copy.idle(300)
        state = copy.restarted(pid, "ET-Notes to restart with its window open")
        check("after five minutes it restarts, and its window is open again without taking the keys", state["visible"]
              and not state["minimized"] and state["foreground"] != state["window"],
              f"{state['visible']} {state['minimized']} {state['foreground'] == state['window']}")
        check("the same note is open", state["open_note"] == "The older note"
              and state["notes"] == ["The newer note", "The older note"], f"{state['open_note']} of {state['notes']}")
        pid = state["pid"]

        # Pulled from outside ET-Notes, and its window minimised
        copy.idle(0)
        wait_until_idle()
        copy.command("show_quietly minimized")
        publish(src, origin, "Test update 3", src / "CHANGES-test.txt", "3\n")
        git(app, "pull", "-q", "--ff-only")
        state = copy.check_by_itself()
        check("after a pull from outside it waits for a restart too", state["pid"] == pid
              and state["update"] == "restart" and state["update_button"] == "Restart",
              f"{state['update']}, {state['update_button']}")
        copy.idle(30)
        state = copy.restarted(pid, "ET-Notes to restart after the pull from outside")
        check("a minimised window counts as hidden, and stays minimised", state["minimized"], str(state["minimized"]))
        pid = state["pid"]
        copy.command("hide")

        # A new version that doesn't start: taken back
        copy.idle(3600)
        good = head()
        for name, code in (("isn't Python any more", "this isn't Python\n"),
                           ("stops while it starts", "")):
            text = program if code else program.replace(b"        self.settings = Settings(SETTINGS_PATH)",
                                                        b"        self.settings = Settings(NO_SUCH_NAME)")
            (src / "tnotes.py").write_bytes(text)
            broken = publish(src, origin, f"A version that {name}", src / "tnotes.py", code or "# broken\n")
            state = copy.check_by_itself()
            check(f"a version that {name} is taken back", state["pid"] == pid and head() == good != broken
                  and state["update"] == "available" and not state["dialogs"]
                  and ("SyntaxError" if code else "NameError") in copy.log(),
                  f"{state['update']} {head()[:7]} {copy.log().splitlines()[-1]}")
        wait_until_idle()
        copy.command("update_install")
        state = copy.wait_for(lambda s: s["dialogs"], 60, "the message that it doesn't start")
        check("when someone asked, ET-Notes says why", "doesn't start on this computer" in state["dialogs"][0]
              and "NO_SUCH_NAME" in state["dialogs"][0], state["dialogs"][0][:200])
        copy.command("close_dialogs")
        copy.command("hide")

        # Its repair, with a new starter
        copy.idle(0)
        (src / "tnotes.py").write_bytes(program)
        starter_before = sha256(app / "T-Notes.exe")
        repaired = publish(src, origin, "The repair, and a new starter", src / "launcher" / "TNotesLauncher.cs",
                           "// a test change\n")
        state = copy.check_by_itself()
        check("the repaired version is pulled again", state["update"] == "restart" and head() == repaired,
              f"{state['update']} {head()[:7]}")
        check("the starter is built again", sha256(app / "T-Notes.exe") != starter_before)
        wait_until_idle()
        copy.command("update_check")
        state = copy.wait_for(lambda s: s["dialogs"], 30, "the question to restart")
        check("asking offers the restart, and shows what is new", "you can restart it now" in state["dialogs"][0]
              and "The repair" in state["dialogs"][0], state["dialogs"][0][:300])
        copy.command("accept_dialogs")
        state = copy.restarted(pid, "ET-Notes to restart when asked to")
        check("Restart does it right away, with the window in front", state["visible"], str(state["visible"]))
        check("the old copy closed", wait_gone(pid, 15))
        end = time.time() + 25
        while list(app.glob("T-Notes.old-*.exe")) and time.time() < end:
            time.sleep(0.5)
        left = [p.name for p in app.glob("T-Notes.old-*.exe")] + [p.name for p in app.glob("build-new")]
        check("the old starter is deleted, nothing is left over", not left, ", ".join(left))
        changes = git(app, "status", "--porcelain", "--untracked-files=no")
        check("the updates changed nothing by hand, and a change made by hand is still there", changes == "M store.py"
              and (app / "store.py").read_text(encoding="utf-8").endswith("# my own line\n"), changes[:200])
        check("the new starter runs ET-Notes again", copy.command("state")["update"] is None)
    except Stop as problem:
        check("git update run", False, str(problem))
    finally:
        copy.quit()
        junction = app / ".venv"
        if os.path.isjunction(junction):
            os.rmdir(junction)                     # the link only; the real .venv stays
    leftovers = stop_leftovers(work)
    check("no test copy is left running", not leftovers, ", ".join(leftovers))
    copy.no_errors()


def main() -> int:
    app = QCoreApplication(sys.argv)  # noqa: F841 - QLocalSocket needs it
    run_before, real_before = run_key_value(), REAL_HOME.exists()
    for name, part in (("--skip-exe", check_exe), ("--skip-git", check_git)):
        if name in ARGS:
            continue
        try:
            part()
        except Exception as problem:  # noqa: BLE001 - report it and go on with the other part
            check(part.__name__, False, f"{type(problem).__name__}: {problem}")
    print()
    check("the start-with-Windows list is not touched", run_key_value() == run_before)
    check("the real data folder is not touched", REAL_HOME.exists() == real_before)
    failed = [name for name, ok, _ in results if not ok]
    print()
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
