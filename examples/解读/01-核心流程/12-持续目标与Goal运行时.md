# 持续目标与 Goal 运行时：把一次请求变成跨轮次的工程

> **流程链位置**：Core Flow 的"长任务分支"。普通轮次是**一问一答**，Goal 是 nanobot 里唯一被官方支持的**跨轮次持续推进**的机制——用户在某个通道上打一条 `/goal`，目标落进会话元数据，之后无论压缩、重试、续跑还是重连，这条目标都会被重新捞出来继续做。**源码级**——依据权威安装源码 `goal/assembly.py`、`goal/command.py`、`goal/tools.py`、`goal/runtime.py`、`session/goal_state.py`、`agent/goal_permission.py`、`templates/agent/goal_runtime.md`。上游＝[流程 11 命令路由与斜杠指令](11-命令路由与斜杠指令.md)，下游＝[流程 4 AgentRunner](04-AgentRunner.md) 的 while 循环与[领域 4 上下文构建](../02-代码领域/04-上下文构建.md) 的 Runtime Context 段。方法论落点＝[组零 02 约束治理与安全边界](../00-方法论统领/02-约束治理与安全边界.md)的 Fail-Closed 与[组零 03 上下文与记忆工程](../00-方法论统领/03-上下文与记忆工程.md)的"目标要能在压缩后重放"。返回[总索引](../README.md)。

## 一、为什么普通轮次撑不住一个长任务

先看默认行为。一条用户消息进 Loop，模型调工具、给答案、这轮结束。`max_tool_iterations`（默认 200，`config/schema.py:195-213`）是**预算上限**，不是持续机制：预算耗尽就 `stop_reason="max_iterations"`，任务悬在半空。

长任务真正难的地方有三层：

1. **状态会丢**。上下文一压缩，前面的规划、已改的文件、待办清单都可能不在了。
2. **用户不一定会回来催**。理想行为是 agent 自己接着干，而不是等下一条"继续"。
3. **不能让模型自己决定"什么算完成"**。如果目标由模型自行解释，它随时可以宣布"差不多了"。

nanobot 的解法很克制：**目标不交给模型解释，交给用户声明；目标不放在上下文里，放在会话元数据里；续跑不由模型发起，由运行时判定。**

于是 Goal 的形态是三层：

| 层 | 载体 | 谁写 | 谁读 |
|---|---|---|---|
| **声明层** | 用户消息里的 `/goal <任务>` | 用户（经命令路由） | `cmd_goal` 改写成消息 |
| **状态层** | 会话元数据 `goal_state` | `create_goal` / `update_goal` 工具 | 上下文装配、续跑判定、WebUI |
| **指令层** | `templates/agent/goal_runtime.md` | 模板（静态） | 每轮 Runtime Context 注入 |

三层缺一不可：没有声明层就没有授权来源；没有状态层就没有跨轮次记忆；没有指令层模型就不知道这条目标该怎么对待。

## 二、装配：install_goal 在应用入口做的四件事

`goal/assembly.py:18` 的 `install_goal(sessions, bus, tools, commands) -> GoalExecutionPolicy` 是 Goal 功能的唯一装配点。它被作为 `builtin_assembly` 注入到三处应用入口：`nanobot.py:150-157`（SDK 门面）、`cli/agent.py:269-280`（CLI）、`cli/gateway_runtime.py:622-638`（网关）。**Goal 不是散落在各处的硬编码，而是一个可替换的装配件。**

它做四件事：

```python
def install_goal(
    sessions: SessionManager, bus: MessageBus, tools: ToolRegistry, commands: CommandRouter,
) -> GoalExecutionPolicy:
    register_goal_command(commands)
    sessions.exclude_generation_metadata(GOAL_GENERATION_VOLATILE_KEYS)
    for tool in (CreateGoalTool.bind(sessions, bus), UpdateGoalTool.bind(sessions, bus)):
        if not tools.has(tool.name):
            tools.register(tool)
    return GoalExecutionPolicy(sessions.state)
```

**其一，注册命令。** `register_goal_command(commands)` 把 `/goal` 与 `/cancel_goal` 挂进路由（详见第四节）。

**其二，把 Goal 状态排除在 generation 变更之外。** `sessions.exclude_generation_metadata(...)`（`session/manager.py:524`，注释"Register feature metadata that cannot cross a fork or reset"）登记的键集是 `GOAL_GENERATION_VOLATILE_KEYS`（`goal/runtime.py:17`）：

