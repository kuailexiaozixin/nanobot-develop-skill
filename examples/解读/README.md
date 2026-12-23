# nanobot 源码级解读文档集

> 本目录是对 nanobot 的**源码级解读文档集**，以官方 [concepts.md](../../docs/concepts.md) 的构件地图与 [navigation.md](../../development-guide/navigation.md) 的「Code and test map」（行为 → 源码 → 测试）为依据，把运行时核心流程、静态代码领域、扩展缝**逐项拆成独立专题**，并把 Loop vs Runner、Context Budgets、Config and Paths、Memory and Sessions、Security、Testing 等深度机制融入对应篇；另设组零从整体上解读 nanobot 的设计逻辑。全部文章按一条主线咬合：**懂设计 → 懂运行时 → 看代码 → 找缝 → 做实战 → 接外部**，前一组交棒后一组。文档只写研读结论、不改项目快照；随版本变动的读数一律以当场 `git log` 与上游仓库为准，正文不写死。

## 一条主线，层层递进

```text
组零 系统设计（道）→ 组一 核心流程（动态）→ 组二 代码领域（静态）→ 组三 扩展类型（缝）→ 组四 实例解读（实战）→ 组五 接入集成（外部）
  控制面+可靠性       8 环节+后台+入口+命令+目标   6 Area+安全+配置+模板+来源+账本+更新   8 拓展+测试        四实例路线   SDK/WebSocket/WebUI/ACP
```

| 组 | 回答的问题 | 入口 |
|---|---|---|
| 组零 · 系统设计 | 为什么这么设计？控制面六要素 + 可靠性怎么落到源码？ | [组零 README](00-方法论统领/README.md) |
| 组一 · 核心流程 | 一条消息怎么流？后台怎么干活？命令怎么拦？目标怎么跨轮推进？ | [组一 README](01-核心流程/README.md) |
| 组二 · 代码领域 | 代码按什么落盘、提示词怎么装配、上下文来源怎么记账、成本怎么观测、怎么安装更新、命令怎么安全执行、中断怎么恢复？ | [组二 README](02-代码领域/README.md) |
| 组三 · 扩展类型 | 哪里能插、怎么加、怎么验证？ | [组三 README](03-扩展类型/README.md) |
| 组四 · 实例解读 | 各真实实例怎么据此改造/对接/嵌入？ | [组四 README](04-实例解读/README.md) |
| 组五 · 接入集成 | 外部系统怎么把 nanobot 接进去？ | [组五 README](05-接入与集成/README.md) |

## 按问题定位

**懂设计**（为什么这么设计）：控制面六要素 + 可靠性 ↔ nanobot 源码 → [组零](00-方法论统领/README.md)

**懂本体**（[concepts.md](../../docs/concepts.md) 与 [navigation.md](../../development-guide/navigation.md) 映射）：

- 消息从进到出经过什么 → [组一·核心流程](01-核心流程/README.md)（Channel → Bus 入 → Loop → Runner ⇄ Provider/Tools → Bus 出 → State）
- Runner 与 Loop 怎么分工、上下文超预算怎么办 → [领域 3 模型工具对话循环](02-代码领域/03-模型工具对话循环.md)
- 斜杠命令为什么不经模型、`/goal` 怎么改写消息 → [流程 11 命令路由与斜杠指令](01-核心流程/11-命令路由与斜杠指令.md)
- 目标怎么跨轮持续推进、谁有权改目标 → [流程 12 持续目标与 Goal 运行时](01-核心流程/12-持续目标与Goal运行时.md)
- 配置/工作区路径、agent workspace vs project workspace → [领域 4 上下文构建](02-代码领域/04-上下文构建.md)
- 系统提示词怎么装配、软约束怎么落地 → [领域 9 提示词模板与软约束面](02-代码领域/09-提示词模板与软约束面.md)
- 上下文从哪来、怎么记来源、怎么画成图 → [领域 10 上下文来源与图谱](02-代码领域/10-上下文来源与图谱.md)
- 会话双历史、长期记忆与 Dream → [领域 5 会话存储](02-代码领域/05-会话存储与压缩.md)、[领域 6 长期记忆与 Dream](02-代码领域/06-长期记忆与Dream.md)
- 用量怎么记账、成本怎么观测、评估器怎么打分 → [领域 11 用量账本与成本观测](02-代码领域/11-用量账本与成本观测.md)
- 怎么安装、更新、回滚、迁移 → [领域 12 安装更新与迁移](02-代码领域/12-安装更新与迁移.md)
- 命令怎么安全执行、沙箱怎么隔离、进程树怎么收 → [领域 13 执行层与沙箱隔离](02-代码领域/13-执行层与沙箱隔离.md)
- 进程中断怎么接上、追加消息怎么不丢、工具副作用怎么不重放 → [领域 14 会话恢复与长时运行](02-代码领域/14-会话恢复与长时运行.md)
- 安全边界（workspace/shell/SSRF/安装/通道）→ [领域 7 安全边界](02-代码领域/07-安全边界.md)、[实例 3 安全与认证](04-实例解读/03-安全与认证.md)

