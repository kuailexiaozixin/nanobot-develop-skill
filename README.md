# nanobot-installer-ci

Nightly/build-on-demand Windows installer for [HKUDS/nanobot](https://github.com/HKUDS/nanobot), built entirely on GitHub Actions runners — your machine never needs to be on.

**What it produces** — a single `nanobot-<version>-setup.exe` (~64 MB, PyInstaller onedir + Inno Setup), WebUI-only, no TUI, source built from upstream `main` on every run.

**Why this repo exists** — freezing on the user side wastes 75 MB of TUI binary and forces big downloads; the nightly route keeps "always latest" on the *build* side while handing users a small, zero-dependency package.

## How it works

1. Clone upstream `main` (shallow, pruned: `tui/`, `tests/`, `images/`).
2. Take the prebuilt WebUI frontend (`nanobot/web/dist/`) from the matching PyPI wheel — no Bun, no npm, no browser-test gates.
3. `pip install ./upstream` (with `NANOBOT_SKIP_WEBUI_BUILD=1`).
4. `PyInstaller packaging/Nanobot.spec` → `dist/Nanobot/` (onedir, `--noupx`, console).
5. `ISCC packaging/nanobot.iss` → `packaging/installer/*.exe`.
6. Smoke: double-click equivalent launch must answer HTTP 200 on the fallback WebUI port.
7. Publish a nightly pre-release (scheduled/manual runs) + a run artifact.

## Files

| path | role |
|---|---|
| `.github/workflows/build.yml` | workflow: schedule 18:00 UTC daily + `workflow_dispatch` + push-on-change |
| `packaging/Nanobot.spec` | onedir spec; `datas=collect_data_files('nanobot')` + `hiddenimports=collect_submodules`, `module_collection_mode=pyz+py` |
| `packaging/nanobot.iss` | Inno Setup: per-user default dir, optional Desktop/Start-Menu tasks, uninstaller with `UninstallPrepareFileClose` gateway stop |
| `packaging/entry_nanobot.py` | frozen entry shim: port fallback (8765→8769 when Docker holds 8765), `os.startfile` browser open, crash log + console pause |
| `packaging/version_info.txt` | EXE version resource template (CI stamps daily build number) |
| `scripts/fetch_dist.py` | unzip `nanobot/web/dist/` from the latest `nanobot-ai` wheel |

## Fixes baked in (all field-verified)

- **Flash-crash**: a blocked port used to kill the console instantly; the shim falls back to the next free port and logs failures.
- **Browser never opened**: `windows_browser.launch_browser` re-executes `[sys.executable, "-I", "-S", ...]`, impossible when frozen; the shim replaces it with `os.startfile`.

## Install & use

Run the produced setup, pick your directory, then launch from the desktop/Start-Menu shortcut (or `Nanobot.exe`). First run prints a signed link with the WebUI port — open it, then configure a provider in Settings → Models. App data lives in `%USERPROFILE%\.nanobot` (config, sessions, logs) and survives reinstalls.

## License

MIT (nanobot upstream is MIT). Workflow/frontend assets belong to this repo only.