# -*- coding: utf-8 -*-
"""nanobot WebUI onedir build spec (no TUI) - CI variant.

All paths resolve relative to this .spec file so the same spec works on
GitHub runners and locally:
- entry shim:  packaging/entry_nanobot.py   (this repo)
- nanobot src: upstream/                    (cloned by the workflow)
- icon:        packaging/nanobot.ico       (this repo)
- version:     packaging/version_info.txt  (CI stamps build date)

Collection strategy - canonical helpers, explicit params:
- collect_data_files('nanobot'): web dist, skills, templates, channel webui assets, locales
- collect_submodules('nanobot'): every .py module (channels are loaded by string
  name, providers lazy-imported in factories)
- module_collection_mode={"nanobot": "pyz+py"}: nanobot discovers channels via
  importlib.resources.files(...).is_file() - pure PYZ hides them, channels silently vanish.
- NOTE on PyInstaller 6.22.3: Analysis() has NO collect_data/collect_submodules
  kwargs (they land in **_kwargs and are silently ignored); call the helpers instead.
"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# PyInstaller exec()s the spec without __file__; SPECPATH is provided by the builder
_HERE = SPECPATH
ENTRY = os.path.join(_HERE, "entry_nanobot.py")
SRC = os.path.abspath(os.path.join(_HERE, "..", "upstream"))
ICON = os.path.join(_HERE, "nanobot.ico")
VERSION_FILE = os.path.join(_HERE, "version_info.txt")

_hidden = [
    m
    for m in collect_submodules("nanobot")
    if ".tests" not in m and not m.endswith(".tests")
]

a = Analysis(
    [ENTRY],
    pathex=[SRC],
    hiddenimports=_hidden,
    datas=collect_data_files("nanobot"),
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
    console=True,
    icon=ICON,
    version=VERSION_FILE,
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name="Nanobot")
