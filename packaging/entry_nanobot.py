"""Frozen entry for the packaged nanobot WebUI (onedir, no TUI).

v5 (windowed build: no terminal window, everything still logged):

- The EXE is built ``console=False`` (spec), so double-clicking it opens
  nothing but the native shell window / gateway - no terminal window
  flashes up or lingers ("Keep this terminal open" is gone).
- Because there is no console to read, ALL output that used to go to the
  terminal is written to a launch log instead: ``launch.log`` next to the
  EXE (``{app}\\launch.log``) with a fallback copy at
  ``%LOCALAPPDATA%\\nanobot\\launch.log`` (read-only install dirs). The log
  carries: [START]/[ARGV] session start, every print/rich-console line of
  the launcher (incl. "WebUI ready", URLs, port-conflict notices, log-tail
  dumps, gateway child stdout), [SHELL]/[FALLBACK] how the WebUI was
  opened, [OPEN]/[CLOSE]/[STOP] shell window lifecycle, [EXIT]/[EXIT-ERR]/
  [CRASH] terminations with tracebacks. Usage/session logs continue to be
  written by the gateway itself under %USERPROFILE%\\.nanobot\\logs (pointed
  to in a [LOGS] event).
- No arguments (double-click / shortcut): behave like
  ``nanobot webui --yes``. The WebUI opens in a **native WebView2 window**
  (pywebview edgechromium backend). Closing the window stops the background
  gateway so no process lingers. Any shell failure (missing pywebview/
  WebView2 runtime, window creation error) falls back to the plain system
  browser (``os.startfile``) and is logged as [FALLBACK]. The shell can be
  disabled with ``NANOBOT_NO_SHELL=1`` (headless CI smoke test).
- Port probing: 8765 first, then 8766-8770 fallback.
- ``-m nanobot ...``: the gateway runtime spawns its background child as
  ``[python_executable, "-m", "nanobot", "gateway", "--foreground", ...]``.
  When frozen, ``python_executable`` is this very EXE, so translate the
  ``-m nanobot`` prefix back to a plain subcommand invocation.
- Any failure is made visible instead of a silent death: traceback written
  to ``webui-errors.log`` next to the EXE (and %LOCALAPPDATA%), logged as
  [CRASH], and - in the windowed build where there is no terminal to pause
  in - surfaced via a Win32 MessageBox so a double-click user always sees
  what went wrong.
"""
from __future__ import annotations

import io
import os
import socket
import subprocess
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

_DEFAULT_PORT = 8765
_FALLBACK_PORTS = (8766, 8767, 8768, 8769, 8770)

_LAUNCH_LOG = None          # set by _install_launch_log()
_ORIG_OUT = None            # pre-redirect sys.stdout (may be None in a windowed build)
_ORIG_ERR = None           # pre-redirect sys.stderr
_LAUNCH_LOG_MAX_BYTES = 256 * 1024  # rotate launch.log beyond this size


def _port_free(port: int) -> bool:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _launch_log_paths() -> list[Path]:
    """launch.log next to the EXE, plus a %LOCALAPPDATA% fallback copy.

    {app} may be read-only (or the user may point the install elsewhere);
    the LOCALAPPDATA copy is writable and survives either way, same policy
    as the error log.
    """
    paths: list[Path] = []
    exe_path = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__).parent
    if getattr(sys, "frozen", False):
        paths.append(exe_path.parent / "launch.log")
    localappdata = os.environ.get("LOCALAPPDATA")
    if localappdata:
        paths.append(Path(localappdata) / "nanobot" / "launch.log")
    return paths


