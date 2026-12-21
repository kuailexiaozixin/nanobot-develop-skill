# 流程 6 · Tools：工具执行与安全边界（源码级）

> **流程链位置**：Core Flow 第 6 站，Runner 的左右手。**源码级**——依据权威安装源码 `agent/tools/{base,registry,loader,execution,context}.py`。上游＝[流程 4 Runner](04-AgentRunner.md)，扩展写法见[拓展 3](../03-扩展类型/03-Tool.md)。

## 一、职责

Tools 给 agent 提供文件、shell、web、MCP、cron 等能力。Runner 决定调用哪个工具、`execute_tool_calls()` 执行、结果喂回模型。工具从 `agent/tools/` 与 plugin entry point 发现。

## 二、契约：`Tool` 与 `ToolResult`（base.py）

`Tool` 是 ABC，抽象成员：`name` / `description` / `parameters`(JSON Schema) / `execute()`；另有 `read_only` / `concurrency_safe` / `exclusive` 三个能力标记（影响 Runner 并发调度）、`enabled(ctx)` / `create(ctx)`（声明式构造）、`config_cls()`、`runtime_context_provider()`、`validate_params()`。

`ToolResult(str)` 是"带错误语义的字符串"：`ToolResult.error(content, error_code=...)` 构造错误结果；`is_error` 标记供 `is_tool_error_result()` 判定。

**Schema 层**（base.py）：`Schema.validate_json_schema_value()` 按 JSON Schema 校验参数——`execution.py`/Runner 在 execute 前调用，无强制类型转换。

## 三、注册与发现：`ToolRegistry` + `ToolLoader`

- `ToolRegistry`（registry.py）：`_tools: dict[str, Tool]`、`register`/`unregister` 会清 `_cached_definitions`、`excluding(disabled)` 返回 `_AllowedTools` 视图（session 级禁用工具不污染全局注册表）、`get_runtime_context_providers()` 按工具名稳定顺序收集 provider。
- `ToolLoader`（loader.py）：`discover()` 扫 `agent/tools/`、`_discover_plugins()` 扫 entry point、`load(ctx, registry, scope="core")` 装配。`_LegacyErrorPrefixTool`（loader.py）是兼容包装器，把老插件的 `set_context()` 与 `"Error:"` 前缀适配到新契约——**兼容只在加载层做，不污染核心**。

Loop 的 `_register_default_tools()`（[领域 2](../02-代码领域/02-轮次编排.md)第三节）正是用 `ToolLoader().load(ctx, self.tools)` 声明式注册。

## 四、执行：`execute_tool_calls()`（execution.py）

Runner 调用的核心函数，关键机制：
- `concurrent` 参数决定是否并发执行工具（Runner 传 `spec.concurrent_tools=True`）；
- 每个工具调用产生 `ToolCallResult(tool_call, result, event)`——event 供 hook/观测；
- **SSRF 硬拦截 + 会话级恢复**：`_SSRF_MARKERS` 匹配到私有地址时，不是直接崩掉，而是注入 `_SSRF_BOUNDARY_NOTE`（"不要换工具重试；请改用本地文件/安全 URL；若可信请加白名单到 `tools.ssrfWhitelist`"）——安全边界 +  conversation 恢复兼顾；
- `_WORKSPACE_VIOLATION_MARKERS` 同理处理越界路径；`external_lookup_counts`/`workspace_violation_counts` 传给 Runner 做重复违规检测（`repeated_external_lookup_error`）。

工具结果经 `context_governor.normalize_tool_result()` 规范化（长度/类型）——呼应 Runner 的 Context Budgets（[领域 3](../02-代码领域/03-模型工具对话循环.md)第五节）。

## 五、每请求状态：contextvar（tools/context.py）