```python
GOAL_GENERATION_VOLATILE_KEYS = frozenset({
    GOAL_STATE_KEY, "_sustained_goal_continuation_rounds",
})
```

这一行是**稳定性关键**：会话的 generation 会因为分支、重置、并发写而变化，而"目标状态变了"不该导致正在跑的轮次作废。把 `goal_state` 标记为 generation 排除项，意味着**写目标不会打断自己的执行**——否则 `create_goal` 一落盘，正在进行的这轮就可能因代际漂移而失效。

**其三，注册两个工具，且不覆盖同名工具。** `if not tools.has(tool.name)` 这个判断让外部插件可以先注册同名工具并接管行为——这是 nanobot 的一贯扩展姿态（见[组三 03 Tool](../03-扩展类型/03-Tool.md)）。

**其四，交还一个执行策略。** 返回的 `GoalExecutionPolicy(sessions.state)` 被 Loop 存进 `self.execution_policy`（`agent/loop.py:391`），随后每一轮都用它开一个作用域。

## 三、状态层：goal_state 的字段与生命周期

`session/goal_state.py` 是这个特性的"数据字典"，全部读函数都是**防御式**的——外部写进来的 metadata 可能不是 dict，可能缺字段，可能超长。

| 符号 | 位置 | 作用 |
|---|---|---|
| `GOAL_STATE_KEY = "goal_state"` | `:7` | 元数据里的键名 |
| `GOAL_COMMAND = "/goal"` | `:8` | 命令字面量 |
| `MAX_GOAL_OBJECTIVE_CHARS = 4000` | `:9` | 目标正文长度上限 |
| `read_goal_state(metadata)` | `:12` | 读出 dict；非 dict 一律返回 `None` |
| `sustained_goal_active(metadata)` | `:17` | 仅 `status == "active"` 为真 |
| `explicit_goal_requested(metadata)` | `:23` | 两条路任一命中即真：`goal_requested is True`，或 `original_command == "/goal"` |
| `goal_state_runtime_lines(metadata)` | `:32` | 把目标渲染成注入上下文的文本行 |

### 状态机

```
        create_goal                update_goal(replace)
   (需用户授权)                          (需用户授权)
        │                                    │
        ▼                                    ▼
  ┌──────────┐   update_goal(complete)  ┌───────────┐
  │  active  │ ───────────────────────► │ completed │
  └────┬─────┘                          └───────────┘
       │ update_goal(block)
       ▼
  ┌──────────┐   /cancel_goal
  │ blocked  │ ───────────────────────► ┌───────────┐
  └──────────┘                          │ cancelled │
                                        └───────────┘
```

四个终态各自落库时写入的字段并不相同，这是有意的：

- `create_goal`（`goal/tools.py:223-228`）写 `status="active"` / `objective` / `ui_summary` / `started_at`。
- `update_goal(action="replace")`（`:321-329`）写 `status="active"` / 新 `objective` / `ui_summary` / `started_at` / `replaced_at` / `previous_objective`（旧目标原文）/ `recap`。**旧目标不删**——它留在 `previous_objective` 里，便于事后回看。
- `update_goal(action="complete")`（`:342-343`）额外写 `completed_at`。
- `update_goal(action="block")` 写 `ended_at` 但**不写** `completed_at`——"卡住"和"做完"在数据上必须可区分。
- `/cancel_goal`（`goal/command.py:81-84`）写 `status="cancelled"` / `ended_at` / `recap="Cancelled by user."`。

### 目标文本的截断

`goal_state_runtime_lines`（`session/goal_state.py:32`）只对 `{active, blocked}` 两种状态输出，其余一律返回空列表。目标正文超长时截断并显式标注：

```python
if len(objective) > MAX_GOAL_OBJECTIVE_CHARS:
    objective = objective[:MAX_GOAL_OBJECTIVE_CHARS].rstrip() + "\n… (truncated)"
```

注意截断只发生在**注入上下文时**。落库的目标始终是完整的长文本——被截的只是喂给模型的那一份视图。这是"存储保真、视图有界"的标准做法（对照[领域 5 会话存储与压缩](../02-代码领域/05-会话存储与压缩.md) 的预算治理）。

## 四、命令面：`/goal` 与 `/cancel_goal`

### `/goal`：只做改写，不做执行