class _LaunchLogTee:
    """Thread-safe write-through tee: original console stream (if any) + launch.log files.

    Installs itself as both sys.stdout and sys.stderr. Everything the
    launcher prints - rich console lines ("WebUI ready", URLs,
    port-conflict notices, gateway log tails), our [EVENT] tags, and any
    traceback - lands in launch.log, because a windowed (console=False)
    EXE opened by double-click has no terminal left to read.

    Console forwarding goes to a SINGLE target (original stdout, falling
    back to original stderr): on a real terminal stdout and stderr are
    the same window, and writing both would display every line twice.
    """

    def __init__(self, original, original_err, log_paths: list[Path]):
        self._orig = original
        self._orig_err = original_err
        # single forwarding target - see class docstring
        self._console = original if original is not None else original_err
        self._files: list[io.TextIOWrapper] = []
        for p in log_paths:
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                # keep the log bounded: it is appended on every start, so
                # rotate an oversized one to .old (previous round kept,
                # the round before that is dropped)
                try:
                    if p.exists() and p.stat().st_size > _LAUNCH_LOG_MAX_BYTES:
                        p.replace(p.with_suffix(p.suffix + ".old"))
                except OSError:
                    pass
                self._files.append(p.open("a", encoding="utf-8"))
            except OSError:
                continue  # read-only dir - the next path takes it
        self._lock = threading.Lock()
        self.encoding = "utf-8"
        self.closed = False

    def write(self, s: str) -> int:
        if not isinstance(s, str):
            s = str(s)
        if self._console is not None:
            try:
                self._console.write(s)
            except Exception:  # noqa: BLE001 - dead terminal streams must never crash
                pass
        with self._lock:
            for fh in self._files:
                try:
                    fh.write(s)
                except Exception:  # noqa: BLE001 - OSError (EIO/full) and ValueError (closed)
                    pass
        return len(s)

    def flush(self) -> None:
        if self._console is not None:
            try:
                self._console.flush()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            for fh in self._files:
                try:
                    fh.flush()
                except Exception:  # noqa: BLE001
                    pass

    # io contract pieces that third-party code may probe
    def isatty(self) -> bool:
        return False

    def fileno(self):
        if self._console is not None:
            try:
                return self._console.fileno()
            except (AttributeError, io.UnsupportedOperation):
                pass
        raise io.UnsupportedOperation("the launch-log tee has no raw file descriptor")

    def __getattr__(self, name):
        # Forward any other attribute to the original stream so stdlib
        # code keeps working (writable probes etc.).
        base = self._console
        if base is not None:
            return getattr(base, name)
        raise AttributeError(name)


def _event(tag: str, msg: str = "") -> None:
    """Append a timestamped [tag] marker line to the launch log (+ terminal)."""
    ts = datetime.now().isoformat(timespec="seconds")
    line = f"{ts} [{tag}] {msg}".rstrip() + "\n"
    if _LAUNCH_LOG is not None:
        try:
            _LAUNCH_LOG.write(line)
            _LAUNCH_LOG.flush()
            return
        except Exception:  # noqa: BLE001
            pass
    try:
        print(line, flush=True)
    except Exception:  # noqa: BLE001
        pass


def _install_launch_log() -> None:
    """Rebind stdout/stderr to the launch-log tee; log [START]/[ARGV]/[LOGS]."""
    global _LAUNCH_LOG, _ORIG_OUT, _ORIG_ERR
    if _LAUNCH_LOG is not None or not getattr(sys, "frozen", False):
        return
    _ORIG_OUT, _ORIG_ERR = sys.stdout, sys.stderr
    log_paths = _launch_log_paths()
    _LAUNCH_LOG = _LaunchLogTee(_ORIG_OUT, _ORIG_ERR, log_paths)
    sys.stdout = _LAUNCH_LOG
    sys.stderr = _LAUNCH_LOG
    exe = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
    _event("START", f"{exe} py={sys.version.split()[0]} frozen=True")
    _event("ARGV", " ".join(sys.argv[1:]) or "(none - double-click)")
    userprofile = os.environ.get("USERPROFILE", "")
    if userprofile:
        _event(
            "LOGS",
            f"usage/session logs: {userprofile}\\.nanobot\\logs"
            f" (gateway: nanobot gateway logs) - launcher log: {log_paths[0]}",
        )


