# nanobot-develop-skill

HKUDS [nanobot](https://github.com/HKUDS/nanobot) 的**使用与开发技能**——仓库即技能本体，拉下来就是完整技能（`SKILL.md` 是主入口，Agent 按它分派任务），上游文档与源码镜像、打包构建线、源码级解读集都随技能提供。

它解决四件事：把 agent 装起来并与上游对齐 → 按依赖顺序读懂 nanobot 的机制与源码 → 用测试驱动把需求落到扩展点 → 交付并排障。下面按这条主线说明技能**具体做什么、用什么资源**，以及怎样快速定位到该读的文件。

## 一、安装、知识对齐与安装包获取

技能执行前先把知识基线对齐到官方最新状态：漂移跟踪脚本检查 commit、结构锚点与逐 blob 指纹（`scripts/track_upstream.py`），同步脚本按台账把官方派生文档整目录替换到本地（`scripts/sync_upstream.py`），台账（`manifest.json`）是唯一事实来源，同步日志记录每次结果（`SYNCLOG.md`）；代理环境下自动让位给 `curl`，同 commit 解压树经磁盘缓存跨进程复用，compare 清单触顶时以全树差集兜底。这些同步目录**刻意不入库**——用户安装技能后由 Agent 执行同步脚本自动补全，避免高熵上游内容制造无意义 diff。

需要把 nanobot 装到某台机器或升级到最新 nightly 时，安装包下载脚本（`scripts/download_installer.py`）直接取包，支持列资产、指定 tag、强制重下与幂等 `--auto`；安装包放在 `installer/`（不入库），双击 `.exe` 走 Inno 安装向导。安装位置不写死，SKILL.md 第 0 步给出按注册表登记 → 默认路径 → 磁盘枚举 → 进程反查的探测顺序；运行时数据固定在 `%USERPROFILE%\.nanobot`，与安装位置无关。

Windows 安装包由仓库内置 CI 构建：`packaging/`（PyInstaller spec + Inno 脚本 + 入口 shim）配合 `.github/workflows/build.yml`，在上游 `main` 上解 web dist → 单一 uv 隔离环境安装依赖 → PyInstaller 打包 → 裁剪与冒烟核验 → Inno Setup 7.1.1 编译（官方安装包 SHA-256 钉死、固定候选路径定位 `ISCC.exe`、输出安装包 SHA-256）→ 发布 nightly 预 release；`scripts/fetch_dist.py` 从 PyPI wheel 提取 `web/dist/` 免 Bun 构建。安装版默认窗口化、无终端界面，输出落 `launch.log`，SKILL.md 记录了定位与日志约定。

## 二、六层递进：需求分析与源码研读

知识基线就绪后，按依赖顺序推进开发者面六层，前一层是后一层的依赖前提，不可跳跃；每层都是"先读文档明确需求，再按源码落点研读实现"：

1. **运行与配置基线**：先把使用门槛过完、拿到第一条回复，再理解配置即扩展面——文档入口 `docs/README.md` 按「用户处境 → 该读哪份 → 完成标志」分流，任务指南索引在 `docs/guides/README.md`。配置字段全参考 `docs/configuration.md`，模型接入判断 `docs/providers.md`、可粘贴配方 `docs/provider-cookbook.md`，自定义 OpenAI 兼容供应商与回退预设、Web 搜索、Ollama 提示缓存、Langfuse、图像生成、记忆、自动化、斜杠命令各有专文。源码落点 `config/schema.py`、`config/loader.py`。
2. **渠道与协议客户端**：聊天渠道总参考 `docs/chat-apps.md`，各平台分步指南（Telegram/Discord/Slack/飞书/WhatsApp/微信/QQ/Email/Mattermost/Linear）与单平台入门 `docs/guides/chat-app-ai-agent.md`；外部客户端经 WebSocket 对接的帧协议、鉴权、多会话与附件在 `docs/websocket.md`。源码落点是自包含渠道包 `channels/<name>/` 与 `channels/websocket/`。
3. **实例、界面与运行形态**：浏览器工作台 `docs/webui.md`、上手 `docs/guides/ai-agent-webui.md`；自托管、长期运行、远端实例、网关常驻、多实例隔离、安全清单、agent 社区各有指南。源码落点是 WebUI 后端 `webui/ws_http.py` 与前端源码树 `webui/`。只需加外围菜单、不碰前端源码时，走"外壳式 UI 二开"（把 `web/dist/` 当黑盒在 `#root` 外注入），具体见解读集。
4. **声明式扩展**（不改 Python 主程序）：MCP 三份文档分管预置、接入与工具暴露；Skill 五级发现、Agent Plugin v1、CLI Apps、提示模板覆盖、自动化都在此层。源码落点 `agent/skills.py`、`agent/plugins.py`、`apps/cli/service.py` 等。
5. **代码级二开**：先按 `docs/concepts.md` 的 `Main Building Blocks` / `Apps, Plugins, and Skills` 与 `development-guide/navigation.md` 的「Code and test map」判定归属（Provider、Channel、Tool、Agent Plugin、MCP、Skill、CLI App 七个一等扩展点的源码级边界见解读集·扩展类型），再对着源码研读；产品构件心智模型 `docs/concepts.md`。深水区（`agent/loop.py`、`agent/runner.py`、hook、MessageBus、runtime context）须最小化改动。**对着源码系统学习开发时进入[解读集](./examples/解读/README.md)**——这是本技能的自研核心资产，按专题分组、以一条主线咬合：系统设计（道：控制面、Loop、约束、上下文、可靠性、目标、编码工艺）、核心流程（八环节 + 子代理自动化 + 入口网关 + 命令路由 + 持续目标）、代码领域（Main Files 各 Area + 安全 + 配置 + 提示词 + 上下文来源 + 用量 + 安装更新 + 执行层沙箱 + 会话恢复 + 上下文治理）、扩展类型（七种扩展点 + 转写 + 测试）、实例解读（源码 fork、外部客户端、vendor 内嵌、库级消费各条二开路线的源码级剖析）、接入集成（Python SDK、WebSocket、WebUI、Web API、改界面、ACP）。总索引支持"按问题定位"与"按符号定位"两种入口，每个案例在各篇实质体现。
6. **观测与宿主集成**：`docs/python-sdk.md` 是编程入口（run/stream、session_key 隔离、AgentHook、context provider、持久化回调、会话/记忆/运行时助手），取舍与最小示例在 `docs/guides/python-ai-agent-sdk.md`；命令行全选项 `docs/cli-reference.md`（含 ACP 接入），版本更新与迁移 `docs/updating.md`、发布与更新历史 `docs/release-archive.md`，CI 与发布流水线的测试契约见 `test-suite/README.md` 的「CI 门禁与发布流程」。

定位目标源码用 `development-guide/navigation.md` 的「目标行为 → 源码 owner → 现有测试覆盖」任务索引，只沿命中行展开，不按目录邻近推断归属。`docs/`、`.agent/`→`development-guide/`、`tests/`→`test-suite/tests/` 是上游同步派生内容，与官方逐字一致，不在本地改动。

## 三、测试驱动实施

铁律：无失败测试不写实现代码，缺陷修复先以测试复现。回归测试套件在 `test-suite/tests/`（索引 `test-suite/README.md` 按依赖层次介绍全部测试文件与保障契约），须在与快照版本配对的源码树中按上游布局运行；`conftest.py` 是单文件快照，由台账锚点监视漂移。

按四步推进：红灯（写覆盖目标行为的最小测试，确认失败且原因符合预期）→ 绿灯（写最小实现使测试通过）→ 重构（测试保持通过前提下整理）→ 全量验证（跑目标仓库全量套件，安装版体检只跑逻辑层子集）。实施期按 `development-guide/navigation.md` 的「Code and test map」定位行为 owner 与对应测试；核心最小化、安全守卫与编码工艺的源码级纪律取用[解读集·方法论统领](./examples/解读/00-方法论统领/README.md)。

## 四、交付与排障

交付时实现与验证证据一并给出：契约变更（WebUI HTTP、WebSocket 事件与 mutation、bootstrap、能力集、宿主切换、持久化浏览器状态）按 `development-guide/navigation.md` 的 WebUI 段定位源码与测试并备齐证明；界面文案变更只替换既有字符串值，新增 locale key 或改组件/样式须另行授权。

排障从 `docs/troubleshooting.md` 的 Fast Diagnosis Order 进入，按安装、配置、提供方与模型、网关、WebUI、渠道、工具与记忆分层定位，以最小用例复现；`nanobot status` 解读与证据收集见同文。

## License

MIT（与上游 nanobot 一致）。本仓库新增的 workflow、打包文件、脚本与自研解读集归本仓库。
