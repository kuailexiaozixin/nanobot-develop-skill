# 流程 3 · AgentLoop：调度层与 7-stage 执行层（源码级主场）

> **流程链位置**：Core Flow 第 3 站，面向通道的一轮（turn）编排者。**本篇是 Loop 的源码级主场**——逐行剖析权威安装源码 `agent/loop.py` 的调度层（`run()`/per-session 队列）与执行层（7-stage 流水线），给真实符号与调用链；以当场源码为准。**边界**：设计动机/心法见[组零 01 Loop 工程](../00-方法论统领/01-Loop工程与收敛控制.md)，模型侧迭代循环见[流程 4 Runner](04-AgentRunner.md)，静态装配视角见[领域 2 轮次编排](../02-代码领域/02-轮次编排.md)。上游＝[流程 2 入站](02-MessageBus入站.md)。

## 一、AgentLoop 到底负责什么（边界先行）

源码类注释（`loop.py`）写得很克制——"receives / builds / calls / executes / sends"，但真正的职责边界在 [navigation.md](../../../development-guide/navigation.md) 的 Turn scheduling 与 Model iterations 两行与代码里更精确：

- **AgentLoop `own` 面向通道的一轮**：会话/工作区选择、上下文装配、hook/进度/通道元数据接线、outbound 投递；
- **AgentRunner `own` 面向模型的循环**（[流程 4](04-AgentRunner.md)）：provider 调用、流式、工具执行、迭代控制。

这条分工是排障第一刀：channel 路由、session key、workspace、outbound → `loop.py`；provider/工具/流式/迭代上限 → `runner.py`。

## 二、两层循环：调度层 vs 执行层

理解 Loop Engineering 的关键，是先分清 loop.py 里其实有**两个不同层次的循环**：

| 层 | 循环体 | 职责 | 关键方法 |
|---|---|---|---|
| **调度层** | `run()` 常驻循环（`loop.py`） | 从 bus 取消息、分派到 per-session 队列、响应 `/stop` | `run` / `_dispatch_inbound` / `_run_session_queue` |
| **执行层** | 一轮内的 7-stage 流水线 | 把单条消息加工成一次完整 agent 回合 | `_process_message`（`loop.py`） |

很多"loop 卡住/并发异常"的问题，根源是把这两层混为一谈。

## 三、调度层：常驻循环与 per-session 队列

### 3.1 `run()` 常驻取消息（loop.py）

```python
while self._running:
  try:
    async with asyncio.timeout(1.0):
      msg = await self.bus.consume_inbound()
  except asyncio.TimeoutError:
    if self._idle_compact_check_due(time.monotonic()):
      self.schedule_background(self._check_expired_sessions_if_due())
    continue
  with self.bus.admission.activity():
    await self._dispatch_inbound(msg)
```

三个设计细节：
1. **取消息与准入在同一 task**：注释明确——若用 `wait_for` 会在另一个 task 里 dequeue，留下"假空闲交接窗口"。
2. **1 秒 timeout 不是轮询空转**，而是给 `/stop` 取消与 idle compact 检查让出时机；超时即检查过期会话/压缩是否到期。
3. **CancelledError 分类处理**：区分"真任务取消"（`task_is_cancelling()` 或已停）与集成层泄漏的 CancelledError，后者只告警不退出——防止第三方把循环误停。

### 3.2 `_dispatch_inbound()` 分流（loop.py）

消息按优先级分三条路：
- **discard 控制消息** → `discard_session(key)`；
- **priority 命令**（如 `/stop`）→ `_dispatch_command_inline`，绕过队列立即处理——这是 `/stop` 能打断长回合的原因；
- **普通消息** → `_enqueue_session_message(msg)` 进入 per-session 队列。

### 3.3 per-session 队列：同话串行、异话并行

这是最核心的并发模型。`SessionInboxes`（`session_inbox.py`）维护 `dict[session_key, SessionInbox]`，每个 `SessionInbox` 是一个 `asyncio.Queue[InboundMessage]`：