def _show_error_box(title: str, text: str) -> None:
    """Windowed build has no terminal to pause in: surface fatal errors as a
    Win32 MessageBox so a double-click user always sees what happened."""
    if not (getattr(sys, "frozen", False) and sys.platform == "win32"):
        return
    # A console is attached (someone ran Nanobot.exe from a terminal): skip.
    attached = False
    base = _ORIG_OUT if _ORIG_OUT is not None else getattr(sys, "__stdout__", None)
    if base is not None:
        try:
            attached = base.isatty()
        except Exception:  # noqa: BLE001
            attached = False
    if attached:
        return
    try:
        import ctypes
        MB_ICONERROR = 0x10
        ctypes.windll.user32.MessageBoxW(0, text, title, MB_ICONERROR)
    except Exception:  # noqa: BLE001 - never crash from the crash handler
        pass


def _choose_webui_port() -> int | None:
    """Return _DEFAULT_PORT if free, else the first free fallback port."""
    if _port_free(_DEFAULT_PORT):
        return _DEFAULT_PORT
    for cand in _FALLBACK_PORTS:
        if _port_free(cand):
            return cand
    return None


def _err_log_paths() -> list[Path]:
    paths: list[Path] = []
    exe_path = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__).parent
    paths.append(exe_path.parent / "webui-errors.log" if getattr(sys, "frozen", False) else exe_path / "webui-errors.log")
    localappdata = os.environ.get("LOCALAPPDATA")
    if localappdata:
        paths.append(Path(localappdata) / "nanobot" / "webui-errors.log")
    return paths


def _write_error_log(text: str) -> Path | None:
    for path in _err_log_paths():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(text)
                fh.write("\n")
            return path
        except OSError:
            continue
    return None


def _prepare_argv(argv: list[str]) -> list[str]:
    if not getattr(sys, "frozen", False):
        return argv
    if len(argv) >= 2 and argv[0] == "-m" and argv[1] == "nanobot":
        _event("SUBCMD", " ".join(argv[2:]) or "(none)")
        # A gateway subcommand's --port is the GATEWAY HEALTH port, not the
        # WebUI port (the WebUI port is channels.websocket.port, which the
        # gateway child inherits from ~/.nanobot config). Spell it out so
        # launch.log never gets read as "why did the WebUI open on X" when
        # the number visible here is actually the health endpoint.
        if len(argv) > 2 and argv[2] == "gateway" and "--port" in argv:
            try:
                _event(
                    "PORT",
                    "gateway health port "
                    + argv[argv.index("--port") + 1]
                    + " (not the WebUI port; the WebUI follows the ~/.nanobot config)",
                )
            except IndexError:
                pass
        return argv[2:]
    if not argv:
        chosen = _choose_webui_port()
        args = ["webui", "--yes"]
        if chosen is not None and chosen != _DEFAULT_PORT:
            args += ["--port", str(chosen)]
            _event("PORT", f"default {_DEFAULT_PORT} busy, passing --port {chosen}")
        else:
            _event(
                "PORT",
                f"default {_DEFAULT_PORT} free, no --port override "
                "(final WebUI port still follows the ~/.nanobot config "
                "when it pins one)",
            )
        return args
    _event("ARGV-EXPLICIT", " ".join(argv))
    return argv


def _patch_browser_for_frozen() -> None:
    """Make the default browser open work under freeze.

    ``nanobot.cli.webui_support._launch_browser`` on Windows delegates to
    ``nanobot.cli.windows_browser.launch_browser``, which re-executes
    ``[sys.executable, "-I", "-S", windows_browser.py, "--serve"]`` to open
    the browser in a separate helper process. Frozen, ``sys.executable`` is
    this EXE, so the helper child can never run and the launch always falls
    back to "Could not open a browser automatically".

    The replacement depends on whether the native shell is enabled
    (see _shell_enabled()): the WebView2 window blocks until closed and
    stops the gateway on close; the plain fallback keeps the v3 behaviour
    (``os.startfile`` opens the default system browser, non-blocking).
    """
    if not getattr(sys, "frozen", False):
        return
    import nanobot.cli.webui_support as support

    if _shell_enabled():
        support._launch_browser = _launch_webview_window
    else:
        def _startfile_browser(url: str) -> bool:
            try:
                os.startfile(url)  # noqa: S606 - intentional: open the default browser
                return True
            except OSError:
                return False
        support._launch_browser = _startfile_browser  # noqa: SLF001 - intentional packaging patch


