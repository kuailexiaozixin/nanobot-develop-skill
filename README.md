# nanobot-develop-skill

HKUDS [nanobot](https://github.com/HKUDS/nanobot) 的**开发技能仓库 + 安装包 GitHub Actions 构建线**——仓库即技能本体：拉下来就是完整技能（SKILL.md 为主入口），CI 部分内置在 `.github/workflows/`。

**安装后的 nanobot 在启动时不带终端命令行界面，但仍记录启动/调试/报错/使用日志**：入口 shim `console=False`(窗口化)，所有输出落 `launch.log`(EXE 同级 + `%LOCALAPPDATA%
anobot\` 兜底、256KB 轮转)，`AttachConsole` 供终端用法，崩溃弹 MessageBox。

## 目录

| 路径 | 说明 |
|---|---|
| `SKILL.md` | 技能主入口（安装定位、源码导航、各层需求落点） |
| `SYNCLOG.md` | 上游同步日志 |
| `manifest.json` | 上游跟踪台账（三路源 HKUDS/nanobot 全跟 `main`） |
| `scripts/sync_upstream.py` | 上游更新同步：按台账拉 `docs/`、`development-guide/`、`test-suite/tests/`，原子替换 + 漂移锚点 |
| `scripts/track_upstream.py` | 漂移跟踪：commit 漂移 / 结构锚点 / 逐 blob 指纹 |
| `scripts/download_installer.py` | nightly 安装包下载（分段并行 + token 兜底 + 断点续传，幂等 `--auto`） |
| `scripts/fetch_dist.py` | CI 用：从 PyPI wheel 解 `nanobot/web/dist/`，免 Bun 构建 |
| `packaging/` | 打包三件套：`Nanobot.spec`（onedir/窗口化）、`nanobot.iss`（Inno）、`entry_nanobot.py`（入口 shim） |
| `packaging/webview2/` | 随包 Evergreen WebView2 bootstrapper（CI 只校验、不联网拉） |
| `.github/workflows/build.yml` | 每日 18:00 UTC + `workflow_dispatch` + push-on-change 构建 |
| `examples/` | 示例与实测记录 |
| `test-suite/conftest.py` | 上游 conftest 一次性快照（`file_blob_sha` 锚点监视漂移） |
| `installer/` | **不入库**：下载的 nightly 安装包（用 `scripts/download_installer.py` 取） |
| `docs/`、`development-guide/`、`test-suite/tests/` | **不入库**：上游同步拉取的内容，见下 |

## 下载后第一步：跑上游同步

本仓库**不包含**上游快照目录（`docs/`、`development-guide/`、`test-suite/tests/`）——这是刻意的：它们由 `HKUDS/nanobot` 上游产生、熵高、体积大，进仓库只会制造无意义 diff。Agent 使用本技能时先运行同步机制补齐：

```bash
python scripts/sync_upstream.py        # 按 manifest.json 台账拉上游三路源，原子替换
python scripts/track_upstream.py       # 漂移体检：commit/结构锚点/blob 指纹
```

同步只替换上述三个子树，**绝不触碰** `scripts/`、`SKILL.md` 与本仓任何其它文件。上游删子目录时脚本会跳过并提示（属集合变更信号，须人工确认源清单）。

## Actions 构建

workflow 在上游 `main` 上构建 Windows 安装包：clone → 解 web dist → pip install → PyInstaller → Inno → 冒烟 → 发布 nightly 预release（仅 schedule/manual，tag `nightly-<run_number>`）。详见 `README` 上述 `build.yml` 一节的历史说明与 `packaging/` 内注释。

## License

MIT（与上游 nanobot 一致）。本仓库新增的 workflow / 打包文件归本仓库。