**Loop / 恢复主题怎么读**（同一主题按环节分篇，此处钉死唯一主篇，避免重复翻找）：

| 你要解决的问题 | 唯一主篇 | 辅助篇 |
|---|---|---|
| Loop 的设计动机、两层循环、控制论视角 | [组零 01 Loop 工程](00-方法论统领/01-Loop工程与收敛控制.md) | — |
| 目标怎么设计（先定验收/防作弊/等待入状态） | [组零 05 目标工程视角](00-方法论统领/05-目标工程视角.md) | [流程 12 持续目标与 Goal 运行时](01-核心流程/12-持续目标与Goal运行时.md)、[领域 7 安全边界](02-代码领域/07-安全边界.md)（防作弊落点） |
| 循环怎么跑：调度层 + 7-stage 执行层 | [流程 3 AgentLoop](01-核心流程/03-AgentLoop.md) | [领域 2 轮次编排](02-代码领域/02-轮次编排.md)（静态装配） |
| 模型工具迭代、长度/空响应恢复 | [流程 4 AgentRunner](01-核心流程/04-AgentRunner.md) | [领域 3 对话循环](02-代码领域/03-模型工具对话循环.md)（数据结构/治理） |
| checkpoint 恢复、进程中断续跑、副作用不重放 | [领域 14 会话恢复](02-代码领域/14-会话恢复与长时运行.md) | — |
| continuation 跨轮、目标持续推进 | [流程 12 Goal 运行时](01-核心流程/12-持续目标与Goal运行时.md) | [流程 3 §5.3](01-核心流程/03-AgentLoop.md)（迭代上限续做） |
| 子代理/定时/心跳如何注入 Loop | [流程 9 子代理与自动化](01-核心流程/09-子代理与自动化.md) | — |
- 子代理、定时任务、心跳自检 → [流程 9 子代理与自动化](01-核心流程/09-子代理与自动化.md)
- 语音转写后端怎么加 → [拓展 8 Transcription Provider](03-扩展类型/08-Transcription-Provider.md)
- 四种入口、Gateway 起什么、双端口、装系统服务 → [流程 10 入口与网关部署](01-核心流程/10-入口与网关部署.md)
- 配置/路径体系、env 替换、workspace 之辨 → [领域 8 配置与路径体系](02-代码领域/08-配置与路径体系.md)
- 测试与验证 → [拓展 9 测试与验证](03-扩展类型/09-测试与验证.md)

**做开发**：