def _shell_enabled() -> bool:
    """True when the native pywebview shell is wanted and usable.

    Disabled by the NANOBOT_NO_SHELL=1 env var (headless smoke test), and
    degraded automatically when the frozen environment lacks the pieces
    (pywebview / pythonnet not bundled, or Windows only - pywebview's
    edgechromium backend needs WebView2 + WinForms).
    """
    if os.environ.get("NANOBOT_NO_SHELL") == "1":
        return False
    if not getattr(sys, "frozen", False) or sys.platform != "win32":
        return False
    for mod in ("webview", "pythonnet"):
        try:
            __import__(mod)
        except Exception:  # noqa: BLE001 - missing collection degrades to browser
            print(f"Shell unavailable ({mod} missing), using system browser.", flush=True)
            return False
    return True


def _webview2_runtime_missing() -> bool:
    r"""Registry probe for the Evergreen WebView2 Runtime (both HK views).

    Mirrors the KLinePlayground installer_source pattern: the runtime client
    key lives under SOFTWARE\WOW6432Node\... in the 64-bit view. Absence
    means the window would fail to create -> caller falls back to browser.
    """
    import winreg

    client = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for hive, key in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
        (winreg.HKEY_LOCAL_MACHINE, client),
        (winreg.HKEY_CURRENT_USER, client),
    ):
        try:
            with winreg.OpenKey(hive, key) as k:
                try:
                    pv, _ = winreg.QueryValueEx(k, "pv")
                except OSError:
                    return False
                return not pv or pv == "0.0.0.0"
        except OSError:
            continue
    return True


def _storage_path() -> str:
    """WebView2 user-data dir next to the install, inside a writable tree.

    pywebview defaults the user-data folder to EXE-side; keep it EXPLICIT
    (pywebview ref issue #1071) so a read-only install location never leaks
    a stray `Nanobot.exe.WebView2` tree. {localappdata} is user-writable and
    survives both default and custom install dirs; the .iss removes it on
    uninstall.
    """
    localappdata = os.environ.get("LOCALAPPDATA", str(Path.home()))
    return str(Path(localappdata) / "nanobot" / "webview2")


def _stop_background_gateway() -> None:
    """Stop the shared background gateway from this EXE (self-reference).

    Same mechanism the Inno uninstall hook uses: `Nanobot.exe -m nanobot
    gateway stop` (the entry shim translates the -m prefix back to a plain
    subcommand), then a belt-and-braces hard kill of our own Nanobot.exe
    children that survived - scoped to OUR process tree (never the
    user's other installs), so the launcher survives to log [STOP] and
    its own clean [EXIT].
    """
    exe = sys.executable if getattr(sys, "frozen", False) else sys.argv[0]
    try:
        subprocess.run(
            [exe, "-m", "nanobot", "gateway", "stop"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=15,
        )
    except Exception:  # noqa: BLE001 - stop is best-effort
        pass
    for pid in _list_nanobot_pids():
        try:
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=10,
            )
        except Exception:  # noqa: BLE001
            pass