```python
# session_inbox.py — SessionInboxes._put
if (inbox := self.get(key)) is None:
  inbox = self._active[key] = SessionInbox()
  inbox.put_nowait(message)
  self._start_worker(key, inbox)  # 首次消息才起 worker
else:
  inbox.put_nowait(message)     # 后续消息只入队
```

机制推演：
- **同一 session 的消息串行**：一个 session 只有一个 worker（`_run_session_queue`），FIFO 消费（`next_turn()`），杜绝并发写同一会话历史；
- **不同 session 并行**：每个 session 一个 worker task，由 `_track_active_task` 管理；
- **deferred 队列**：`SessionInbox` 除主 FIFO 外还有 `_deferred` deque（`defer()`/`next_turn()`），用于"idle-only"轮次（如 automation），主队列空了才消费；
- **准入串行化**：`enqueue()` 用 `_admission_lock(key)` 保证"检查-准备-入队"原子，且 `close_admission()` 时拒绝新工作。

### 3.4 `_run_session_queue()`：单 worker 的生命周期（loop.py）

```python
while self._pending_queues.get(session_key) is pending:
  item = pending.next_turn()
  if item is None: break
  try:
    await self._dispatch_one(item, pending)
  except Exception:
    logger.error("Session worker failed one message; continuing FIFO")
```

**一条消息失败不影响后续消息**（继续 FIFO）——这是 Resilience 设计。worker 被取消时 `_cancel_pending_messages()` drains 剩余消息并补全 automation/subagent 回调，避免悬空。

## 四、执行层：一轮的 7-stage 流水线

`_process_message()`（`loop.py`）把一条消息编排成有序 stage，每个 stage 用 `_run_turn_stage()` 包裹（计时 + 结构化日志 `event="turn_stage"` / stage / outcome / duration_ms）：

```text
restore → compact → command → [resolve scope] → build → run → save → respond
```

### Stage 1 · restore（`_restore_turn`, loop.py）

- 用户消息带媒体时，`reference_non_image_attachments()` 把非图片附件转成引用、图片留在 `msg.media`；
- 取 session：`require_existing_session` 或指定了 `session_generation` 时 `read_replay`（必须存在且 generation 匹配），否则 `get_replay`；
- `delivery.bind_session_generation()` 绑定代次，后续投递都校验这一代。

### Stage 2 · compact（`_compact_session`, loop.py）

检查是否需要压缩会话历史（由 runner 的 compaction 状态驱动），为 build 阶段准备精简 transcript。

### Stage 3 · command（`_dispatch_command`, loop.py）

斜杠命令在此拦截；返回 `True` 表示已处理（如 `/model`、`/stop`），直接记录 `outcome="command"` 并 return——**命令不走 LLM**。这里只看到"拦截"这个动作；命令本身怎么被识别、核心命令怎么注册、消息怎么被改写，见[流程 11 命令路由与斜杠指令](11-命令路由与斜杠指令.md)。`/goal` 改写后的持续目标怎么跨轮推进，见[流程 12 持续目标与 Goal 运行时](12-持续目标与Goal运行时.md)。

### Stage 4 · resolve scope（`workspace_scopes.for_turn`）

解析有效工作区范围（agent workspace vs project workspace，见[领域 4](../02-代码领域/04-上下文构建.md)），随后 `with self.context.prompt_scope(scope.project_path)` 在该范围内 build/run。

### Stage 5 · build（`_build_turn`, loop.py）

这是"装配上下文"的核心，逐行看它做什么：
- **确定 runtime**：没传就用 `runtime_for_session(session)`（含 session 级模型预设/覆盖），`on_runtime_admitted` 回调通知上层；
- **取历史**：`session.get_turn_history(extend_to_user=False, positions=...)` 拿本轮历史与位置；
- **provider state 续接**：若 `stored_state` 可被当前 provider/model 续接（`can_resume_conversation_state`），把当前消息包装成 pending message 并入 state——这是 native 续接路径；否则清空 `session.provider_state` 回退到文本 transcript；
- **runtime context blocks**：用户轮才解析（技能 `$skill`、iteration-limit 提示、工具提供的运行时上下文等，见[流程 8](08-State.md)）；
- **用户消息提前落库**：`_persist_user_message_early()`——"先落输入再调模型"，崩溃恢复时输入不丢。