`current_request_context()` / `bind_request_context()` / `request_context()`：工具在 execute 时用 `current_request_context()` 读本次请求状态（session key、workspace、sender 等），**不在共享 Tool 实例上存请求状态**——这是并发安全的关键。Loop 在 `_run_agent_loop` 里用 `bind_request_context` 绑定（[流程 3](03-AgentLoop.md)第四节）。

## 六、Finclaw 如何在这一环注入领域工具
## 七、QuantNodes 如何把工具注入上游 Registry

[QuantNodes](../../QuantNodes/agent/tools/) 不 fork、不基于协议，而是**在宿主进程里向上游 `ToolRegistry` 注入工具**：`register_all_quant_tools(self._loop.tools, workspace, llm_client, model)` 把 17 个量化工具（backtest/factor/alpha_evaluate/operator_lookup…）注册进门面拿到的 `self._loop.tools`（[`nanobot_bridge.py`](../../QuantNodes/agent/nanobot_bridge.py)）。它与 Finclaw 的区别很关键：Finclaw 改的是**上游 loop 源码里的注册段**，QuantNodes 碰的是**上游实例的 Registry 对象**——一个改源码、一个调 API，后者升级时不用 rebase。另有 `_filter_tools()` 按工具名构造 `ToolRegistry` 子集、`SDKCaptureHook` 挂在 `loop._extra_hooks` 抓取事件，都是"用公开/半公开对象做事、不动内核"的注入范式（[实例 2 路线 D](../04-实例解读/02-扩展集成与协议对接.md)）。



