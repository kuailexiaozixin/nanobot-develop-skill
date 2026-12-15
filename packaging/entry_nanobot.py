"""Frozen entry for the packaged nanobot WebUI (onedir, no TUI).

v3 (fixes the "terminal flashes and vanishes" field failure):

- No arguments (double-click / shortcut): behave like
  ``nanobot webui --yes``, but probe the default WebUI port 8765 first.
  Another app holding it (Docker Desktop does this by default on this
  machine) was the field failure: nanobot prints "address is already
  in use" and exits 1, and a double-click user sees only a flash.
  If 8765 is busy we retry on the next free port and pass --port.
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
    back to "Could not open a browser automatically". Replace the launcher
    with the standard Windows idiom ``os.startfile(url)``, which invokes the
    default browser directly. Goal here is a *working* double-click open —
    exact credential-on-command-line handling is a security concern for
    shared/multi-user hosts and belongs upstream, not in a packaging shim.
    """
    if not getattr(sys, "frozen", False):
        return
    import nanobot.cli.webui_support as support

    def _startfile_browser(url: str) -> bool:
        try:
            os.startfile(url)  # noqa: S606 - intentional: open the default browser
            return True
        except OSError:
            return False

    support._launch_browser = _startfile_browser  # noqa: SLF001 - intentional packaging patch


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