### Stage 6 · run（`_run_turn` → `_run_agent_loop`, loop.py / 1090）

`_run_turn_stage(ctx, "run", self._run_turn)` 外层有关键异常兜底：

```python
try:
  await self._run_turn_stage(ctx, "run", self._run_turn)
except (ArchiveError, ContextWindowExceededError):
  # 上下文被拒：固化已产生的 durable progress，保留检查点供恢复
  ...
  raise
```

`_run_turn` 调用 `_run_agent_loop`，后者是**依赖注入的集大成者**（`loop.py`）：
- 用 `ExitStack` 管理一组 contextvars 的绑定与复位：`bind_file_states`（每 session 一份文件读写追踪）、`bind_request_context`、`bind_workspace_scope`、`prompt_scope`；
- 构造 `PendingInputs`（把 mid-turn 注入、follow-up、subagent 待处理输入统一喂给 runner 的 `injection_callback`）；
- `build_agent_turn_hook(AgentTurnHookSpec(...))` 组装 hook 链（见第六节）；
- 提交一个 `AgentRunSpec` 给 `self.runner.run(...)`——把是否流式、工具集、hook、checkpoint 回调、compaction 回调、注入回调、provider state、事件 sink 全部注入。

**Loop 不自己调模型**，它把一切交给 Runner，只在结果回来后处理 stop_reason、补发 stream（max_iterations 时把最终内容推过 stream，避免飞书卡片空白）。

### Stage 7 · save（`_persist_turn`, loop.py）

- 计算 `turn_latency_ms`、记录 usage/failure；
- `save_skip_for_turn()` 决定跳过几条消息（避免用户消息重复落库——`input_persisted_early` 时少存一条）；
- `shield_and_drain(asyncio.to_thread(self._save_turn, ...))`——**屏蔽取消**（`shield`）+ 线程池落库，保证取消时 durable 进度仍写入；
- 若 provider compaction 生效，清空不可移植的 `provider_state`；
- `finish_turn(session)` 提交代次，发布 `session_turn_persisted` 事件。

### Stage 8 · respond（`_prepare_outbound`, loop.py）

- `delivery.record_stop_reason()` 归类失败；`suppress_response`（工具已通过 message 工具发过）或 subagent 通道 → 不再回；
- `_prepare_outbound`（`agent/loop.py`）委派 `agent/turn_delivery.py` 的 `failure_response`/`background_response`/`user_response` 按 failure/SYSTEM/USER 构造 `OutboundMessage`，流式回复附 `StreamedResponseEvent`、并写入 `latency_ms`。

## 五、并发、取消与恢复：Loop Engineering 的硬核

### 5.0 工具并发契约与用户插话排队

两个容易忽略、但对"循环正确性"至关重要的细节：

**只读并发、写串行**。一轮里模型可能同时发出多个 tool call，`agent/tools/execution.py` 的批处理函数按 `concurrency_safe` 分批：标记为并发安全的工具（本质是无副作用的只读工具，`base.py` 里 `concurrency_safe = read_only and not exclusive`）连续聚成一批并行执行，其余工具各自成批串行（`execution.py` 的 `_partition_tool_batches`）——遇到一个非安全工具就切断当前批、它独占一批。这样只读的 `read_file`/`web_search` 能提速，而 `edit_file`/`exec` 不会并发写坏状态。这是"能力标记驱动调度"的最小实现（契约见[流程 6 Tools](06-Tools.md)、[拓展 3 Tool](../03-扩展类型/03-Tool.md)）。

**用户插话排队并入后续轮**。`runner.py` 的 `drain_inputs()`在每次模型调用前排空注入消息（运行中用户新发的消息、子代理回填、后续请求），`admit_inputs()` 把它们并进上下文；日志里以 `[content hidden]` 脱敏预览。对应 `SessionInbox` 的 deferred/idle-only 轮次（第三节）——运行中的插话不打断当前模型调用，而是排队到下一个边界注入，与主流 coding agent "steering messages 先排队、并入后续调用"的做法一致（[流程 2 入站](02-MessageBus入站.md)）。