工具层是 Finclaw 相对旧版 nanobot 改动最集中的地方（Loop 里净增了领域工具注册，见[流程 3 第八节](03-AgentLoop.md#八finclaw-如何在它那一版-loop-上做修改)）。它不改 `Tool` 契约、不改执行引擎，只在旧版 `_register_default_tools()` 末尾接两段注册，用两档策略：

**第一档 · 无条件注册（14 个，依赖轻量）**：`StockQuoteTool` / `StockHistoryTool`（行情）、`FundamentalsTool` / `BalanceSheetTool` / `CashflowTool` / `IncomeStatementTool` / `InsiderTransactionsTool`（财报五项）、`TechnicalIndicatorsTool`（技术指标）、`StockNewsTool` / `MarketNewsTool`（新闻）、`SectorPerformanceTool` / `RelatedTickersTool`（板块/关联）、`WatchlistTool(workspace=...)` / `DocumentsTool(workspace=...)`（领域状态）。

**第二档 · try/except ImportError 降级注册（12 个，重依赖或可选源）**：`MacroMonitorTool`(FRED)、`SentimentTool`(FinBERT)、`SECFilingsTool`、`PortfolioTool`、`MemoryQueryTool`、`SocialSentimentTool`(Reddit)、`InstitutionalHoldingsTool`(13F)、`OptionsFlowTool`、`EarningsCalendarTool`、`CryptoTool`、`ChileanMarketTool`、`ReportTool`、`AlpacaMarketDataTool`、`StooqHistoryTool`、`InvestinyGlobalTool`。每个都包在 `try: import / except ImportError: pass` 里——少装一个库只是少一个工具，agent 照样启动。

三处值得抄的做法：

1. **密钥沿构造链注入**：宏观/社交/美股工具的 FRED、Reddit、Alpaca 密钥是 `AgentLoop.__init__` 的入参、存为 `self._fred_api_key` 等实例字段，注册时才传进工具——工具本身不读环境变量、不硬编码凭据。
2. **领域状态落工作区**：`WatchlistTool` 把自选股、投资论点、agent 观点写进 `<workspace>/WATCHLIST.md`（`_WATCHLIST_FILE`），`execute()` 做增删改查；这是"工具把业务状态外置成文件"的范式，跨会话可见、可被 `ContextBuilder` 的 `BOOTSTRAP_FILES` 注入提示词。
3. **结构化记忆独立成层**：`data/memory_db.py` 的 `MemoryDB` 用 SQLite 建 `analyses` / `events` 两张表，`store_analysis` / `query_analyses` / `search_analyses` 供工具调用——把"机构记忆"从 agent 的文本记忆里分出来，避免每轮都塞进上下文。

要点：在旧版工具缝里做领域化，不必动 `ToolRegistry` 或执行逻辑——注册合适的类、注入密钥、把状态落文件即可。

## 八、web_search 的 provider 链：裁剪依赖的连锁影响

`WebSearchTool`（`agent/tools/web.py`）是"多 provider + 统一 fallback"的内建工具，它的一个工程陷阱值得单独记：**砍掉某个 provider 的依赖，必须同步改配置默认值和 fallback 链，否则工具仍会选它、运行期报缺模块**。

**provider 选择链**（源码级）：`_effective_provider()` 读 `config.provider`，三处会导向 DuckDuckGo——`searxng` 没配 base_url 时回退、需 key 的 provider（brave/tavily/jina…）没 key 时回退、以及配置直接写 `duckduckgo`；`SEARCH_PROVIDER_OPTIONS` 把 `duckduckgo` 列为 `credential=none`（无 key 即可用），`WebSearchConfig.provider` 默认也是 `duckduckgo`。此外有十余处 `_search_<provider>` 在自身失败时 `return await self._search_duckduckgo(...)`（DDG 是**统一兜底**）。`_search_duckduckgo()` 内部 `from ddgs import DDGS`、ddgs 又依赖 primp（Rust HTTP 客户端）。

**连锁关系**：移除 primp（省体积）→ ddgs 搜索抛 `ModuleNotFoundError` → 但因为 web.py 顶层 `from ddgs.exceptions import DDGSException` 是硬 import，**不能连 ddgs 包一起排除**（否则整个应用启动崩溃）；更隐蔽的是，即便应用能启动，`_effective_provider()` 仍把 duckduckgo 当默认/兜底，用户配置里写着 `provider: duckduckgo` 时每次搜索都会走到失效的 DDG 分支。

**正确做法**（构建期 patch 上游源码，不动仓库快照）：三处一起改——① `WebSearchConfig.provider` 默认值改成一个无需 key 且国内可达的 provider（如 keenable 的 `/public` 端点）；② `_effective_provider()` 的所有 duckduckgo 返回/回退值改成新 provider，并加一条"配置显式写 duckduckgo 时规范化为新 provider"（因为 `_refresh_config()` 会用用户配置覆盖默认值）；③ 十余处 fallback 调用同步改。改后必须**实测搜索工具真实调用**（不是只看应用启动）——构造 `WebSearchTool(config=WebSearchConfig(provider='duckduckgo'))` 调 `execute()`，确认 `_effective_provider()` 返回新 provider 且返回结果，才算闭环。只验"应用能启动 + WebUI 200"会漏掉这类运行期才触发的 provider 分支。

**案例视角**：Finclaw 用旧版 `web.py`、provider 选择链更简单（无 keenable/anysearch 这些新 provider），它依赖领域工具而非 web_search 兜底，裁剪影响小；Nanopilot 是外部客户端、根本不跑服务端 web_search；ScholarPilot 在 vendor 里自建科研搜索 API、绕开这条 provider 链；QuantNodes 走库级消费、web_search 用 nanobot 默认 provider——所以"裁 provider 要同步改默认值+fallback"这条经验主要作用于**直接打包官方 nanobot 且裁剪依赖**的场景。

**官方配置参考** [configure-web-search.md](../../../docs/guides/configure-web-search.md) 只讲"怎么配 provider/API key"，不涉及裁剪依赖的连锁影响——这是打包裁剪场景的增量知识。

## 源码核对基准

`agent/tools/*.py`；`test-suite/tests/test_tool_contextvars.py`、`test_file_tool_toggle.py`、`tools/`；随版本变动。

**流程链**：[流程 5 Provider](05-Provider.md) → [流程 6 Tools] → [流程 7 出站](07-MessageBus出站.md)。