def _launch_webview_window(url: str) -> bool:
    """Open the WebUI in a native WebView2 window; stop gateway on close.

    Blocks until the window is closed. On close the shared background
    gateway is stopped so no Nanobot process lingers (desktop-app
    expectation). If the WebView2 Runtime is missing or the window fails
    to start, degrade to the plain browser: the gateway then keeps
    running in the background, which matches the upstream `nanobot webui`
    detach model and the v3 field behaviour.
    """
    if _webview2_runtime_missing():
        _event(
            "FALLBACK",
            "WebView2 Runtime not found; opening the system browser instead. "
            "Install the WebView2 Runtime (offered by the installer task or "
            "microsoft.com/webview2) to get the native window.",
        )
        try:
            os.startfile(url)  # noqa: S606
            _event("OPEN", f"system browser -> {url}")
            return True
        except OSError:
            _event("OPEN-ERR", f"system browser launch failed for {url}")
            return False

    _event("SHELL", "native WebView2 window")
    import webview

    webview.create_window(
        "nanobot WebUI", url,
        width=1280, height=860, min_size=(900, 600), confirm_close=False,
    )
    try:
        webview.start(gui="edgechromium", storage_path=_storage_path())
    except BaseException:  # noqa: BLE001 - window errors degrade to browser
        _event(
            "SHELL-ERR",
            "window start failed, degrading to system browser: "
            + "".join(traceback.format_exc()).splitlines()[-1],
        )
        log_path = _write_error_log(
            f"===== webview shell error at {datetime.now().isoformat(timespec='seconds')} =====\n"
            + "".join(traceback.format_exc())
        )
        if log_path is not None:
            _event("SHELL-ERR", f"details in {log_path}")
        try:
            os.startfile(url)  # noqa: S606 - keep the WebUI reachable
            _event("OPEN", f"system browser (fallback) -> {url}")
        except OSError:
            pass
        return True

    _event("CLOSE", "window closed")
    _stop_background_gateway()
    _event("STOP", "background gateway stopped on window close")
    return True