### 5.1 三层锁

| 锁 | 粒度 | 作用 |
|---|---|---|
| `_session_locks`（WeakValueDictionary） | session | 串行化同一 session 的执行（`_dispatch_one` 里 `async with lock`） |
| `_concurrency_gate`（Semaphore） | 全局 | `NANOBOT_MAX_CONCURRENT_REQUESTS` 限制并发回合数（0=不限） |
| `_close_lock` | 全局 | 关停时序串行化 |

### 5.2 取消语义：区分"用户 stop"与"网关关停"

`_dispatch_one`（`loop.py`）的 CancelledError 分支是全文最精细的一段：

- **用户 `/stop`**：`_pending_queues.is_discarding(key)` 为真 → 走"固化部分输出"路径——`restore_runtime_checkpoint(session)` + `finish_turn()`，让下一轮能看到已完成的 tool result；
- **网关关停**：`_preserve_inflight_turns_on_shutdown` 为真 → 直接抛出、**保留检查点原样**，供 `RecoveryCoordinator` 提供显式 Continue。

`_request_worker_cancellation()`（`loop.py`）只 cancel "未 done 且未 cancelling" 的任务——正在取消的任务拥有自己的清理权，第二次 cancel 会打断清理。

### 5.3 迭代上限的跨轮提示（`session/turn_continuation.py`）

Runner 因工具迭代上限停下后，`record_iteration_limit(metadata, "max_iterations")` 在 session metadata 打标；下一普通 turn 由 `iteration_limit_context()` 注入一条 runtime context：

> "上一轮在工具迭代上限处停止；遵循当前请求，仅在用户要求时续做未完成工作；已完成的工具调用与结果仍在历史中，不要盲目重复。"

这条提示写进模型历史保证重放稳定，但对显示历史隐藏（`HIDDEN_HISTORY_META`）——`save_skip_for_turn()` 据此调整落库偏移。测试落点 `test_loop_iteration_limit.py`。

## 六、Hook 生命周期：横切一切的观测面

`AgentHook`（`hook.py`）定义了一整条生命周期回调，由 `CompositeHook`（`hook.py`）扇出到多个 hook：

- **run 级**：`before_run` / `after_run` / `on_error` / `on_finally`（`on_finally` 无论成败都执行、且自身异常被隔离）；
- **迭代级**：`before_model_request` / `before_iteration` / `after_iteration`；
- **流式**：`on_stream` / `on_stream_end(resuming=)` / `emit_reasoning` / `emit_reasoning_end`；
- **工具级**：`before_execute_tools` / `before_execute_tool` / `after_execute_tool` / `on_execute_tool_error` / `on_provider_tool_event`；
- **内容**：`finalize_content()` 让 hook 在落库前改写最终内容。

`_run_context_snapshot()` 用 `asyncio.to_thread(deepcopy, messages)` 给 hook 一份隔离快照——hook 看到的是当轮消息，不污染主 transcript。测试落点 `test_hook_composite.py`、`test_runner_hooks.py`。

## 七、用六要素审视 AgentLoop

把一轮执行拆开看，AgentLoop + Runner 恰好覆盖了一个自主循环的六个要素——这是核对"Loop 该有哪些部件"的实用清单，也解释了各机制为什么要存在：

| 要素 | nanobot 的落点 | 源码 |
|---|---|---|
| **目标** | 用户消息 + `GoalExecutionScope` 的完成条件 | `goal/runtime.py` |
| **验收/停止** | `stop_reason` 判定（`completed`/`max_iterations`/`error`…） | `runner.py` |
| **权限** | workspace scope（`workspace_scopes.for_turn`）、tool 能力标记 | Stage 4 / `tools/base.py` |
| **预算** | `spec.max_iterations`、`context_window_tokens`、tool-result 截断 | `runner.py` |
| **进度** | `Session` 双历史 + checkpoint、`last_consolidated` | `session/manager.py`、`turn_continuation.py` |
| **推进方式** | `followup_requested` / `_continuation_prompt` / `CronService` 心跳 | `runner.py`、[流程 9](09-子代理与自动化.md) |