- 加 LLM 后端 / 通道 / 工具 / 技能 / MCP / 插件 → [组三·扩展类型](03-扩展类型/README.md)
- 源码 fork 怎么改造 → [实例 1 骨架](04-实例解读/01-架构与工程骨架.md)、[实例 2 扩展对接](04-实例解读/02-扩展集成与协议对接.md)、[实例 5 交付](04-实例解读/05-交付与升级.md)
- 做外部客户端（浏览器/移动端/第三方接入）→ [实例 2 协议对接](04-实例解读/02-扩展集成与协议对接.md)、[实例 3 安全](04-实例解读/03-安全与认证.md)、[实例 4 状态](04-实例解读/04-数据与状态.md)
- 四条路怎么选 → [实例 1 路线表](04-实例解读/01-架构与工程骨架.md)、[实例 5 选择判据](04-实例解读/05-交付与升级.md)

**接外部系统**（组五）：

- 用 Python 把 agent 嵌进自己进程 → [01 Python SDK](05-接入与集成/01-Python-SDK.md)
- 用任意语言经 WebSocket 对接（完整线协议/token/多会话/附件）→ [02 WebSocket 协议](05-接入与集成/02-WebSocket服务端协议.md)
- 给自己的客户端找官方参照 / 理解 WebUI 宿主 → [03 WebUI](05-接入与集成/03-WebUI浏览器工作台.md)
- 让 IDE / 编辑器把 nanobot 当成 agent 后端（stdio + 握手 + 客户端 MCP）→ [04 ACP 协议接入](05-接入与集成/04-ACP协议接入.md)
- 搞清 WebUI 背后那批 HTTP 业务 API（逐端点/鉴权/响应）→ [05 Web API 源码解读](05-接入与集成/05-Web-API源码解读.md)
- 不改源码、给 WebUI 加菜单/外框（非侵入外壳式二开）→ [06 改界面·外壳式二开](05-接入与集成/06-改界面-外壳式二开.md)

## 按符号定位（倒着找：符号 → 篇）

### 怎么读这张表

