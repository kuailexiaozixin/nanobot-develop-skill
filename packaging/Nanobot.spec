# -*- coding: utf-8 -*-
"""nanobot WebUI onedir build spec (no TUI).

Collection strategy — use the canonical helper functions and pass their
results explicitly:
- ``collect_data_files('nanobot')``: web dist (22MB), skills, templates,
  channel webui assets, locales — everything non-.py under the nanobot
  package.
- ``collect_submodules('nanobot')``: every .py module (channels loaded by
  string name, agent tools, providers lazy-imported in factories).
- Filter out test modules (pytest is not installed in the build venv, so
  importing them would only add noise).
- ``_editable_impl_nanobot_ai`` (the venv's editable finder hook) excluded:
  it is build-time only and would reference the source checkout path at
  runtime.

Note on PyInstaller 6.22.3: ``Analysis`` does NOT accept
``collect_data=``/``collect_submodules=`` kwargs (they land in ``**_kwargs``
and are silently ignored). The correct, always-working pattern is the one
below: call the helpers and pass results into ``datas=``/``hiddenimports=``.
"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

SRC = r"D:\Apps\nanobot"
PACKAGING = os.path.join(SRC, "packaging")

_hidden = [
    m
    for m in collect_submodules("nanobot")
    if ".tests" not in m and not m.endswith(".tests")
]

a = Analysis(
    [os.path.join(PACKAGING, "entry_nanobot.py")],
    pathex=[os.path.join(SRC, "source")],
    datas=collect_data_files("nanobot"),
    hiddenimports=_hidden,
    excludes=["unittest", "pydoc", "_editable_impl_nanobot_ai"],
    noarchive=False,
    # nanobot discovers channels via importlib.resources.files(...).is_file()
    # checks on real .py files (channels/plugin.py has_channel_package).
    # Pure-PYZ (noarchive=False) hides those from the filesystem, so channels
    # silently vanish ("No channels enabled") in the frozen app. pyz+py keeps
    # loose .py files under _internal/nanobot/ alongside the PYZ cache.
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
    console=True,
    icon=os.path.join(SRC, "nanobot.ico"),
    version=os.path.join(PACKAGING, "version_info.txt"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="Nanobot",
)