**关键推论**：六要素里"进度"必须外置——`Session`/checkpoint 把状态写在工作区和 sqlite，而不是指望模型记住，这正是[流程 8](08-State.md)与[领域 14](../02-代码领域/14-会话恢复与长时运行.md)讲的"状态外置"；没有外置进度，续跑、取消恢复、跨会话目标都无从谈起。

## 八、Finclaw 如何在它那一版 Loop 上做修改

Finclaw 的 `finclaw/agent/loop.py`对应的是 fork 时点的旧版 `nanobot/agent/loop.py`。把 Finclaw 源码反向归一（`finclaw→nanobot`）后逐行 diff，改动只落在**五处**，Loop 的引擎本体一行没动。这是"源码 fork 做领域适配"最干净的示范：找到现成的缝，把领域能力插进去，其余原样保留。逐处如下。

### 改动 1 · import 段：引入金融工具类

在原有工具导入旁增加七个 `from ... import`，把领域工具类型带进作用域：

```python
from finclaw.agent.tools.financials import (
  BalanceSheetTool, CashflowTool, FundamentalsTool,
  IncomeStatementTool, InsiderTransactionsTool,
)
from finclaw.agent.tools.indicators import TechnicalIndicatorsTool
from finclaw.agent.tools.news import MarketNewsTool, StockNewsTool
from finclaw.agent.tools.screener import RelatedTickersTool, SectorPerformanceTool
from finclaw.agent.tools.stock import StockHistoryTool, StockQuoteTool
from finclaw.agent.tools.documents import DocumentsTool
from finclaw.agent.tools.watchlist import WatchlistTool
```

### 改动 2 · 构造函数：新增四个领域密钥入参

在 `AgentLoop.__init__` 的参数表末尾追加：

```python
fred_api_key: str | None = None,     # FRED 宏观数据
reddit_config: dict | None = None,    # 社交情绪
alpaca_api_key: str | None = None,    # 美股行情
alpaca_secret_key: str | None = None,
```

函数体里对应存为实例字段：

```python
self._fred_api_key = fred_api_key
self._reddit_config = reddit_config or {}
self._alpaca_api_key = alpaca_api_key
self._alpaca_secret_key = alpaca_secret_key
```

密钥从 CLI `onboard` 向导写入配置，再由调用方构造 Loop 时传入——**凭据不硬编码在工具里**，而是沿构造链注入。

### 改动 3 · `_register_default_tools()`：注入领域工具（改动重心）

这是全部修改的重心。原方法先注册通用工具（文件/shell/web/message/spawn/cron），Finclaw 在其后追加两段领域工具，用两种注册策略：

**A. 无条件注册**——依赖轻量、核心行情能力，构造即注册：

```python
# Financial tools
self.tools.register(StockQuoteTool())      # 报价
self.tools.register(StockHistoryTool())
self.tools.register(FundamentalsTool())     # 基本面五项
self.tools.register(BalanceSheetTool())
self.tools.register(CashflowTool())
self.tools.register(IncomeStatementTool())
self.tools.register(InsiderTransactionsTool())
self.tools.register(TechnicalIndicatorsTool()) # 技术指标
self.tools.register(StockNewsTool())
self.tools.register(MarketNewsTool())
self.tools.register(SectorPerformanceTool())
self.tools.register(RelatedTickersTool())
self.tools.register(WatchlistTool(workspace=self.workspace))
self.tools.register(DocumentsTool(workspace=self.workspace))
```

注意 `WatchlistTool` / `DocumentsTool` 传入 `workspace=self.workspace`——工具把领域状态（`WATCHLIST.md`、研究文档）落进工作区文件，而不是内存里，这是跨会话持久化的关键。

**B. try/except 降级注册**——重依赖或可选数据源，缺依赖就静默跳过，保证少装一个库 agent 仍能启动：

```python
try:
  from finclaw.agent.tools.macro import MacroMonitorTool
  self.tools.register(MacroMonitorTool(
    workspace=self.workspace, fred_api_key=self._fred_api_key,
  ))
except ImportError:
  pass
```

