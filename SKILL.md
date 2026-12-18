***

name: nanobot
description: nanobot 是 HKUDS 开源的轻量个人 AI agent。本技能用于使用 nanobot 或基于 nanobot 进行开发，以单一工作流贯通知识基线更新、六层递进的需求分析与源码研读、测试驱动实施、交付与排障，配套官方使用文档、AI 协作开发指南、回归测试套件与上游同步机制。
license: Apache-2.0
-------------------

# nanobot 使用与开发技能

开发工作流：更新知识基线 → 六层递进（每层需求分析与源码研读合一、依次推进） → 测试驱动实施（红灯—绿灯—重构） → 交付与排障。

## 第 0 步 · 更新知识与获取安装包

执行前先将知识基线对齐至官方最新状态（幂等操作，可重复执行）：

```bash
python scripts/track_upstream.py --check 2>/dev/null || python scripts/track_upstream.py
python scripts/sync_upstream.py --check
python scripts/sync_upstream.py
```

[漂移跟踪脚本](./scripts/track_upstream.py) 检查三条线：各源 commit 漂移、结构锚点、逐 blob 指纹；结构锚点 `STALE` 或指纹不一致表示快照被改动或处于中间状态，修复前不得引用。[同步脚本](./scripts/sync_upstream.py) 以[台账](./manifest.json) 为唯一事实来源，三路源同属 `HKUDS/nanobot`、均跟踪 `main`：`docs/`、`.agent/ → development-guide/`、`tests/ → test-suite/tests/`；同步仅整目录替换上述三者并追加[同步日志](./SYNCLOG.md)（登记每次同步的日期、来源、方式、新 commit 与规模），不修改本文件与 `scripts/`。上游移除子目录时脚本跳过并提示，属集合变更信号，须人工确认源清单；跟踪点变更只调整台账的 `ref`。[conftest.py](./test-suite/conftest.py) 为单文件快照，不入自动同步，由台账 `file_blob_sha` 锚点监视漂移，漂移时人工核对更新。

需要把 nanobot 装到某台机器、或把安装版升级到最新 nightly 时，用[安装包下载脚本](./scripts/download_installer.py)直接取包（支持指定 tag、强制覆盖、仅列出与无人值守同步），不必手动翻 GitHub 页面：

```bash
python scripts/download_installer.py --list            # 先看有哪些 nightly 与资产大小
python scripts/download_installer.py                   # 下载最新 nightly 到 installer/
python scripts/download_installer.py --tag nightly-29  # 指定 tag
python scripts/download_installer.py --force           # 覆盖重下（可选）
python scripts/download_installer.py --auto            # 无人值守同步：已是最新则安静跳过（exit 0），有新 nightly 才带断点续传更新并清理旧版本 .exe（幂等，可自行挂外部调度）
```

> 安装包存放在本技能的 [installer/](./installer/) 目录，双击目录中的 `.exe` 即可运行 Inno 安装向导：选择安装位置 → 按需勾选桌面/开始菜单快捷方式 → 完成安装，安装完成自动启动。目录内容会随 nightly 更新而变化，具体资产与版本以 `--list` 的实时输出为准，不在本文档写死文件名。`--auto` 幂等且只在刷新成功后清理 installer/ 里旧版本 `.exe`（下载失败保留旧件不动）；**当前没有挂任何自动调度**，需要定期同步时人工跑一次 `--auto` 即可。

安装完成后定位安装位置，后续所有排障、二开与验证都以该位置为事实基准。**安装位置不写死，按以下信号依次自动探测**（命中即停）：