`goal/command.py:108` 的注册：

```python
def register_goal_command(router: CommandRouter) -> None:
    """Register goal input and user-only cancellation."""
    router.input_command(GOAL_COMMAND, cmd_goal)
    router.add_spec(GOAL_COMMAND_SPEC, after="/model")
    router.priority("/cancel_goal", cmd_cancel_goal)
    router.exact("/cancel_goal", cmd_cancel_goal)
    router.add_spec(BuiltinCommandSpec.localized("/cancel_goal", "circle-x"), after=GOAL_COMMAND)
```

`input_command`（`command/router.py:104`）是个便利封装：它把 handler 包一层 `CommandInput`，然后**同时**登记 `exact(cmd)` 与 `prefix(f"{cmd} ")`。所以 `/goal` 裸写和 `/goal 干某事` 都会命中。

`add_spec(GOAL_COMMAND_SPEC, after="/model")`（`command/router.py:99`）把 `/goal` 插进帮助列表的 `/model` 之后——注意 `/goal` **不在**核心命令清单里（核心清单见[流程 11 第三节](11-命令路由与斜杠指令.md)），它是作为功能装配件额外挂上去的一条。

命令本体 `cmd_goal`（`goal/command.py:30`）只做三件事：

```python
async def cmd_goal(ctx: CommandInput) -> CommandExpansion | OutboundMessage:
    """Expand an explicit goal command into model-only input."""
    goal = ctx.args.strip()
    def reply(key: str) -> OutboundMessage:
        return command_reply(ctx.msg, GOAL_COMMAND, line(key))

    if not goal:
        return reply("goal.usage")
    if not ctx.is_user_turn:
        return reply("goal.userOnly")

    return CommandExpansion(
        message=replace(
            ctx.msg,
            content=goal,
            metadata={
                **ctx.msg.metadata,
                "original_command": GOAL_COMMAND,
                "original_content": ctx.msg.content,
                "goal_requested": True,
                HIDDEN_HISTORY_META: {"kind": "goal_request"},
            },
        ),
        temporary_session_error=reply("goal.temporary"),
    )
```

四个 metadata 键各司其职：

| 键 | 用途 | 消费点 |
|---|---|---|
| `original_command="/goal"` | 防重入标记 | `explicit_goal_requested`（`session/goal_state.py:29`） |
| `original_content` | 保留原始消息 | 审计与回放 |
| `goal_requested=True` | **本轮由显式目标请求发起** | `agent/goal_permission.py:55` 的授权判定 |
| `HIDDEN_HISTORY_META` | 标记为隐藏历史 | 上下文装配时跳过，`/goal 干某事` 本身不出现在模型可见历史里 |

`temporary_session_error=reply("goal.temporary")` 是预备错误位——当会话存储临时不可用时，命令本身也要有一条可回给用户的失败文案，而不是静默。

注意 `content=goal`：**消息正文被替换成纯目标文本**。模型这一轮看到的不是"/goal 请把 xxx 改好"，而是"请把 xxx 改好"。命令的语义被完全吸收，模型不需要知道有命令这回事。

### `/cancel_goal`：双重登记 + 原子取消

`/cancel_goal` 同时 `priority()` 和 `exact()`。`priority` 让它**能打断进行中的轮次**（锁外分发，见[流程 11 第二节](11-命令路由与斜杠指令.md)），`exact` 让它在空闲时也能命中。

`cmd_cancel_goal`（`goal/command.py:57`）的判定顺序值得逐条看：

1. `not ctx.is_user_turn` → `goal.cancelUserOnly`。**取消权只在用户手里**——模型、定时任务、自动化触发都不能取消目标。
2. `session is None or not session.policy.persist` → `goal.none`。临时会话没有可取消的持久目标。
3. `ctx.msg.session_generation != session.generation` → `goal.changed`。**代际不一致就拒绝**，避免在旧会话视图上取消新目标。
4. 目标不在 `{active, blocked}` → `goal.none`。
5. 若 `status == "active"`，先 `await cmd_stop(ctx)` —— 停掉正在跑的工作，**再**改状态。顺序反了就会出现"状态已取消但工作还在跑"。
6. 然后在 `mutate_metadata(ctx.key, cancel, expected_generation=session.generation)` 里原子地把状态改成 `cancelled`。