def _parent_pid() -> int | None:
    """Our parent's PID via the toolhelp32 process snapshot (Windows only)."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32

        class PROCESSENTRY32(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_char * 260),
            ]

        TH32CS_SNAPPROCESS = 0x00000002
        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        INVALID = ctypes.c_void_p(-1).value
        if snap == INVALID:
            return None
        try:
            entry = PROCESSENTRY32()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
            if not kernel32.Process32First(snap, ctypes.byref(entry)):
                return None
            my_pid = os.getpid()
            while True:
                if entry.th32ProcessID == my_pid:
                    return entry.th32ParentProcessID or None
                if not kernel32.Process32Next(snap, ctypes.byref(entry)):
                    return None
        finally:
            kernel32.CloseHandle(snap)
    except Exception:  # noqa: BLE001
        return None


def _list_nanobot_pids() -> list[int]:
    """PIDs of this launcher's own Nanobot.exe CHILD processes (Windows only).

    Uses the same toolhelp32 process snapshot as _parent_pid (identical
    layout - note szExeFile reads back as a clean ASCII name on modern
    Windows; do NOT "fix" it to c_wchar, that breaks the fill). Scoped to
    children whose parent PID is ours, i.e. the background gateway child
    this EXE spawned - deliberately NOT "every Nanobot.exe on the
    machine": a second install (e.g. D:\\nanobot next to a test dir) runs
    identically-named processes and closing one copy's window must not
    kill the other's gateway. Belt-only anyway: the primary stop is
    `gateway stop`, which reaches the recorded PID via the state file.
    """
    pids: list[int] = []
    if not (getattr(sys, "frozen", False) and sys.platform == "win32"):
        return pids
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32

        class PROCESSENTRY32(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_char * 260),
            ]

        my_pid = os.getpid()
        me_name = os.path.basename(sys.executable)  # 'Nanobot.exe'
        TH32CS_SNAPPROCESS = 0x00000002
        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        INVALID = ctypes.c_void_p(-1).value
        if snap == INVALID:
            return pids
        try:
            entry = PROCESSENTRY32()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
            if not kernel32.Process32First(snap, ctypes.byref(entry)):
                return pids
            while True:
                name = entry.szExeFile.decode("utf-8", "replace").lower()
                if (
                    name == me_name.lower()
                    and entry.th32ParentProcessID == my_pid
                ):
                    pids.append(entry.th32ProcessID)
                if not kernel32.Process32Next(snap, ctypes.byref(entry)):
                    break
        finally:
            kernel32.CloseHandle(snap)
    except Exception:  # noqa: BLE001
        pass
    return pids


def _attach_parent_console_if_any() -> bool:
    """Windowed (console=False) EXE: when launched from a console app
    (cmd / PowerShell / a terminal), attach to that console so CLI output
    is visible there exactly as the old console build showed it. When
    double-clicked (parent is Explorer, which owns no console) AttachConsole
    fails and the process stays fully silent - all output then goes to
    launch.log only. Rebinds sys.stdout/stderr to the attached console and
    returns True on success."""
    if not (getattr(sys, "frozen", False) and sys.platform == "win32"):
        return False
    parent = _parent_pid()
    if not parent:
        return False
    try:
        import ctypes

        import msvcrt

        kernel32 = ctypes.windll.kernel32
        if not kernel32.AttachConsole(parent):
            return False
        kernel32.GetStdHandle.restype = ctypes.c_void_p  # 64-bit HANDLE, no truncation
        out = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        err = kernel32.GetStdHandle(-12)  # STD_ERROR_HANDLE
        if not out or not err:
            return False
        # open_osfhandle converts a raw Windows HANDLE to a C-runtime fd;
        # os.fdopen then wraps it into a text-mode file object (print-safe).
        sys.stdout = os.fdopen(msvcrt.open_osfhandle(out, 0), "w", encoding="utf-8", newline="")
        sys.stderr = os.fdopen(msvcrt.open_osfhandle(err, 0), "w", encoding="utf-8", newline="")
        return True
    except Exception:  # noqa: BLE001 - any failure just stays silent + logged
        return False


def main() -> None:
    _attached = _attach_parent_console_if_any()
    _install_launch_log()
    _event("MODE", "console-attached" if _attached else "silent (windowed, log-only)")
    exit_code = 0
    try:
        sys.argv = [sys.argv[0]] + _prepare_argv(sys.argv[1:])
        _patch_browser_for_frozen()
        from nanobot.cli.entry import main as nanobot_main

        nanobot_main()
    except SystemExit as exc:
        code = exc.code
        exit_code = code if code is not None else 0
        if exit_code != 0:
            log_path = _write_error_log(
                f"===== nanobot exit({code!r}) at {datetime.now().isoformat(timespec='seconds')} ====="
            )
            _event("EXIT-ERR", f"exit code {code}")
            if log_path is not None:
                _event("EXIT-ERR", f"details: {log_path}")
            _show_error_box(
                "nanobot ended with an error",
                f"nanobot exited with error code {code}.\n\n"
                f"Details: {log_path or 'see launch.log'}\n"
                f"Launcher log: {(_launch_log_paths()[0]) if _launch_log_paths() else 'n/a'}",
            )
        else:
            _event("EXIT", "clean shutdown")
    except BaseException:  # noqa: BLE001 - surface, never silently die
        text = (
            f"===== nanobot crash at {datetime.now().isoformat(timespec='seconds')} =====\n"
            + "".join(traceback.format_exc())
        )
        log_path = _write_error_log(text)
        _event("CRASH", text)
        if log_path is not None:
            _event("CRASH", f"details written to: {log_path}")
        _show_error_box(
            "nanobot crashed",
            f"nanobot hit an unexpected error and stopped.\n\n"
            f"Details were written to: {log_path or 'launch.log'}\n"
            f"Launcher log: {(_launch_log_paths()[0]) if _launch_log_paths() else 'n/a'}",
        )
        exit_code = 1
    _flush_logs()
    raise SystemExit(exit_code)


def _flush_logs() -> None:
    if _LAUNCH_LOG is not None:
        try:
            _LAUNCH_LOG.flush()
            for fh in getattr(_LAUNCH_LOG, "_files", []):
                try:
                    fh.close()
                except OSError:
                    pass
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
