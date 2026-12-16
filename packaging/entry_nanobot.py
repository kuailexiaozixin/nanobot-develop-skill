"""Frozen entry for the packaged nanobot WebUI (onedir, no TUI).

v4 (native desktop shell via pywebview):

- No arguments (double-click / shortcut): behave like
  ``nanobot webui --yes``. Since v4 the WebUI opens in a **native WebView2
  window** (pywebview edgechromium backend) instead of an external browser.
  Closing the window stops the background gateway so no process lingers.
  Any shell failure (missing pywebview/WebView2 runtime, window creation
  error, instant flash-close) falls back to the plain system browser
  (``os.startfile``). The shell can be disabled with ``NANOBOT_NO_SHELL=1``
  (used by the headless CI smoke test).
- Port probing is unchanged from v3: 8765 first, then 8766-8770 fallback.
- ``-m nanobot ...``: the gateway runtime spawns its background child as
  ``[python_executable, "-m", "nanobot", "gateway", "--foreground", ...]``.
  When frozen, ``python_executable`` is this very EXE, so translate the
  ``-m nanobot`` prefix back to a plain subcommand invocation.
- Any other arguments pass through to the normal CLI.
- Any failure is made visible instead of a flash: the traceback is written to
  ``webui-errors.log`` next to the EXE; fallback: LOCALAPPDATA/nanobot and
  the console pauses when attached to a terminal.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

_DEFAULT_PORT = 8765
_FALLBACK_PORTS = (8766, 8767, 8768, 8769, 8770)


def _port_free(port: int) -> bool:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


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


def _pause() -> None:
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input("Press Enter to close...")
    except Exception:  # noqa: BLE001 - never crash the crash handler
        pass


def _prepare_argv(argv: list[str]) -> list[str]:
    if not getattr(sys, "frozen", False):
        return argv
    if len(argv) >= 2 and argv[0] == "-m" and argv[1] == "nanobot":
        return argv[2:]
    if not argv:
        chosen = _choose_webui_port()
        args = ["webui", "--yes"]
        if chosen is not None and chosen != _DEFAULT_PORT:
            args += ["--port", str(chosen)]
            print(f"WebUI port {_DEFAULT_PORT} 已被占用，改用端口 {chosen}", flush=True)
        return args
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
    subcommand), then a hard `taskkill /F /IM Nanobot.exe` as the
    belt-and-braces pass so no gateway process lingers.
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
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "Nanobot.exe"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=10,
        )
    except Exception:  # noqa: BLE001
        pass


def _launch_webview_window(url: str) -> bool:
    """Open the WebUI in a native WebView2 window; stop gateway on close.

    Blocks until the window is closed. On close the shared background
    gateway is stopped so no Nanobot process lingers after the window
    disappears (desktop-app expectation). If the WebView2 Runtime is
    missing or the window fails to start, degrade to the plain browser:
    the gateway then keeps running in the background, which matches the
    upstream `nanobot webui` detach model and the v3 field behaviour.
    """
    if _webview2_runtime_missing():
        print(
            "WebView2 Runtime not found; opening the system browser instead. "
            "Install the WebView2 Runtime (offered by the installer task or "
            "microsoft.com/webview2) to get the native window.",
            flush=True,
        )
        try:
            os.startfile(url)  # noqa: S606
            return True
        except OSError:
            return False

    import webview

    webview.create_window(
        "nanobot WebUI", url,
        width=1280, height=860, min_size=(900, 600), confirm_close=False,
    )
    try:
        webview.start(gui="edgechromium", storage_path=_storage_path())
    except BaseException:  # noqa: BLE001 - window errors degrade to browser
        text = f"===== webview shell error at {datetime.now().isoformat(timespec='seconds')} =====\n"
        text += "".join(traceback.format_exc())
        log_path = _write_error_log(text)
        print(text, flush=True)
        if log_path is not None:
            print(f"Details written to: {log_path}", flush=True)
        try:
            os.startfile(url)  # noqa: S606 - keep the WebUI reachable
        except OSError:
            pass
        return True

    _stop_background_gateway()
    print("WebUI window closed; background gateway stopped.", flush=True)
    return True


def main() -> None:
    try:
        sys.argv = [sys.argv[0]] + _prepare_argv(sys.argv[1:])
        _patch_browser_for_frozen()
        from nanobot.cli.entry import main as nanobot_main

        nanobot_main()
    except SystemExit as exc:
        code = exc.code
        if code not in (0, None):
            log_path = _write_error_log(
                f"===== nanobot exit({code!r}) at {datetime.now().isoformat(timespec='seconds')} ====="
            )
            print(f"nanobot exited with error code {code}.", flush=True)
            if log_path is not None:
                print(f"Details: {log_path}", flush=True)
            _pause()
        raise
    except BaseException:  # noqa: BLE001 - surface, never silently flash-die
        text = (
            f"===== nanobot crash at {datetime.now().isoformat(timespec='seconds')} =====\n"
            + "".join(traceback.format_exc())
        )
        log_path = _write_error_log(text)
        print(text, flush=True)
        if log_path is not None:
            print(f"Details written to: {log_path}", flush=True)
        _pause()
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