整个落库动作裹在 `shield_and_drain(...)`（`utils/cancellation.py`）里——**"取消"这个动作本身不能被外层取消打断**。否则用户点了取消、动作被中途掐断，目标就卡在 `active` 但没人继续做。

异常处理也是分级的：`SessionConflictError` → `goal.changed`（重试或重新读取），`OSError` / `sqlite3.Error` → `goal.saveFailed`（**失败必须让用户看见**，不能假装取消成功）。

成功或未变更分别回 `goal.cancelled` / `goal.none`。整个过程**不经过模型**。

## 五、授权面：谁有资格改目标（本文最要紧的一节）

目标能被模型改写吗？答案分两半：

- **宣告完成或宣告卡住**——模型可以。
- **创建目标、替换目标**——模型不可以，除非用户在**当前这一轮**用 `/goal` 明确发起。

这条边界由 `agent/goal_permission.py` 的 `GoalInputScope` 实现，是全文最典型的 Fail-Closed 设计。

### 默认拒绝

```python
_GOAL_MUTATION_ALLOWED: ContextVar[bool] = ContextVar(
    "nanobot_goal_mutation_allowed",
    default=False,
)
```

`ContextVar` 的默认值是 `False`——**没开窗就是不允许**。`goal_mutation_permission(allowed)`（`:26`）是一个上下文管理器，用 token 在退出时精确复原。

### `GoalInputScope` 的三条纪律

```python
class GoalInputScope(ExitStack):
    """Own goal authorization for fresh inputs consumed during one agent run."""

    def __enter__(self) -> Self:
        super().__enter__()
        self.enter_context(goal_mutation_permission(False))
        return self

    def consume_inputs(self, messages: Iterable[InboundMessage]) -> None:
        """Authorize consumed user requests, never queued or replayed history."""
        if any(self._authorizes(message) for message in messages):
            self.enter_context(goal_mutation_permission(True))
```

**纪律一：进场先压成 False。** 无论外面传了什么，作用域一开始一定是关的。

**纪律二：只认"本轮消费的输入"，不认"排队的输入"和"回放的历史"。** `consume_inputs` 的注释写得很直白——*Authorize consumed user requests, never queued or replayed history*。这是防"历史里一条旧的 `/goal` 消息被当成新授权"的护栏。

**纪律三：五个条件全中才开窗。**

```python
    @staticmethod
    def _authorizes(message: InboundMessage) -> bool:
        if (
            not message.is_user_input
            or message.channel == "system"
            or internal_continuation_inbound(message.metadata)
            or message.metadata.get("goal_requested") is not True
        ):
            return False
        _, automation_metadata = automation_history_overrides(message.metadata)
        return not automation_metadata
```

| 条件 | 挡掉了什么 |
|---|---|
| `message.is_user_input` | 非用户输入（系统事件、工具回灌） |
| `channel != "system"` | 系统通道 |
| `not internal_continuation_inbound(metadata)` | **运行时自己注入的续跑消息**——续跑绝不能自己给自己续授权 |
| `metadata.get("goal_requested") is True` | 不是 `/goal` 触发的轮次 |
| `not automation_metadata` | **定时任务/自动化触发的轮次**（`session/automation_turns.py:26`） |

最后一条尤其关键：自动化任务（cron 触发的心跳、提醒）跑的是机器生成的输入，它不该有能力改写用户的目标。

### 用完即关

`revoke_goal_mutation_permission()`（`:22`）在目标终结时被调用——`update_goal(action="complete"|"block")` 走 `_save_goal_state(..., revoke_permission=True)`（`goal/tools.py:344`），写盘成功后立刻收回权限。

效果是：**一次 `/goal` 授权只服务于创建/替换这一次动作**。目标做完了、卡住了，权限就作废了。想再来一个目标，必须用户再打一次 `/goal`。

## 六、指令层：Runtime Context 注入

目标状态有了，怎么让模型知道？

`CreateGoalTool` 实现了 `runtime_context_provider`（`goal/tools.py:163`），由 `_provide_runtime_context`（`:166`）在每轮上下文装配时被调用：