- **知道符号，不知在哪篇** → 用本表，按符号名找到"篇"列。
- **知道要解决的问题，不知符号** → 用[上面"按问题定位"](#按问题定位)。
- **想顺着读完整条主线** → 按组零→组五顺序读。

---

### 组零 · 系统设计

| 符号 | 模块 | 篇 |
|---|---|---|
| 控制面六要素（设计归纳，非单一符号） | 全局 | [00 系统设计总览](00-方法论统领/00-系统设计总览.md) |
| `stop_reason`、`_MAX_EMPTY_RETRIES`、`_MAX_LENGTH_RECOVERIES` | `agent/loop.py`、`agent/runner.py` | [01 Loop 工程与收敛控制](00-方法论统领/01-Loop工程与收敛控制.md) |
| `read_only`、`concurrency_safe`、`exclusive` | `agent/tools/base.py` | [02 约束治理与安全边界](00-方法论统领/02-约束治理与安全边界.md) |
| `build_workspace_scope()`、`resolve_url_target()` | `security/workspace_access.py`、`security/network.py` | [02 约束治理与安全边界](00-方法论统领/02-约束治理与安全边界.md) |
| 8 段装配、外部真相源三层 | `agent/context.py` | [03 上下文与记忆工程](00-方法论统领/03-上下文与记忆工程.md) |
| `FallbackProvider`、`_PRIMARY_FAILURE_THRESHOLD`、`_CHAT_RETRY_DELAYS` | `providers/fallback_provider.py`、`providers/base.py` | [04 可靠性工程](00-方法论统领/04-可靠性工程.md) |
| `PROVIDERS`、`ProviderSpec`、`RUNTIME_CONTEXT_TAG`、`_atomic_write`、`@dataclass(slots=True)` | `providers/registry.py`、`runtime_context.py`、`cron/service.py`、`utils/atomic_file.py` | [06 编码工艺与工程原则](00-方法论统领/06-编码工艺与工程原则.md) |

### 组一 · 核心流程

| 符号 | 模块 | 篇 |
|---|---|---|
| InboundMessage / OutboundMessage | `channels/`、`bus/` | [01 Channel](01-核心流程/01-Channel.md)、[02 Bus 入站](01-核心流程/02-MessageBus入站.md) |
| `AgentLoop` 7-stage、restore/compact/command/build/run/save/respond | `agent/loop.py` | [03 AgentLoop](01-核心流程/03-AgentLoop.md) |
| `AgentRunner._run_core`、`max_iterations`、`followup_requested` | `agent/runner.py` | [04 AgentRunner](01-核心流程/04-AgentRunner.md) |
| Provider 流式、tool call 发起 | `providers/base.py` | [05 Provider](01-核心流程/05-Provider.md) |
| `ToolRegistry.prepare_call()`、`execute()`、`ToolResult` | `agent/tools/registry.py`、`agent/tools/base.py` | [06 Tools](01-核心流程/06-Tools.md) |
| OutboundMessage 出站、回平台 | `bus/`、`channels/` | [07 MessageBus 出站](01-核心流程/07-MessageBus出站.md) |
| Session / memory / hooks / skills / templates 旁路 | `session/`、`agent/` | [08 State](01-核心流程/08-State.md) |
| 子代理、cron/trigger/heartbeat | `agent/subagent.py`、`cron/`、`triggers/` | [09 子代理与自动化](01-核心流程/09-子代理与自动化.md) |
| Gateway、四种入口、双端口、系统服务 | `gateway/`、`cli/` | [10 入口与网关部署](01-核心流程/10-入口与网关部署.md) |
| `CommandRouter`、`CommandExpansion`、`BuiltinCommandSpec`、`_CORE_BINDINGS`、`HIDDEN_HISTORY_META` | `command/router.py`、`command/builtin.py`、`session/history_visibility.py` | [11 命令路由与斜杠指令](01-核心流程/11-命令路由与斜杠指令.md) |
| `install_goal()`、`CreateGoalTool`、`UpdateGoalTool`、`GoalInputScope`、`GoalExecutionScope`、`GOAL_STATE_KEY`、`ExecutionPolicy` | `goal/`、`agent/goal_permission.py`、`session/goal_state.py`、`agent/execution_policy.py` | [12 持续目标与 Goal 运行时](01-核心流程/12-持续目标与Goal运行时.md) |

### 组二 · 代码领域

| 符号 | 模块 | 篇 |
|---|---|---|
| `InboundMessage`、`OutboundMessage`、总线队列 | `bus/events.py`、`bus/queue.py` | [01 消息事件与队列](02-代码领域/01-消息事件与队列.md) |
| `AgentLoop`、Loop vs Runner 边界 | `agent/loop.py` | [02 轮次编排](02-代码领域/02-轮次编排.md) |
| `AgentRunner`、Context Budgets、`input_budget`、`apply_tool_result_budget` | `agent/runner.py`、`agent/context_governance.py` | [03 模型工具对话循环](02-代码领域/03-模型工具对话循环.md) |
| `build_system_prompt()`、`ContextBuilder` | `agent/context.py` | [04 上下文构建](02-代码领域/04-上下文构建.md) |
| `SessionManager`、双历史、`AutoCompact` | `session/manager.py`、`agent/autocompact.py` | [05 会话存储与压缩](02-代码领域/05-会话存储与压缩.md) |
| `Consolidator`、`run_dream()`、`dream_lock`、`build_dream_prompt()` | `agent/memory.py`、`agent/dream.py` | [06 长期记忆与 Dream](02-代码领域/06-长期记忆与Dream.md) |
| `build_workspace_scope()`、`resolve_url_target()`、安装租约、channel ACL | `security/` | [07 安全边界](02-代码领域/07-安全边界.md) |
| `schema.py`、`loader.py`、`paths.py`、`max_tokens`、`context_window_tokens`、`max_tool_iterations` | `config/` | [08 配置与路径体系](02-代码领域/08-配置与路径体系.md) |
| `render_template()`、`templates/agent/`、`_snippets/untrusted_content.md`、`load_workspace_prompt_override()` | `utils/prompt_templates.py`、`utils/workspace_prompts.py`、`templates/agent/` | [09 提示词模板与软约束面](02-代码领域/09-提示词模板与软约束面.md) |
| `record_source()`、`capture_sources()`、`PromptSourcesEvent`、`ContextNode`/`ContextEdge`、`merge_graph()`、`graph_from_sources()`、`parse_context_graph()`、`SourceReceipt` | `context_sources.py`、`context_graph.py`、`file_references.py` | [10 上下文来源与图谱](02-代码领域/10-上下文来源与图谱.md) |
| `LLMCallRecord`、`LLMUsage`、SQLite `llm_calls` 表、`LLMUsageSource`、`MAX_CALLS_RETAINED`、`MAX_DAYS_RETAINED` | `llm_usage/` | [11 用量账本与成本观测](02-代码领域/11-用量账本与成本观测.md) |
| `UpdatePlan`、`UpdatePlans`、`ReleaseCatalogue`、`ReleaseFeed`、`Phase`、`JobStatus`、`InstallationSnapshot`、`BackupSource`、`installation_lock.py`、`release_trust.py` | `update_*.py`、`releases.py`、`installation_*.py` | [12 安装更新与迁移](02-代码领域/12-安装更新与迁移.md) |
| `build_sandbox_argv()`、`_bwrap`、`_seatbelt`、`_BACKENDS`、`resolve_sandbox_launcher()`、`supported_sandbox_backend()`、`ProcessTree`、`spawn_process_tree()`、`WindowsJob`、`ExecSessionManager`、`open_redirected_get()` | `execution/`、`security/sandbox_launcher.py`、`agent/tools/shell.py`、`agent/tools/exec_session.py` | [13 执行层与沙箱隔离](02-代码领域/13-执行层与沙箱隔离.md) |
| `RUNTIME_CHECKPOINT_KEY`、`PENDING_FOLLOWUPS_KEY`、`runtime_checkpoint_is_well_formed()`、`restore_runtime_checkpoint()`、`record_pending_followup()`、`RecoveryCoordinator`、`snapshot_capacity()`、`UNFINISHED_TAIL` | `session/recovery.py`、`session/sqlite_archive.py`、`session/snapshot_capacity.py`、`webui/recovery.py` | [14 会话恢复与长时运行](02-代码领域/14-会话恢复与长时运行.md) |
| `ContextGovernor`、`ContextGovernanceConfig`、`ContextCompactionState`、`ModelRequestState`、`ensure_request_fits()`、`_compact_request_history()`、`normalize_tool_result()`、`ContextWindowExceededError` | `agent/context_governance.py`、`agent/runner.py` | [15 上下文治理与预算](02-代码领域/15-上下文治理与预算.md) |

### 组三 · 扩展类型

| 符号 | 模块 | 篇 |
|---|---|---|
| Provider 基类、注册 | `providers/` | [01 Provider](03-扩展类型/01-Provider.md) |
| Channel 适配器 | `channels/` | [02 Channel](03-扩展类型/02-Channel.md) |
| `Tool` 基类、能力标记 | `agent/tools/base.py` | [03 Tool](03-扩展类型/03-Tool.md) |
| Agent Plugin | `plugins/` | [04 Agent Plugin](03-扩展类型/04-Agent-Plugin.md) |
| `MCPProvider`、`NANOBOT_OP_SERVER`、`mcp_server_name_conflicts` | `agent/tools/mcp.py` | [05 MCP](03-扩展类型/05-MCP.md) |
| 五级发现、渐进加载、`$skill-name` | `skills/`、`agent/skills.py` | [06 Skill](03-扩展类型/06-Skill.md) |
| CLI App | `cli/` | [07 CLI App](03-扩展类型/07-CLI-App.md) |
| Transcription Provider | `audio/` | [08 Transcription Provider](03-扩展类型/08-Transcription-Provider.md) |
| 回归测试套件组织 | `test-suite/tests/` | [09 测试与验证](03-扩展类型/09-测试与验证.md) |

### 组四 · 实例解读

| 符号 | 模块 | 篇 |
|---|---|---|
| 各实例工程骨架 | `Finclaw/`、`Nanopilot/`、`ScholarPilot/`、`QuantNodes/` | [01 架构与工程骨架](04-实例解读/01-架构与工程骨架.md) |
| `_register_default_tools()`、`ResearchCliAppManager`、`ConsentHook`、`ServerFrame`、`_handleFrame()` | `Finclaw/finclaw/agent/`、`ScholarPilot/vendor/`+`research_ext/`、`Nanopilot/src/lib/` | [02 扩展集成与协议对接](04-实例解读/02-扩展集成与协议对接.md) |
| token 认证、中继白名单、CLI-App 路径门禁 | `Nanopilot/src/lib/`、`ScholarPilot/vendor/nanobot/apps/cli/` | [03 安全与认证](04-实例解读/03-安全与认证.md) |
| 各实例的数据与状态处理 | `Finclaw/`、`Nanopilot/`、`ScholarPilot/` | [04 数据与状态](04-实例解读/04-数据与状态.md) |
| 交付、升级、打包 | `Finclaw/`、`Nanopilot/`、`ScholarPilot/` | [05 交付与升级](04-实例解读/05-交付与升级.md) |
| 适配器 / 关注点分离 / 依赖倒置 / 策略 / 防御性编程 / DRY / KISS | 教学归纳（非单一符号） | [06 方法论精要](04-实例解读/06-方法论精要.md) |

### 组五 · 接入与集成

| 符号 | 模块 | 篇 |
|---|---|---|
| `Nanobot` facade、`run`/`stream`、`RunResult`、`StreamEvent`、`SDKStreamingHook` | `nanobot.py`、`sdk/` | [01 Python SDK](05-接入与集成/01-Python-SDK.md) |
| WebSocket `ServerFrame`、token 签发、多会话复用、二进制附件 | `channels/websocket/` | [02 WebSocket 服务端协议](05-接入与集成/02-WebSocket服务端协议.md) |
| topics/panes、workspace/access、apps/skills/automations | `webui/` | [03 WebUI 浏览器工作台](05-接入与集成/03-WebUI浏览器工作台.md) |
| `NanobotAgent`、`_Handshake`、`V1Agent`、`V2Agent`、`WirePrompt`、`SessionMCP`、`client_servers()`、`_SessionTools`、`acp` CLI | `acp/`、`cli/commands.py` | [04 ACP 协议接入](05-接入与集成/04-ACP协议接入.md) |

---

### 容易混淆的几组符号

| 符号 | 别和它搞混 | 辨析 |
|---|---|---|
| `AgentLoop` vs `AgentRunner` | 名字相近 | Loop 面向通道的一轮（调度层+7-stage，源码主场[流程 3](01-核心流程/03-AgentLoop.md)），Runner 面向模型的循环（while+max_iterations，[流程 4](01-核心流程/04-AgentRunner.md)）；概念层对照见[组零 01](00-方法论统领/01-Loop工程与收敛控制.md)。 |
| 执行边界 checkpoint vs 恢复态 checkpoint | 都叫 checkpoint | 前者是 Runner 内的可恢复执行点（`AgentCheckpoint`，[流程 4](01-核心流程/04-AgentRunner.md)），后者是 `session.metadata` 里的持久化恢复键+投影（[领域 14](02-代码领域/14-会话恢复与长时运行.md)）。前者在内存里管一次执行的续跑，后者落盘管跨进程的续跑。 |
| `CommandRouter` vs `GoalInputScope._authorizes` | 都在入口层 | 前者拦斜杠命令、不经模型（[流程 11](01-核心流程/11-命令路由与斜杠指令.md)）；后者管"谁有权改目标"（[流程 12](01-核心流程/12-持续目标与Goal运行时.md)） |
| `context_sources.py` vs `context_graph.py` | 都讲上下文 | 前者**记录来源**（谁贡献了哪些文本），后者**组织成图**（节点/边/合并）。见[领域 10](02-代码领域/10-上下文来源与图谱.md) |
| `context_window_tokens` vs `input_budget` vs `max_tool_result_chars` | 都是"预算" | window 是模型上下文总量，input_budget 是输入侧切分，tool_result_chars 是工具结果截断。见[领域 8](02-代码领域/08-配置与路径体系.md)、[领域 3](02-代码领域/03-模型工具对话循环.md) |
| `AutoCompact` vs `Consolidator` vs `run_dream()` | 都和"压缩/记忆"有关 | AutoCompact 是空闲归档，Consolidator 是会话记忆巩固，run_dream 是跨会话梦境整理。见[领域 5](02-代码领域/05-会话存储与压缩.md)、[领域 6](02-代码领域/06-长期记忆与Dream.md) |
| `sqlite_archive.compress()` vs `AutoCompact` | 都在"压缩历史" | 前者是库级行压缩（含未完成尾保护，见[领域 14](02-代码领域/14-会话恢复与长时运行.md)），后者是会话内摘要检查点（见[领域 5](02-代码领域/05-会话存储与压缩.md)） |
| `sandbox_launcher` vs `security/network.py` | 都是"外部资源"把关 | 前者校验沙箱启动器来源、圈文件系统边界（[领域 13](02-代码领域/13-执行层与沙箱隔离.md)），后者挡 SSRF/内网地址（[领域 7](02-代码领域/07-安全边界.md)）——沙箱默认放行网络，网络靠后者独立管 |
| `PromptSource` vs `render_template()` | 都在提示词层 | 前者是来源记账条目，后者是模板渲染动作。见[领域 9](02-代码领域/09-提示词模板与软约束面.md)、[领域 10](02-代码领域/10-上下文来源与图谱.md) |
| `UpdatePlan` vs `InstallationSnapshot` | 都在更新子系统 | Plan 是这次更新怎么走，Snapshot/Receipt 是装了什么、能不能动。见[领域 12](02-代码领域/12-安装更新与迁移.md) |
| `V1Agent` vs `V2Agent` vs `NanobotAgent` | 都在 acp/ | 前两个是线格式适配层，最后一个是与线格式无关的会话/轮次核心。见[接入 04](05-接入与集成/04-ACP协议接入.md) |

## 与项目快照的关系

- 各实例快照（[Finclaw](../Finclaw/README.md)、[Nanopilot](../Nanopilot/README.md)、[ScholarPilot](../ScholarPilot/README.md)、[QuantNodes](../QuantNodes/README.md)）保留原样、纳入上游同步不入库；本解读集只引用、不改动。
- 本体篇（组一至组三、组五）的源码落点以官方 [concepts.md](../../docs/concepts.md)、[configuration.md](../../docs/configuration.md)、[python-sdk.md](../../docs/python-sdk.md)、[websocket.md](../../docs/websocket.md)、[webui.md](../../docs/webui.md)、[navigation.md](../../development-guide/navigation.md) 与本地 `test-suite/tests/` 为准，可用同名测试反向核实。
- 教学归纳见[实例 6 方法论精要](04-实例解读/06-方法论精要.md)，只列实例中真实可指认的方法论。

## 编排说明

- **逐项成篇**：Core Flow 各环节、Main Files 各 Area、Extension Points 各种类、各接入路线分别成篇，相关深度章节就近并入，不合并。
- **咬合成链**：每篇标"链位置"，用链标记首尾相接；每组有 README 收口、交棒下一组。
- **深度机制融入**：Loop vs Runner、Context Budgets、Config and Paths、Memory and Sessions、Security、Testing 等主题就近并入最相关的专题，不另起炉灶、避免重复。
- **双向检索**：本索引提供两个入口——[按问题定位](#按问题定位)按"道→术→代码→缝→实战→外部"顺序（顺着读，知道要了解什么但不知在哪篇时用）；[按符号定位](#按符号定位倒着找符号--篇)按"符号→模块→篇"反查（倒着找，知道类名/函数名时用）。两条入口互补、同处一篇。