1. **注册表卸载登记**（最权威，PowerShell 实测可执行）：`$paths = @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'); Get-ItemProperty -Path $paths -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like '*nanobot*' } | Select-Object DisplayName, InstallLocation, UninstallString`，取 `UninstallString` 反推安装目录（`unins000.exe` 的同级）。nightly 安装器若未登记，转下一信号。
2. **默认安装路径**：`%LOCALAPPDATA%\nanobot`（`C:\Users\<用户名>\AppData\Local\nanobot`),判定 `Nanobot.exe` 是否存在。
3. **磁盘枚举兜底**：各盘符根下找 `\nanobot\Nanobot.exe`(如 `D:\`、`C:\`,匹配 `_internal/` 同级目录特征) —— 用户自选位置的最后兜底。
4. **`nanobot --version` / `Get-Process Nanobot` 反查进程镜像路径**（若正在运行)。

> 用户自定义安装位置没有写任何“权威登记”时（PATH 未注入、注册表缺失），探测只能靠枚举。**这是本交付链的已知局限**：待安装器加入 PATH 或显式注册表写入后可自动定位。

**运行时数据目录与安装位置无关**：配置、会话历史与日志固定在 `%USERPROFILE%\.nanobot`(`config.json`、`logs/gateway.log` 等），**删安装目录不会丢数据**——安装版与源码版均如此。

**产出**：可信的知识基线 + 已下载的安装包 + 已定位的安装位置。**后续**：进入第 1 步。

## 第 1 步 · 六层递进：需求分析与源码研读

先确认 nanobot 的运行与配置现状，再按依赖顺序依次推进开发者面六层——运行与配置基线 → 渠道与协议客户端 → 实例、界面与运行形态 → 声明式扩展 → 代码级二开 → 观测与宿主集成。前一层是后一层的依赖前提，须依次推进、不可跳跃；每一层都先读文档明确需求，再按本层源码落点研读实现，需求分析与源码研读在层内合一。判定扩展点归属时看 [architecture.md](./docs/architecture.md) 的 `Extension Points` 表（7 个：Provider、Channel、Tool、Agent Plugin、MCP、Skill、CLI App，其余皆围绕它们的协议与集成面），`agent/loop.py` 与 `agent/runner.py` 是须最小化改动的核心路径，能力应落在 channels、tools、skills、MCP 之中（归属边界见第 2 步 design.md）。使用文档以 [docs/README.md](./docs/README.md) 为总入口（按「用户处境 → 该读哪份 → 完成标志」分流），全部任务指南（每份对应一个交付结果，含前置条件、操作步骤与结果核验）按场景索引于 [guides/README.md](./docs/guides/README.md)。

各层源码研读以第 0 步定位的安装位置为事实基准：安装版的 Python 源码随包分发于 `<安装目录>/_internal/nanobot/`（含 `webui/`、`agent/`、`channels/` 等包），源码版则是本地 fork 的 nanobot 仓库树，两者模块布局一致，先据该位置确认所读是哪一份。定位目标源码用 [development-guide/navigation.md](./development-guide/navigation.md) 的「目标行为 → 源码 owner → 现有测试覆盖」任务索引：按要改的行为查到 owner 与已有测试，仅沿命中行展开，不依据目录邻近推断归属。源码树按包组织：`agent/` 是核心（`loop.py`/`runner.py` 主循环、`tools/` 工具基座与注册表、上下文与记忆治理、子代理与自定义脚本）；`providers/` 与 `audio/` 是模型接入与转写（`registry.py`/`routing.py`、`openai_responses/` 后端与解析、`transcription_registry.py`/`transcription.py`）；`channels/` 是各聊天渠道的自包含包与 registry；`config/` 是 schema 与加载器；`apps/cli/` 是 CLI Apps 安装器；`skills/` 是内置技能（含 skill-creator）；`acp/` 与 `sdk/` 分别是 ACP 服务端各版本与 Python SDK 的客户端/运行时/流事件/类型；`session/` 与 `bus/` 管理会话历史、键与消息事件队列；`cron/`、`triggers/`、`goal/` 分别承载定时任务、本地触发与持续性目标（`GoalExecutionScope`）；`gateway/` 与 `command/` 是网关服务与斜杠命令路由；`execution/` 提供文件、HTTP、进程与沙箱，`security/` 提供工作区边界守卫（如 `require_path_within`）；`utils/` 含 evaluator 等共用工具；`cli/` 是命令行入口与 TUI，`llm_usage/`、`pairing/`、`runtime_admission.py`、`update*.py` 分别处理用量、配对、运行时准入与自更新。上述包职责与运行时行为映射（核心流程、Agent Loop 与 Runner 之分、上下文预算、提供方、渠道、WebUI 与网关、工具、配置与路径、记忆与会话、安全边界、扩展点与测试验证）以 architecture.md 为准，不在此展开；下文六层逐层给出各层的需求文档与源码落点。

### 第一层 · 运行与配置基线（零代码）

目标是先获得第一条回复再扩展能力。无终端与 API key 经验者按 [start-without-technical-background.md](./docs/start-without-technical-background.md) 操作（安装 Python、准备模型信息、WebUI 完成配置并取得回复，全程无须编辑配置文件）；具备终端基础者按 [quick-start.md](./docs/quick-start.md) 执行（安装、配置模型、`nanobot status` 通过、取得首条回复，并含 agent 引导式后续配置、其他安装方式与手工配置回退）。

配置即扩展面：[configuration.md](./docs/configuration.md) 是完整字段参考——设置项归属、共享网络代理、密钥环境变量、providers、模型预设、转写、渠道、文件检索、Web 工具、图像生成、MCP、安全、配对、网关心跳、子代理并发、自动压缩、时区、技能；配置以 camelCase 落盘（同时接受 snake\_case），任意字符串值支持 `${VAR_NAME}` 环境变量引用（启动时内存解析、不回写），`tools.mcpServers`、`channels.*.enabled`、`providers.*`、`agents.defaults.*`（model/preset/timezone/dream/idleCompactAfterMinutes 与 disabled\_skills）均可直接驱动行为。模型接入判断在 [providers.md](./docs/providers.md)（端点与密钥匹配原则、供应商解析、模型预设与回退模型）；已确定供应商、仅需可粘贴配置时取 [provider-cookbook.md](./docs/provider-cookbook.md) 的对应配方（OpenRouter 网关、OpenAI/Anthropic 直连、Kimi、自定义 OpenAI 兼容、Ollama、vLLM/LM Studio、回退预设、Langfuse 追踪、运行时切换模型与快速故障对照）。接入自定义 `apiBase`/`apiKey`/预设的 OpenAI 兼容供应商按 [configure-openai-compatible-provider.md](./docs/guides/configure-openai-compatible-provider.md)；主模型失败或限流时按预设顺序回退按 [configure-model-fallback.md](./docs/guides/configure-model-fallback.md)。

内建能力开关各属独立主题：Web 搜索（默认 DuckDuckGo，可配置 API 或自建源）在 [configure-web-search.md](./docs/guides/configure-web-search.md)；Ollama 提示缓存复用（诊断渲染提示、派生前缀稳定的模型标签以消除工具轮次重复处理）在 [configure-ollama-prompt-cache.md](./docs/guides/configure-ollama-prompt-cache.md)；Langfuse 可观测性（OpenAI 兼容调用走 SDK wrapper、Codex OAuth 走原生 Python SDK）在 [configure-langfuse-observability.md](./docs/guides/configure-langfuse-observability.md)；图像生成（默认关闭，Settings 开启后以自然语言生成或编辑）在 [image-generation.md](./docs/image-generation.md)。长期记忆机制在 [memory.md](./docs/memory.md)（近期会话与长期记忆分层、记忆文件位置、偏好保存与核验、记忆命令、Dream 整理与配置），完整配置路径（会话历史、压缩归档、持久记忆文件、Git 变更回溯）在 [ai-agent-memory.md](./docs/guides/ai-agent-memory.md)。定时任务、本地触发器与心跳后台检查（类型选择、WebUI 管理、投递可靠性）在 [automations.md](./docs/automations.md)；聊天内斜杠命令（命令与文件路径区分、配对、模型预设、目标、本地触发、周期与活动任务）在 [chat-commands.md](./docs/chat-commands.md)。

**本层源码落点**：配置字段的 schema 在 `config/schema.py`（pydantic `BaseSettings`，`ProvidersConfig`/`ProviderConfig`），加载、保存与 `${VAR}` 环境变量的内存解析（不回写）在 `config/loader.py`（`load_config`/`save_config`/`resolve_env_refs`）；模型接入的供应商解析与路由另见第五层。

### 第二层 · 渠道与协议客户端（零代码）

聊天渠道完整参考在 [chat-apps.md](./docs/chat-apps.md)（各平台账号、bot、token、权限与测试消息步骤，WebUI 推荐路径与手工 JSON 两种形态）；聚焦单平台的分步路径从 [chat-app-ai-agent.md](./docs/guides/chat-app-ai-agent.md) 进入。各平台指南均含前置条件、启用渠道、应用设置、测试消息与安全注意：Telegram 经 BotFather 创建 bot，按 [telegram-ai-agent.md](./docs/guides/telegram-ai-agent.md)；Discord 经 bot application 接入服务器频道与私聊，按 [discord-ai-agent.md](./docs/guides/discord-ai-agent.md)；Slack 经 Socket Mode 接入、无须公网 webhook，按 [slack-ai-agent.md](./docs/guides/slack-ai-agent.md)；飞书/Lark 经 WebSocket 长连接接入、无须公网回调，按 [feishu-ai-agent.md](./docs/guides/feishu-ai-agent.md)；WhatsApp 以链接设备方式接入按 [whatsapp-ai-agent.md](./docs/guides/whatsapp-ai-agent.md)，经官方 Agent Platform API 接入（agent 以独立会话出现，含访问控制与投递语义）按 [whatsapp-agent-platform.md](./docs/guides/whatsapp-agent-platform.md)；微信经 `weixin` 渠道 HTTP 长轮询与扫码登录按 [wechat-ai-agent.md](./docs/guides/wechat-ai-agent.md)；QQ 经官方 `qq` 渠道（botpy SDK、聚焦私聊；群聊与 OneBot v11 走 chat-apps 的 Napcat 节）按 [qq-ai-agent.md](./docs/guides/qq-ai-agent.md)；Email 以 IMAP 收取、SMTP 回复按 [email-ai-agent.md](./docs/guides/email-ai-agent.md)；Mattermost 经 WebSocket 事件与 REST API 按 [mattermost-ai-agent.md](./docs/guides/mattermost-ai-agent.md)；Linear 以原生应用接入、@提及或委派任务触发按 [linear-agent.md](./docs/guides/linear-agent.md)。外部客户端（Web 应用、CLI、脚本）经 WebSocket 服务端实时对接时，连接形如 `ws://{host}:{port}{path}?client_id=&token=`、JSON 帧协议（ready/message/delta/stream\_end/reasoning\_delta）与鉴权、静态与签发 token、trustedProxyAuth、TLS、多会话复用与二进制附件在 [websocket.md](./docs/websocket.md)（默认 WebUI 与 WebSocket 监听 127.0.0.1:8765，网关健康端点 18790/health）。

**本层源码落点**：每个渠道是自包含包 `channels/<name>/`——`manifest.py` 导出 `PLUGIN = ChannelPlugin(...)`（`ChannelPlugin` 类定义在 `channels/plugin.py`，`ChannelSetupSpec`/`ChannelFieldSpec` 契约在 `channels/contracts.py`；runtime 字符串懒加载、dependencies、`setup`、`management`、`connector`、`reply_format`），`runtime.py` 继承 `BaseChannel` 的 `start()`（须永久阻塞）与 `send()`/`send_delta()`，界面文案在 `webui/index.ts(x)` 与 `webui/locales/*.json`；`channels/registry.py` 扫描包、`enabled: true` 才实例化；WebSocket 服务端协议在 `channels/websocket/`。

### 第三层 · 实例、界面与运行形态（零代码）

浏览器工作台完整参考在 [webui.md](./docs/webui.md)（持久与临时会话、活动与子任务可视化、工作区与访问控制、Channels/Apps/Skills/Automations 管理、设置与更新、共享访问与局域网访问）；分步上手（含浏览器通知）在 [ai-agent-webui.md](./docs/guides/ai-agent-webui.md)；iOS PWA 顶栏渲染的兼容面、证据界定与设备验收门在 [ios-pwa-status-bar.md](./docs/guides/ios-pwa-status-bar.md)。运行时只读自检（当前会话模型、上下文窗口容量、工具可访问目录）在 [runtime-inspection.md](./docs/runtime-inspection.md)。

运行形态按需求区分：从零构建个人 agent 的总体路径在 [build-a-personal-ai-agent.md](./docs/guides/build-a-personal-ai-agent.md)；自托管运行时（自建网关进程承载 WebUI、渠道与自动化）在 [self-hosted-ai-agent.md](./docs/guides/self-hosted-ai-agent.md)；持续性目标、持久会话与本地触发的长期运行在 [long-running-ai-agent.md](./docs/guides/long-running-ai-agent.md)；从本地 WebUI 直连远端已运行实例（快速配对或既有 SSH 设置、断开与吊销）在 [remote-instances.md](./docs/guides/remote-instances.md)；网关作为服务常驻（Render、Docker Compose、Linux service、macOS LaunchAgent 及既有网关迁移）在 [deployment.md](./docs/deployment.md)；以部署清单运行网关的步骤化指南在 [deploy-nanobot-gateway.md](./docs/guides/deploy-nanobot-gateway.md)；多实例数据隔离（`--home` 指定实例目录、同时决定配置/工作区与端口，每实例独立主目录与健康检查）在 [multiple-instances.md](./docs/multiple-instances.md)；开放文件、shell、web fetch、渠道或远程访问前的安全核查清单在 [secure-local-ai-agent.md](./docs/guides/secure-local-ai-agent.md)；实例以 bot 身份加入外部 agent 社区或聊天网络（安全模型与工作流）在 [agent-social-network.md](./docs/agent-social-network.md)。

**本层源码落点**：WebUI 的 HTTP/WS 面承担设置读写、技能管理、自动化与本地触发、MCP 预置与其 OAuth、媒体签名与分段读取、CLI Apps、可选特性、以及 bootstrap/会话/命令/静态资源等 HTTP 路由，其中 `ws_http.py` 的 `GatewayHTTPHandler` 是集中式 HTTP 应用、`gateway_endpoint.py` 在同一监听端口上把 WebSocket 握手与 HTTP 应用分流、`gateway_services.py` 装配共享依赖，改后端 WebUI 行为按各模块职责定位；前端是独立源码树 `webui/`（Vite + React + TypeScript），构建产物 `nanobot/web/dist/` 由网关托管并随 wheel 分发，改前端行为按 `webui/README.md` 的 `Change a behavior` 表（行为 → 归属源码 → 起步验证）定位，通道自有界面在 `nanobot/channels/<name>/webui/`。

**外壳式 UI 二开（不改前端源码）**：只需给 WebUI 加导航/菜单/品牌外框、又不想卷入 Vite 构建时，可把 `web/dist/` 当黑盒、用外部反向代理原样托管，在 `index.html` 的 `#root` 外注入 DOM（React 只接管 `#root`，其外稳定）；边界是仅适合外围 UI，改 React 内部行为仍需改源码重编译。注入点、hash 路由、静态白名单、必须代理的端点（`/api/*` + `/webui/bootstrap|terminal` + `/ws`）与代理前缀语义见 [解读集·WebUI 浏览器工作台 §外壳式 UI 二开](./examples/解读/05-接入与集成/03-WebUI浏览器工作台.md)。

### 第四层 · 声明式扩展（不改 Python 主程序）

声明式扩展指不改 Python 主程序即可改变行为的能力：配置字段、MCP、Skill、Agent Plugin、CLI App、提示模板与自动化。MCP 三份各管一段：[mcp-presets.md](./docs/mcp-presets.md) 列托管服务与本地服务器的预置接入（Apps → MCP 图形配置，浏览器 OAuth 与 API key 两种凭据形态）；[configure-mcp-tools.md](./docs/guides/configure-mcp-tools.md) 说明向 agent 接入一个 MCP 服务器；[mcp-tools-for-ai-agents.md](./docs/guides/mcp-tools-for-ai-agents.md) 说明 MCP 工具与内建文件/shell/web/cron/图像/子代理工具如何并列暴露，含按需发现已连接服务器工具与管理对话框的工具检视。架构上 MCP 连接是应用层资产而非循环职责——这是二次开发最易误判的边界，具体源码落点见本层末。

其余声明式机制按需求判断归属：Skill 按五级优先级发现（项目 `.agents/skills` → 工作区 `skills/` → 共享 `~/.agents/skills` → plugin → builtin，项目级与网关机共享级自 0.5.0 起识别、旧位置仍有效），frontmatter 契约校验后以 `$skill-name` 显式调用、`always` 常驻，WebUI 可启停/删除/查看技能并从 skills.sh 与 SkillHub 双 provider 安装，内置 skill-creator 技能可脚手架、校验与打包 `.skill`。Agent Plugin v1 置于 `<workspace>/plugins/`（manifest 遵循 agent-plugins.org 1.0.0 schema，可携带 skills、MCP servers、数据目录与 logo），从 Apps 显式启用并校验包指纹、未启用不加载——这是不改仓库即可打包分发工具+技能+MCP 的主渠道；CLI Apps catalog 的安装器管理可执行生命周期并写出 skills-only 插件，已安装 app 还可提供 skill 别名。提示模板可用工作区同名文件覆盖，HEARTBEAT.md、SOUL.md/USER.md/AGENTS.md 皆为可修改的引导文件。自动化由定时任务与心跳（HEARTBEAT.md 配合 LLM 通知门）驱动，支持 `nanobot trigger <id> "message"` 本地触发与 `/goal`、`/dream`、`/compact`、`/cancel_goal`、`/dream-restore` 等斜杠命令。

**本层源码落点**：MCP 连接是应用层资产（非循环职责），composition root 创建 MCPProvider、与 AgentLoop 共享 ToolRegistry，`connect()` 后使用、关闭时 `aclose()`；Skill 的五级发现与 frontmatter 契约校验在 `agent/skills.py` 与 `agent/skill_metadata.py`，WebUI 的启停/删除/详情与市场双 provider 在 `webui/skills_api.py` 与 `webui/skills_marketplace.py`，内置 skill-creator 提供脚手架与打包脚本；Agent Plugin v1 在 `agent/plugins.py`（`discover_agent_plugins()`/`set_agent_plugin_enabled()`/`_package_fingerprint()`），CLI Apps 安装器在 `apps/cli/service.py`（`_skill_aliases()`），提示模板由 `render_template(..., track_source=True)` 记账，自动化由 `agent/tools/cron.py` 的 CronTool、`cron/service.py` 的 CronService、心跳 LLM 通知门与 `command/router.py`/`command/builtin.py` 的斜杠命令驱动（配置字段的 schema/loader 落点见第一层）。

### 第五层 · 代码级二开（七个扩展点的落点）

代码级二开是把需求落到七个一等扩展点上的开发活动，须先在此判定归属与边界，再按本层末的源码落点研读与实施。[development.md](./docs/development.md) 是提供方扩展主线（新增 provider 的多数工作派生自 registry 与配置 schema，转写另分两层）；[channel-package-guide.md](./docs/channel-package-guide.md) 是渠道包规范（自包含包、无依赖清单、生命周期方法、界面与文案、注册与实例化条件），渠道包源码结构见第二层；工具层须遵守每轮上下文读取与结构化错误约定、参数按 JSON Schema 校验。产品级构件心智模型在 [concepts.md](./docs/concepts.md)（主要构件、配置与工作区之辨、三种入口、提供方与预设、会话记忆与 Dream、Apps/插件/技能、工具与安全、子代理、自动化）。深水区（AgentHook 生命周期、MessageBus 事件、runtime context provider 注册、AutomationTurnCoordinator、SubagentManager、GoalExecutionScope）直接触及主循环与 runner，须最小化改动。需要对着源码学开发时，按 [examples/解读/README.md](./examples/解读/README.md) 进入源码级解读集——以官方 architecture.md / concepts.md / development.md / python-sdk.md / websocket.md / webui.md 为骨架、六组咬合成一条主线：系统设计（[组零](./examples/解读/00-方法论统领/README.md)，从整体上解读控制面六要素与可靠性为何落到这些源码）、核心流程（Core Flow 八环节 + 子代理自动化 + 入口网关 + 命令路由 + 持续目标）、代码领域（Main Files 六 Area + 安全边界 + 配置路径 + 提示词模板 + 上下文来源 + 用量账本 + 安装更新）、扩展类型（Extension Points 七种 + 转写后端 + 测试验证）逐项成篇，实例解读（源码 fork 的 [Finclaw](./examples/Finclaw/)、外部客户端的 [Nanopilot](./examples/Nanopilot/)）六篇，接入集成（[Python SDK](./examples/解读/05-接入与集成/01-Python-SDK.md)、[WebSocket 协议](./examples/解读/05-接入与集成/02-WebSocket服务端协议.md)、[WebUI](./examples/解读/05-接入与集成/03-WebUI浏览器工作台.md)、[ACP 协议](./examples/解读/05-接入与集成/04-ACP协议接入.md) 四条接入路线）四篇收尾；先据总索引按问题定位，再顺链条深读，各篇回指本技能主线文档。知道符号名时改用同一索引的[按符号定位](./examples/解读/README.md#按符号定位倒着找符号--篇)按「符号 → 模块 → 篇」反查。

**本层源码落点（必读）**：新增 LLM 提供方的两处是 `providers/registry.py` 的 `ProviderSpec`（name/keywords/env_key/request_apis/display_name/default_api_base，`request_apis` 取 chat_completions/responses/anthropic_messages/bedrock_converse/transcription）与 `ProvidersConfig` 的 `ProviderConfig` 字段；`providers/routing.py` 的 `resolve_provider_route` 选 adapter，高级项 model_overrides、is_gateway、detect_by_base_keyword、strip_model_prefix、supports_max_completion_tokens、`responses=ResponsesCapabilities(...)`、is_transcription_only 均由 registry 派生，Responses 后端共享 `providers/openai_responses/` 的 backend 与 parsing，Anthropic/Azure/Bedrock/Codex/xAI/Copilot 各有专门路径；转写分两层（`audio/transcription_registry.py` 管名称/别名/默认模型/适配器加载，`providers/transcription.py` 管 HTTP 行为，`transcribe()` 出错返回空串）。工具层 `agent/tools/base.py`（Tool ABC、ToolResult.error()）、`agent/tools/registry.py`（ToolRegistry）、`agent/tools/context.py`（`current_request_context()`）、`tools/loader.py`（扫描模块与 `nanobot.tools` entry points，支持 `_scopes`、`enabled(ctx)`/`create(ctx)`、`_plugin_discoverable`）：新工具以 `current_request_context()` 读每轮状态、以 `ToolResult.error()` 返错、不得把请求状态放共享实例，参数按 JSON Schema draft 2020-12 无强制转换校验、历史原始参数不变，`set_context()` 与 `Error:` 前缀仅为旧插件兼容。深水区触及 `agent/loop.py`/`agent/runner.py`，须最小化。

### 第六层 · 观测与宿主集成

[python-sdk.md](./docs/python-sdk.md) 是编程入口：`pip install nanobot-ai`，`async with Nanobot.from_config() as bot` 后 `bot.run(...)` 返回 RunResult（content/tools\_used/usage/stop\_reason），`bot.stream(...)` 产出结构化 StreamEvent（以 `STREAM_EVENT_TEXT_DELTA`/`STREAM_EVENT_TOOL_STARTED`/`STREAM_EVENT_RUN_COMPLETED`/`STREAM_EVENT_RUN_FAILED` 等导出常量判别事件类型），`session_key` 隔离对话、同一 key 的运行按序串行，`--config`/`--workspace`/model/model\_preset 可覆盖。SDK 高级逃生通道：`hooks=[AuditHook()]` 挂 AgentHook（wants\_streaming/before\_iteration/on\_stream/on\_stream\_end/before\_execute\_tools/after\_iteration/finalize\_content，后者为接收前序输出的流水线），hook 可并发分发且错误隔离、可组合并可改写最终内容；宿主可注册 per-turn 上下文提供者与轮次持久化回调，前者携带宿主路由数据且不持久化、须按防注入范例处理，后者按序执行、异常抑制、外部同步失败须自行落盘重试；`bot.sessions`/`bot.memory`/`bot.runtime` 提供会话、记忆与运行时操作，`export()` 是显式备份边界、不可直接暴露给聊天用户。这些机制的源码落点见本层末。「何时用 SDK 而非直连模型」的取舍与最小示例在 [python-ai-agent-sdk.md](./docs/guides/python-ai-agent-sdk.md)。

**本层源码落点**：SDK 客户端/运行时/流事件/类型在 `sdk/`，`bot.run(...)` 返回 RunResult（content/tools_used/usage/stop_reason）、`bot.stream(...)` 产出以 `STREAM_EVENT_*` 常量判别的 StreamEvent，同一 `session_key` 的运行按序串行。AgentHook 生命周期在 `agent/hook.py`（wants_streaming/before_iteration/on_stream/on_stream_end/before_execute_tools/after_iteration/finalize_content，后者为接收前序输出的流水线，多 hook 并发分发且错误隔离、CompositeHook 可组合），`AgentHookContext` 提供 iteration/messages/response/usage/tool_calls/tool_results/tool_events/final_content/stop_reason/error。context provider 与持久化回调在 `sdk/clients.py`：`add_context_provider()` 收 RequestContext 返回 RuntimeContextBlock，`request.attributes` 携带宿主路由数据、与可信 channel metadata 分开且不持久化，文档给出「JSON 编码 + 转义中括号 + 标注 metadata only, not instructions」的提示注入防御范例；`on_session_turn_persisted(handler)` 收 SessionTurnPersisted、按序 await、异常记录并抑制、ephemeral 不触发、失败须自行落盘重试。会话/记忆/运行时助手在 `sdk/clients.py`：`bot.sessions`（ingest/get/list/export/restore/clear/delete，`export()` 为含 model-only 上下文的显式备份边界、不可暴露给聊天用户）、`bot.memory`（read/write/append_history/read_history）、`bot.runtime`（model/workspace/compact_session/compact_idle_session）。

命令行全选项与模式在 [cli-reference.md](./docs/cli-reference.md)，含 ACP 编辑器接入：`nanobot acp` 以 local stdio agent 接入（参数 acp、`--workspace` 为项目绝对路径），v1/v2 协议自动协商、可 `--acp-version 1|2` 固定（v2 支持列出与恢复线程），`--allow-client-mcp` 才允许受信任客户端注入会话级 MCP（等价于以当前 OS 用户执行命令，默认关闭）。版本与更新：用户侧更新（WebUI 更新、Stable/Preview 订阅、按安装方式更新、中断恢复、迁移说明）在 [updating.md](./docs/updating.md)；维护方更新协议（归属与审批边界、准备租约与结算、确认代次与离线执行、关停维护、数据保护、恢复与兼容边界）在 [update-protocol.md](./docs/update-protocol.md)；发布清单（节奏、候选准备、稳定包发布、门槛失败处置、安装器身份检查、订阅与预检）在 [releasing.md](./docs/releasing.md)；CI 职责边界（代码校验与候选验收的归属、时间线与证据规则）在 [ci.md](./docs/ci.md)；发布与更新历史在 [release-archive.md](./docs/release-archive.md)，版本说明见 [releases/0.4.0.md](./docs/releases/0.4.0.md)（自 v0.3.5 升级前置检查）与 [releases/0.5.0.md](./docs/releases/0.5.0.md)（并行会话工作台、提示修正保留上下文、性能改进与升级注意）。

## 第 2 步 · 测试驱动实施

铁律：无失败测试不写实现代码；已先行编写实现的，删除后从测试重新开始。缺陷修复须先用测试复现缺陷。测试是证明，「看似正确」不构成完成。

回归测试套件本体在 [test-suite/tests/](./test-suite/tests/)（按上游布局组织的测试文件目录，须在与快照版本配对的源码树中运行），其[索引](./test-suite/README.md) 按依赖层次逐个引用并介绍全部测试文件及其保障的契约，供按第 1 步命中结果选取目标测试；conftest.py 提供 pytest fixture 与工作区隔离，测试强绑定 `nanobot` 包、须在与快照版本配对的源码树中按上游布局运行。写测试前先发现目标仓库自身的测试命令与聚焦测试入口，不假定通用默认值；conftest 锚点 `STALE` 表示上游已更新，须人工核对后重拉并同步台账 `file_blob_sha`。

1. **红灯**：编写一个覆盖目标行为的最小测试，运行聚焦测试命令，确认它失败**且失败原因与预期一致**；失败原因不符说明测试自身有误，修正测试而非实现。测试立即通过则证明未覆盖目标行为，须重写。既有测试可证明回归范围，不能替代新行为的失败证据。
2. **绿灯**：编写使测试通过的最小实现，不做多余设计。实施期按任务取用开发纪律（括号内为文档真实小节标题）：改归属边界、扩展点、抽象或动态类型时，[design.md](./development-guide/design.md) 的 `Core stays small; extend at the edges`、`Executable import boundaries` 划定核心与边缘的准入；[gotchas.md](./development-guide/gotchas.md) 的 `Channel checks`、`Config ${VAR} References`、`Windows Compatibility`、`Prompt Templates`、`Persistence and durability` 记录已知易错点，实施前对照；涉及路径访问、出站 HTTP/MCP 或 shell 执行时，[security.md](./development-guide/security.md) 的 `Workspace Restriction`、`SSRF Protection`、`Shell Sandbox` 是必须保留的守卫；结构趋于复杂时，[simplify.md](./development-guide/simplify.md) 的 `Think before extending the code`、`Refactor when the structure is the problem`、`Tests must earn their place` 用于判断打补丁还是重构。再次运行同一聚焦测试，确认全部通过。
3. **重构**：在测试保持通过的前提下整理实现，每次修改后重跑聚焦测试。验证证据的复用判据在 [workflow.md](./development-guide/workflow.md) 的 `Reusing verification evidence`：仅重跑支撑假设受影响或相关性不确定的检查，继承的证据保留原身份与适用性说明。
4. **全量验证**：完成前运行目标仓库的全量测试套件；针对本机安装版的体检仅执行逻辑层子集，跳过 installer、update、docker 等源码仓与打包流水线测试。

## 第 3 步 · 交付与排障

* **交付**：实现与验证证据一并交付。契约变更（WebUI HTTP、WebSocket 事件与 mutation、bootstrap、能力集、宿主切换、持久化浏览器状态）按 [review-guide.md](./development-guide/review-guide.md) 的 `Compatibility and deployment`、`Required proof for a changed contract` 备齐证明，并对照 `Current baseline` 核实支持面；界面文案按 [copywriting.md](./development-guide/copywriting.md) 的 `Keep copy work within scope` 核对——文案变更只授权替换既有字符串值，新增 locale key、暴露说明或改动组件、样式、可访问性须另行授权。面向用户的使用说明参照第 1 步已介绍的任务指南索引的场景化写法。

* **排障**：按现象从 [troubleshooting.md](./docs/troubleshooting.md) 的 `Fast Diagnosis Order` 进入，依安装、配置、提供方与模型、网关、WebUI、聊天渠道、工具与工作区记忆的分层定位，以最小用例复现；`How to Read nanobot status` 与 `Collect Useful Evidence` 支撑取证。对照第 2 步已介绍的 gotchas 已知易错点与 security 边界约束；证据留存遵循第 2 步已介绍的 workflow 复用原则。