```python
async def _provide_runtime_context(self, request: RequestContext) -> RuntimeContextBlock | None:
    if not request.session_key or not request.persist_session:
        return None
    payload = await self._sessions.state.read_metadata(request.session_key)
    if payload is None:
        return None
    metadata = payload["metadata"]
    goal_start_requested = explicit_goal_requested(request.metadata)
    goal = read_goal_state(metadata)
    status = goal.get("status") if goal is not None else None
    goal_active = status == "active"
    goal_blocked = status == "blocked"
    if not goal_start_requested and not goal_active and not goal_blocked:
        return None

    guidance = render_template(
        "agent/goal_runtime.md",
        strip=True,
        goal_start_requested=goal_start_requested,
        goal_active=goal_active,
        goal_blocked=goal_blocked,
    )
    state = wrap_runtime_context_lines(goal_state_runtime_lines(metadata))
    content = "\n\n".join(part for part in (guidance, state) if part)
    return RuntimeContextBlock(source="goal", content=content)
```

三个要点：

1. **不无条件注入。** 没有目标、这轮也没请求目标 → 返回 `None`，一个 token 都不占。目标不存在时提示词里不该出现目标章节。
2. **指南与状态分两层。** `guidance` 是静态模板（行为规则），`state` 是动态目标正文。规则稳定、目标可变，分开渲染便于单独演进。
3. **走 Runtime Context 通道。** `wrap_runtime_context_lines`（`runtime_context.py:53`）把目标正文包进既定的上下文标记里，而不是裸贴进 system prompt——这是 nanobot 处理"运行时事实"的统一手法（对照[领域 4 上下文构建](../02-代码领域/04-上下文构建.md)）。

### 模板：目标该怎么写

`templates/agent/goal_runtime.md` 有三个条件分支：`goal_start_requested`（首次登记）、`goal_blocked`（已阻塞）、`goal_active or goal_start_requested`（执行中）。其中"怎么写目标"这一段是整个特性的方法论核心，它给出的六条准则：

1. **State-oriented** —— 写目标状态和验收标准，不写脆弱的步骤序列。
2. **Self-contained** —— 路径、仓库、分支、版本、数量、产物这些承重约束要写进去，**不能依赖"如上所述"**。
3. **Safe under repetition** —— 用"确保""直到""先检查再写""upsert"这类幂等语义，重放不会造成重复的破坏性副作用。
4. **Bounded** —— 说清什么在范围内、什么不在，防止恢复后跑偏。
5. **Explicit about done-ness** —— 指明完成证据：测试通过、产物存在、清单核对。
6. **Independent of `ui_summary`** —— `ui_summary` 只是列表里的一行标签，**承重需求不能放在它里面**。

为什么这么严？因为模板开头就点明了前提：*"The objective may be replayed after compaction, retries, or resumption."* 目标会被压缩后重放、被重试重放、被续跑重放。**一条依赖上下文顺序的目标，重放一次就废了。**

模板里另两句是硬约束：

- *"Only the user can cancel it, using `/cancel_goal` or the WebUI's Cancel goal button. Do not resume it without the user's request."* —— 取消权在用户；阻塞态**不自动续跑**。
- *"If a goal is already active, do not stack another one; replace it only when the requested outcome actually changes."* —— 不许叠目标。

## 七、续跑：目标怎么在轮次边界活下来

指令层让模型知道目标，续跑机制让轮次**停不下来**。

### 续跑提示的生成

`GoalExecutionScope.continuation_prompt()`（`goal/runtime.py:33`）：

```python
async def continuation_prompt(self) -> str | None:
    key = self._session_key
    current = await self._state.read_header(key) if key and self._persistent else None
    if current is None or current.generation != self._generation:
        return None
    if not sustained_goal_active(current.metadata):
        return None
    lines = "\n".join(goal_state_runtime_lines(current.metadata))
    return (
        f"You have an active sustained goal:\n\n{lines}\n\n"
        "Please continue working toward the objective using your tools, or call update_goal "
        "with action='complete' if the work is truly finished. "
        "If required conditions are unavailable, use action='block' with an honest recap."
    )
```

**三个门禁，缺一不可：**

| 门禁 | 拦掉的情况 |
|---|---|
| `key and self._persistent` | 临时会话（ephemeral）不续跑 |
| `current.generation == self._generation` | **不跨代续跑**——会话已经分支/重置过，续的是哪一代必须对得上 |
| `sustained_goal_active(current.metadata)` | `blocked` 与 `cancelled` 都不续跑 |

第三条与模板里的 *"Do not resume it without the user's request"* 呼应：阻塞的目标会**停下等用户**，而不是自己空转。

### Runner 侧的接法

`agent/execution_policy.py:16` 定义了协议：

