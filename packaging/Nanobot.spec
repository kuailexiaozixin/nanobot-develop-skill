# -*- coding: utf-8 -*-
"""nanobot WebUI onedir build spec (no TUI) - CI variant.

All paths resolve relative to this .spec file so the same spec works on
GitHub runners and locally:
- entry shim:  packaging/entry_nanobot.py   (this repo)
- nanobot src: upstream/                    (cloned by the workflow)
- icon:        packaging/nanobot.ico       (this repo)
- version:     packaging/version_info.txt  (CI stamps build date)
- WebView2 shell: pywebview + pythonnet are pip-installed by the workflow
  (same version pin as the local reference env); both ship their own
  PyInstaller hooks (webview -> js/lib data files; pythonnet -> runtime
  .NET assemblies + ClrLoader.dll native lib), invoked by the analysis
  when the packages are collected below.

Collection strategy - canonical helpers, explicit params:
- collect_data_files('nanobot'): web dist, skills, templates, channel webui assets, locales
- collect_submodules('nanobot'): every .py module (channels are loaded by string
  name, providers lazy-imported in factories)
- module_collection_mode={"nanobot": "pyz+py"}: nanobot discovers channels via
  importlib.resources.files(...).is_file() - pure PYZ hides them, channels silently vanish.
- pywebview shell (native WebView2 window for the WebUI):
  * collect_submodules('webview'): platforms are lazy-imported by gui= name
    (edgechromium/winforms on Windows); the bundled hook adds js/ + lib/ data
  * hiddenimports: webview, webview.platforms.edgechromium,
    webview.platforms.winforms, pythonnet, clr, clr_loader - the edge
    container loads .NET via pythonnet at runtime
  * binaries: collect_dynamic_libs('pythonnet') -> clr_loader native dlls;
    Python 3.13 needs libffi-8/libcrypto-3/libssl-3 from sys.base_prefix
    (Python.NET 3.1 loads libffi-8.dll, not ffi-8.dll; see pywebview skill
    references/07 PyInstaller integration)
- NOTE on PyInstaller 6.22.3: Analysis() has NO collect_data/collect_submodules
  kwargs (they land in **_kwargs and are silently ignored); call the helpers instead.
"""
import os
import sysconfig

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

# PyInstaller exec()s the spec without __file__; SPECPATH is provided by the builder
_HERE = SPECPATH
ENTRY = os.path.join(_HERE, "entry_nanobot.py")
SRC = os.path.abspath(os.path.join(_HERE, "..", "upstream"))
ICON = os.path.join(_HERE, "nanobot.ico")
VERSION_FILE = os.path.join(_HERE, "version_info.txt")

# 定制：本项目不预置的聊天平台前缀。build.yml 已删这些源码目录，
# 这里再排除一次，防止 PyInstaller 从任何缓存/依赖把它们带回来。
_DROPPED_CHANNELS = (
    "nanobot.channels.linear",
    "nanobot.channels.mattermost",
    "nanobot.channels.napcat",
    "nanobot.channels.signal",
    "nanobot.channels.whatsapp_agent",
    "nanobot.channels.whatsapp",
)

_hidden = [
    m
    for m in collect_submodules("nanobot")
    if ".tests" not in m
    and not m.endswith(".tests")
    and not any(m.startswith(p) for p in _DROPPED_CHANNELS)
]

# 定制：预置 6 个聊天平台的运行依赖，frozen 包内要能 import。
# build.yml 已 pip 装这些包；这里补它们的顶层模块与动态导入子模块。
_hidden_channels = [
    "lark_oapi", "lark_oapi.api",
    "dingtalk_stream",
    "wecom_aibot_sdk",
    "qrcode", "Crypto",
    "botpy", "botpy.gateway",  # pip 包名 qq-botpy，实际 import 名是 botpy
    "telegram", "telegram.ext",
    "socksio",
]

# Pywebview native shell (Windows edgechromium container, pywebview 6.2.1)
# Both packages register their own PyInstaller hooks: webview collects
# webview/js + webview/lib data files (incl. WebView2 interop DLLs +
# WebView2Loader.dll runtimes); pythonnet's bundled hook-clr collects
# pythonnet data files. Here we add the platform backend modules
# (lazy-imported by gui= name) and the .NET interop chain.
_hidden_shell = [
    "webview",
    "pythonnet",
    "clr_loader",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
]

# Python.NET 3.1 needs these shared libs from the Python 3.13 install root
# (absent from the frozen tree otherwise): libffi-8.dll (note: NOT ffi-8),
# libcrypto-3-x64.dll, libssl-3-x64.dll - all live in <prefix>/DLLs.
_base = sysconfig.get_config_var("base_prefix") or os.path.dirname(
    sysconfig.get_paths()["purelib"]
)
_shared = []
for _dll in ("libffi-8.dll", "libcrypto-3-x64.dll", "libssl-3-x64.dll"):
    _cand = os.path.join(_base, "DLLs", _dll)
    if os.path.isfile(_cand):
        _shared.append((_cand, "."))

a = Analysis(
    [ENTRY],
    pathex=[SRC],
    hiddenimports=_hidden + _hidden_shell + _hidden_channels,
    datas=collect_data_files("nanobot")
    + collect_data_files("pythonnet")
    + collect_data_files("clr_loader"),
    # ClrLoader.dll lives in clr_loader (pythonnet's bundled hook only
    # collects pythonnet's own files) - the .NET loader binary is the one
    # piece of the interop chain that would otherwise be missing at runtime.
    binaries=collect_dynamic_libs("pythonnet")
    + collect_dynamic_libs("clr_loader")
    + _shared,
    excludes=["unittest", "pydoc", "_editable_impl_nanobot_ai"],
    noarchive=False,
    module_collection_mode={"nanobot": "pyz+py"},
)
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="Nanobot",
    debug=False,
    strip=False,
    upx=False,
    # Windowed build: double-click / shortcut opens no terminal window -
    # the pywebview shell window (or system browser fallback) is the only
    # UI. All output that used to go to the terminal is written to
    # launch.log by the entry shim (see entry_nanobot.py v5); when the
    # EXE is launched from a console app instead, it attaches to that
    # console and still prints there.
    console=False,
    icon=ICON,
    version=VERSION_FILE,
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name="Nanobot")