按同样模式注册：`SentimentTool`(FinBERT)、`SECFilingsTool`、`PortfolioTool`、`MemoryQueryTool`、`SocialSentimentTool`(注入 reddit 配置)、`InstitutionalHoldingsTool`(13F)、`OptionsFlowTool`、`EarningsCalendarTool`、`CryptoTool`、`ChileanMarketTool`、`ReportTool`、`AlpacaMarketDataTool`(注入 alpaca 密钥)、`StooqHistoryTool`、`InvestinyGlobalTool`。

**适配要点**：领域能力以"工具"为单位注入，不改写循环本身；核心工具无条件注册、重依赖工具降级注册——这是 fork 式二开把通用骨架变成领域 agent 最省事也最安全的切口。

### 改动 4 · `_save_turn()`：runtime-context 从"文本前缀"改为"元数据挂载"

安装版 `1cf27f6` 已把 runtime context 从 `ContextBuilder` 的文本前缀迁到独立模块 `runtime_context.py`：`append_runtime_context()` 把 blocks 追加进模型历史，并在消息 metadata 中写入 `RUNTIME_CONTEXT_MESSAGE_META`；`detach_runtime_context()` / `reattach_runtime_context()` 在显示历史与回放之间剥离/恢复，`RUNTIME_CONTEXT_TAG` / `RUNTIME_CONTEXT_END` 仅作包裹标记，**不再以 `ContextBuilder._RUNTIME_CONTEXT_TAG` 字符串前缀判定**。因此旧 fork 里"检测前缀并整条跳过"的写法已不对应当前基线；按现行语义，落库过滤应基于 `RUNTIME_CONTEXT_MESSAGE_META` 元数据（或调用 `detach_runtime_context()` 剥离后保留用户原文），多模态消息仍把 `data:image/` 图片占位为 `[image]`：

```python
# 现行基线：runtime context 由 metadata 标记，不再以文本前缀判定
if message.get("metadata", {}).get(RUNTIME_CONTEXT_MESSAGE_META) is not None:
  continue    # 整条不落库（或用 detach_runtime_context() 剥离后保留用户原文）
if isinstance(content, list):
  entry["content"] = [
    {"type": "text", "text": "[image]"} if (
      c.get("type") == "image_url"
      and c.get("image_url", {}).get("url", "").startswith("data:image/")
    ) else c for c in content
  ]
```

效果：带 runtime 上下文的消息不污染 transcript，且用户原文与 runtime 元数据解耦、重放稳定（见[流程 8 状态](08-State.md)与 `runtime_context.py`）。

### 改动 5 · 两处无语义改动

`_connect_mcp()` 的 `except (RuntimeError, BaseExceptionGroup)` 后加 `# noqa: F821` 压掉静态检查告警；`/help` 返回串里的品牌自称由 `nanobot` 换成 `Finclaw`。均与 Loop 逻辑无关。

### 关键结论：引擎本体零改动

`run()`（消费消息 + `/stop` 分派）、`_handle_stop()`、`_dispatch()`（全局 `_processing_lock` 串行）、`_process_message()`（系统消息/斜杠命令/记忆整合/建上下文/回包）、`_run_agent_loop()`（agent 迭代循环）、`_consolidate_memory()`、`process_direct()`——**这些方法逐字未动**。Finclaw 的全部适配集中在"构造函数注入密钥 + 工具注册缝插领域工具"，加上一处 runtime-context 落库简化。这正是 fork 式二开可控的根本：不改引擎，只换工具箱与配置。

## 源码核对基准

- 权威源码：技能第 0 步定位到的权威安装源码，`agent/loop.py`、`agent/session_inbox.py`、`agent/hook.py`、`session/turn_continuation.py`、`agent/runner.py`。
- 交叉验证：`test-suite/tests/agent/` 下 `test_loop_*.py`、`test_hook_composite.py`、`test_runner_hooks.py` 等。
- 以当场源码为准，正文不写死易变读数。

**流程链**：[流程 2 入站](02-MessageBus入站.md) → [流程 3 AgentLoop] → [流程 4 Runner](04-AgentRunner.md)。