```python
class ExecutionScope(Protocol):
    def consume_inputs(self, messages: Iterable[InboundMessage]) -> None: ...
    async def continuation_prompt(self) -> str | None: ...

class ExecutionPolicy(Protocol):
    def scope(
        self, session_key: str | None, generation: str | None, *, persistent: bool,
    ) -> AbstractContextManager[ExecutionScope]: ...
```

`GoalExecutionScope` 就是这个协议的实现。Loop 侧的三处接线在 `agent/loop.py`：

| 位置 | 动作 |
|---|---|
| `:1196-1202` | 用 `execution_policy.scope(active_session_key, session.generation, persistent=request_ctx.persist_session)` 开作用域 |
| `:1204` | `execution_scope.consume_inputs((initial_message,))` —— 消费本轮真实输入，开授权窗 |
| `:1212` | 把 `consume_inputs` 挂给 `PendingInputs`，让**轮中注入**的输入也走同一套授权判定 |
| `:1280-1282` | 把 `continuation_prompt` 挂成 `AgentRunSpec.continuation_callback` |

Runner 侧（`agent/runner.py`）真正改变控制流的是 while 条件（`:614-618`）：

```python
while (
    iteration + 1 < spec.max_iterations
    or followup_requested
    or await self._continuation_prompt(spec) is not None
):
```

**只要有活跃目标，即使迭代预算耗尽，循环也不退出。** 这是"持续目标"与"迭代上限"的分界线：上限是防跑飞的保险丝，目标是把保险丝顶开。

而在最终响应之后还有一次补捞（`agent/runner.py:955-968`）：

```python
ordinary_budget_remaining = iteration + 1 < spec.max_iterations
continuation_prompt = None
if normal_response and not ordinary_budget_remaining:
    continuation_prompt = await self._continuation_prompt(spec)
can_make_followup_request = ordinary_budget_remaining or continuation_prompt is not None
should_continue = can_make_followup_request and await drain_inputs("after final response")
if not should_continue and normal_response:
    if ordinary_budget_remaining:
        continuation_prompt = await self._continuation_prompt(spec)
    if continuation_prompt is not None:
        admit_inputs([_internal_continuation(continuation_prompt)])
        should_continue = True
        logger.info("Injected caller-requested continuation after final response")
```

注意优先级：**真实用户的 follow-up 优先于目标续跑**。`drain_inputs` 先试，失败才轮到 `continuation_prompt`。用户在跟目标赛跑时，人优先。

`_internal_continuation(...)`（`agent/runner.py:70`，注入的 user 消息体在 `:71`）带 `HIDDEN_HISTORY_META: {"kind": "internal_continuation"}`，它**不进入可见历史**（`session/turn_continuation.py:51` 的 `should_persist_user_message` 会跳过，判定依据 `:13` 的 `INTERNAL_CONTINUATION_META`）——续跑消息不污染对话记录，但仍然消耗上下文预算。

## 八、工具面：create_goal 与 update_goal

两个工具都在 `goal/tools.py`，共享 `_GoalToolsMixin`（`:48`）的路由与会话查找逻辑。

### `CreateGoalTool`（`:138`）

参数 schema（`:122-137`）：`objective` 必填，长度 `1..MAX_GOAL_OBJECTIVE_CHARS`；`ui_summary` 可选，最长 120。

工具描述把使用条件写死在声明里：

> "Create one sustained goal for the current session **only when Goal Runtime Guidance asks you to record it**. Do not retry after successful creation."

后半句防的是模型在成功后反复重试（goal 已存在时的错误文案会劝退它）。

`execute`（`:195`）的拒绝链：

| 情形 | 返回 |
|---|---|
| 无 routing context（不在活跃会话里） | `create_goal requires an active chat session (missing routing context).` |
| 无授权（`goal_mutation_allowed()` 为假） | `_CREATE_UNAVAILABLE_ERROR`：*"…Ask the user to submit the complete objective as `/goal <task>`."* |
| 已有 active 目标 | *"a sustained goal is already active. Use update_goal with action='replace' only if the user explicitly changes the objective."* |
| 目标为空 / 超长 | 明确报错 |

授权不足时的错误文案是**引导用户而不是引导模型**——把控制权交回用户手里的标准做法。

写入用 `_save_goal_state`（`:75`）：`deepcopy(blob)` 防外部引用被后续修改、`mutate_metadata(sess.key, change, expected_generation=sess.generation)` 保证代际一致、`shield_and_drain` 保证写盘不被外层取消打断，成功后发布 `GoalStateChanged` 事件。

### `UpdateGoalTool`（`:263`）

`action` 的取值来自 `_GOAL_ACTIONS = ("complete", "block", "replace")`（`:33`）。

**关键的不对称：三种动作的授权要求不同。**

| action | 需要 mutation 授权 | 效果 |
|---|---|---|
| `complete` | ❌ 不需要 | `status="completed"`，写 `completed_at` |
| `block` | ❌ 不需要 | `status="blocked"`，只写 `ended_at` |
| `replace` | ✅ **需要** | 换 `objective`，保留 `previous_objective` |

也就是说：**模型可以自己说"做完了"或"卡住了"，但不能自己换目标。** 宣告完成是执行的一部分，宣告阻塞是诚实性的一部分；换目标则是重新定义任务，必须由用户发起。

三条动作都要求 `prior` 存在且 `status == "active"`，否则返回 `"No active goal to update."`——**对没有目标的轮次调用是无害的空操作，不是错误**。

`complete` / `block` 走 `_save_goal_state(..., revoke_permission=True)`（`:344`），终结即收权。

## 九、观测面：WebUI 怎么知道目标状态

`webui/goal_state.py:10` 的 `goal_state_ws_blob(metadata)` 产出 JSON 安全快照：

```python
if goal is not None and goal.get("status") in {"active", "blocked"}:
    status = str(goal.get("status"))
    ...
    blob: dict[str, Any] = {"active": status == "active", "status": status}
    if summary: blob["ui_summary"] = summary
    if objective: blob["objective"] = objective
    recap = str(goal.get("recap") or "").strip()
    if recap: blob["recap"] = recap
    return blob
return {"active": False}
```

非 `active`/`blocked` 一律返回 `{"active": False}`——**`completed` 和 `cancelled` 在 UI 上都表现为"没有活跃目标"**。

事件链路：

1. `bus/runtime_events.py:87` 的 `GoalStateChanged(AgentEvent)`，带 `context: RuntimeEventContext` 与 `session_metadata`。
2. `session/webui_turns.py:401` 订阅，`:617` 处理，`:628` 组装 `goal_state=goal_state_ws_blob(event.session_metadata)`。
3. `webui/outbound_delivery.py:774` 的 `_send_goal_state` 扇出 `{"event": "goal_state", "chat_id": ..., "goal_state": ...}`。
4. `webui/session_projection.py:65-97` 在**重连**时补发持久化的目标状态——保证刷新页面或断线重连后，目标条还在。

`webui/history.py:37` 把 `goal_state` 列进转录导出字段，`webui/transcript.py:1207` 负责把它投影进历史记录。**目标状态是会话转录的一部分**——回看一个会话时能看到它当时在追什么目标。

## 十、测试落点

这一节是本文的"可验证性"锚点，全部对应真实存在的测试文件：

| 测试文件 | 覆盖的行为 |
|---|---|
| `test-suite/tests/session/test_goal_state.py` | 状态读取、空目标显示、4000 字上限截断、active 判定、`explicit_goal_requested` 只读命令元数据 |
| `test-suite/tests/agent/test_goal_permission.py` | 后台输入不能授权、撤销后需新的显式请求重新授权、异常退出时权限被清理 |
| `test-suite/tests/agent/test_mid_turn_goal.py` | 轮中目标的输入授权与安全守卫、迭代上限下的排队与 follow-up 恢复、活跃目标的续跑历史与替换、持久化失败处理 |
| `test-suite/tests/agent/test_runner_goal_continue.py` | 续跑延长预算而不重置、工具超限后的有界收尾、不自动续跑终端 provider 响应、**真实 follow-up 优先于目标**、续跑保留 transcript 检查点与 provider state |
| `test-suite/tests/command/test_cancel_goal.py` | 取消不经模型且重连后仍生效、阻塞态不误停无关工作、取消需要当前用户请求、保存失败时目标仍可见 |
| `test-suite/tests/webui/test_goal_state.py` | WS 载荷形状、blocked 状态为用户关注而保留、长目标在实时与重连时是同一份快照 |

其中 `test_cancel_goal.py::test_user_command_cancels_goal_without_a_model_and_survives_reconnect` 和 `test_runner_goal_continue.py::test_real_followup_precedes_goal_at_iteration_cap` 值得单独记一笔：它们分别钉住了"取消不走模型"和"人优先于目标"这两条产品级承诺。

## 十一、二开视角

- **想加一个 Goal 动作（比如 `pause`）**：四处要同步改——`_GOAL_ACTIONS`（`goal/tools.py:33`）、`goal_state_runtime_lines` 的状态白名单（`session/goal_state.py:35`）、`goal_state_ws_blob` 的状态白名单（`webui/goal_state.py:13`）、以及 `templates/agent/goal_runtime.md` 的分支。漏一处就会出现"状态存进去了但 UI 不认"或"UI 认了但模型不知道"。
- **想放宽授权范围（比如让自动化任务也能设目标）**：要动的是 `GoalInputScope._authorizes` 的 `automation_metadata` 判定（`agent/goal_permission.py:59`）。改之前想清楚：那一行是 Fail-Closed 的核心，放开等于让定时任务可以改写用户的目标。
- **想改目标长度上限**：只改 `MAX_GOAL_OBJECTIVE_CHARS`（`session/goal_state.py:9`）一处即可——工具 schema（`goal/tools.py:128`）、运行时校验（`:218`）、替换校验（`:316`）、截断渲染（`session/goal_state.py:41`）全都引用它。
- **想把 Goal 换成自己的实现**：替换 `builtin_assembly=install_goal` 这个注入点（`nanobot.py:157` / `cli/agent.py:280` / `cli/gateway_runtime.py:638`），实现 `ExecutionPolicy` 协议即可，原装配件可以整组退役。
- **想让目标跨会话**：注意 `MAX_GOAL_OBJECTIVE_CHARS` 的上限与 `goal_state` 落在**会话元数据**里这一事实——跨会话需要另设存储，Goal 本身不提供。

## 十二、两实例怎么体现

- **Finclaw**：Goal 机制原样继承，不动一行。它的差异落在**目标文本的实例化**——按模板第 2 条（Self-contained），目标里要写清仓库根、分支、交付物形态；换品牌时把这部分跟着换，而不是写"如上所述"。另外 `/help` 列表里 `/goal` 的图标与文案随品牌调整，但**目标状态的机读字段（`status`/`objective`/`ui_summary`/`recap`）不能动**——WebUI 与 SDK 都按这些字段消费（见[实例 2 扩展集成与协议对接](../04-实例解读/02-扩展集成与协议对接.md)）。
- **Nanopilot**：客户端**不实现任何目标逻辑**。目标声明、持久化、续跑判定全在服务端；客户端只订阅 WS 的 `goal_state` 事件渲染目标条与"取消目标"按钮，点击后发的仍是一条 `/cancel_goal` 命令，由服务端 `CommandRouter` 裁决。**目标语义只有一处实现**——这与它对命令表的处理是同一条原则（见[流程 11 第七节](11-命令路由与斜杠指令.md)）。

## 十三、这一篇在整体里的位置

Goal 把[组零 02 约束治理](../00-方法论统领/02-约束治理与安全边界.md)的 Fail-Closed 落到了具体实现上：**权限默认关、只在真实用户显式请求时开、用完即收**；也把[组零 03 上下文与记忆工程](../00-方法论统领/03-上下文与记忆工程.md)的"目标要能在压缩后重放"落到了模板的六条写作准则上。

它在流程链上的位置是清晰的：**`/goal` 在入站阶段被拦下并改写（[流程 11](11-命令路由与斜杠指令.md)）→ 目标落进会话元数据（[流程 8 State](08-State.md)）→ 每轮作为 Runtime Context 注入（[领域 4 上下文构建](../02-代码领域/04-上下文构建.md)）→ 预算耗尽时由 Runner 顶开 while 条件继续跑（[流程 4 AgentRunner](04-AgentRunner.md)）→ 状态变化经 WS 推给 WebUI（[05 接入与集成 03 WebUI](../05-接入与集成/03-WebUI浏览器工作台.md)）**。

下一篇转向静态视角，看 nanobot 怎么把一堆模板文件变成运行时提示词的统一来源。

**流程链**：[流程 11 命令路由](11-命令路由与斜杠指令.md) → [流程 12 持续目标与 Goal 运行时](12-持续目标与Goal运行时.md) → [领域 9 提示词模板与软约束面](../02-代码领域/09-提示词模板与软约束面.md)。
