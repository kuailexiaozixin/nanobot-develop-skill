# Loop 工程与收敛控制：从裸循环到有状态循环

> **组零 · 概念层入口**。剥开 nanobot 的外壳，它的内核是一段"模型判断下一步 → 程序执行 → 结果写回 → 模型再判断"的循环。本篇讲**设计动机与心法**（为什么裸循环不够、收敛/恢复/预算是怎么回事）；**源码级逐行剖析在[流程 3 AgentLoop](../01-核心流程/03-AgentLoop.md)**（调度层与 7-stage 执行层），模型侧迭代循环在[流程 4 Runner](../01-核心流程/04-AgentRunner.md)。本篇只建立概念，细节按文内链接跳转。返回[组零 README](README.md)。

## 一、内核：nanobot 的 while 循环

一段最小的 agent 循环是：一次模型调用 → 看有没有 tool_calls → 没有就返回文本 → 有就逐个执行、结果写回 history → 回到开头。这是 Reason→Act→Observe 的回环。

nanobot 的内核在 `agent/runner.py` 的 `_run_core`（`runner.py:502`），是这段最小循环的完整工程化：

```python
while (
    iteration + 1 < spec.max_iterations      # 预算：迭代上限
    or followup_requested                    # 中途注入的续做请求
    or await self._continuation_prompt(spec) is not None  # 跨轮 continuation
):
    iteration += 1
    stop_reason = "completed"                # 每轮重置，恢复轮不继承上轮失败
    drained = await drain_inputs("before model call")  # 取有限快照，含中途到达的消息
```

跟最小循环相比，这里多了续做请求、跨轮 continuation、每轮状态重置、请求前输入排空——都是长链路工程摩擦逼出来的。逐项见[流程 4](../01-核心流程/04-AgentRunner.md)。

## 二、调试心法：先怀疑管道，再怀疑模型

Agent 出错时，绝大多数不是模型变笨，而是 Context 错了（加载错文件、缺关键指令）或 Tool 错了（Schema 写错、静默报错）。nanobot 的源码把这条固化了：

- **工具静默错误有显式语义**：`ToolResult.error()` 与 `is_tool_error_result()`（`agent/tools/registry.py`），错误结果带 hint 喂回模型，而不是让异常炸掉循环；
- **结构化错误约定**：工具层要求参数按 JSON Schema 校验（`base.py` 的 `validate_params`）、错误结构化返回（[拓展 3](../03-扩展类型/03-Tool.md)）；
- **观测面**：`AgentHook` 的 `before_execute_tool`/`on_execute_tool_error`、runner 的 `tool_events`（[流程 3 第六节](../01-核心流程/03-AgentLoop.md)）——出问题时看事件流，而不是猜模型。

## 三、收敛控制：停止原因不是只有"完成"

"阶段完成 ≠ 全局完成"，一次迭代结束不等于任务结束。nanobot 把"为什么停"做成显式字段 `stop_reason`（`runner.py:292` 默认 `"completed"`），实际可取：

| stop_reason | 触发 |
|---|---|
| `completed` | 模型给出最终答案、无 tool_calls |
| `max_iterations` | 迭代预算耗尽（`spec.max_iterations`） |
| `error` | 执行异常（`runner.py:985`） |
| `empty_final_response` | 重试后仍空（`runner.py:998`） |
| `cancelled` | 用户/网关取消（hub/loop 层） |

`record_iteration_limit()`（`session/turn_continuation.py`）把 `max_iterations` 记进元数据，`iteration_limit_context()` 下一轮注入提示——停在预算不是丢失状态，而是带着"上轮为何停"继续。见[流程 3 第五节](../01-核心流程/03-AgentLoop.md)。

## 四、两种恢复：有状态，不是裸 retry

外层套个执行器、一报错就把 Error 塞回模型无脑重试，会让模型为修语法错而删掉核心架构。nanobot 的恢复是**有状态机**的：

1. **空响应恢复**：`_MAX_EMPTY_RETRIES = 2`（`runner.py:119`）。空内容重试到上限后，不是继续裸试，而是 `_request_finalization_retry()` 走专门收尾（`runner.py:827` 附近）。
2. **长度截断恢复**：`_MAX_LENGTH_RECOVERIES = 3`（`runner.py:120`）、`_LengthRecoveryState`（`runner.py:145`）记录一段连续的 `finish_reason='length'`，用 `record_truncation()` 定型转移，超上限再升级策略——不是把"继续写"塞回去碰运气。见[领域 3](../02-代码领域/03-模型工具对话循环.md)。

关键设计：**把"为何继续下一轮"做成显式状态，而不是隐式 while**。这条在 runner 里贯穿始终——`stop_reason`、`_LengthRecoveryState`、`followup_requested` 都是显式状态位。

## 五、扩展点按需取用，不逼你全上

nanobot 本身是"架子已搭全"的成熟实现，它给二开者的是**按需取用**的扩展点：

- 只需接个平台 → [拓展 2 Channel](../03-扩展类型/02-Channel.md)；
- 只需加能力 → [拓展 3 Tool](../03-扩展类型/03-Tool.md)（可选依赖还能 try/except 降级，Finclaw 就这么做，见[流程 6 第六节](../01-核心流程/06-Tools.md)）；
- 工具多到挑不清 → [拓展 6 Skill](../03-扩展类型/06-Skill.md) 渐进加载；
- 要承担后果（写文件/发网络/花钱）→ [领域 7 安全边界](../02-代码领域/07-安全边界.md)。

这也对应本解读集的结构：**先组一跑通数据流，再按需要进组二/组三**，不要求一次性读完。

## 六、各实例怎么体现

- **Finclaw**：完全继承 nanobot 的 Loop 状态机与收敛控制（`run`/`_process_message`/`_run_agent_loop` 一行没动），只在 `_register_default_tools()` 注入领域工具（[流程 3 第七节](../01-核心流程/03-AgentLoop.md)）——体现"最小循环不动、只扩能力目录"的纪律。
- **Nanopilot**：在循环之外，用 `stream_end` 事件对齐这一环的流输出边界，`ServerFrame` 的 `delta`/`stream_end` 复刻观察回环（[流程 7](../01-核心流程/07-MessageBus出站.md)）——体现"不碰内核循环、只做协议对端"。
- **ScholarPilot**：同样不动 Loop 引擎（`vendor/nanobot/nanobot/agent/loop.py` 逐字保留），但通过 `AgentHook` 扩展点挂 `ConsentHook` 做写操作同意门禁、通过 CLI App 扩展点加科研命令——体现"循环机制完全复用，只在 hook/扩展点叠加领域治理"（[实例 2 路线 C](../04-实例解读/02-扩展集成与协议对接.md)）。

## 七、两层循环与控制论视角

理解 nanobot 的 Loop，有一个很好用的分层透镜：**外层是面向通道的一轮编排，内层是面向模型的迭代循环**。

- **外层（AgentLoop）**：管"跨消息的一轮"——收消息、定 session/workspace scope、建上下文、挂 hook、投递回复。源码是 `agent/loop.py` 的 `run()` 常驻循环 + per-session 队列 + 7-stage 流水线（[流程 3](../01-核心流程/03-AgentLoop.md)）。
- **内层（AgentRunner）**：管"一次请求里的反复思考-行动"——`_run_core`（`runner.py:502`）的 while 循环，受 `max_iterations`/`stop_reason` 约束（[流程 4](../01-核心流程/04-AgentRunner.md)）。

**两层之外还有第三层**：`goal/runtime.py` 的 `GoalExecutionScope` 让 agent 跨多轮、乃至跨会话朝一个完成条件持续推进（[流程 12](../01-核心流程/12-持续目标与Goal运行时.md)）——对应"什么时候这一整件事算做完"。

从控制论看，这三层构成闭环：**编排层是控制器**（读偏差、决定下一步）、**工具层是执行器**（`ToolResult`/`is_tool_error_result` 把动作结果送回）、**验证与收敛是传感器**（`stop_reason`/`_LengthRecoveryState` 测量"离完成还差什么"），而 `CronService`/heartbeat 是**让闭环自己转起来的心跳**（[流程 9](../01-核心流程/09-子代理与自动化.md)）。这个视角把散在各篇的机制串成一个整体——也是理解"为什么状态要外置到 Session/checkpoint、而不是留在上下文窗口里"的钥匙（[领域 14](../02-代码领域/14-会话恢复与长时运行.md)）。

**能力边界（二开要警惕的）**：控制论里"传感器"要独立于"执行器"，否则同一盲点既导致错误、也看不见错误。nanobot 的完成判定恰恰是**自报式**的——`GoalExecutionScope.continuation_prompt()`（`goal/runtime.py:33`）提示模型"真的做完了就调 `update_goal` 的 `action='complete'`，做不到就用 `action='block''`；是否完成由执行者自己声明，`SubagentService`（`agent/subagent.py`）是通用派生工具、没有专门的独立验收角色。**所以拿 nanobot 做长任务，若要"独立验收"，得二开自己在 hook 或子代理层补一道**——这是现成骨架没给、需要你设计的缝。

## 八、薄 Loop、厚 Control Plane

把前面所有机制收成一个判断：**真正值钱的不是那段 while 循环，而是循环外面那层控制面**。

nanobot 的 `_run_core`（[流程 4](../01-核心流程/04-AgentRunner.md)）剥到底就是"调模型→看工具调用→执行→回填→再来"——这段循环高度同质化、各家 agent 都差不多；而真正把它变成可靠工程的是循环外的东西：`AgentLoop` 的 7-stage、workspace scope 与权限（[02 约束治理](02-约束治理与安全边界.md)）、Session/checkpoint 的持久状态（[领域 14](../02-代码领域/14-会话恢复与长时运行.md)）、hook 观测面、失败恢复与模型降级（[04 可靠性工程](04-可靠性工程.md)）。**循环薄、控制面厚**——这条判断直接来自源码结构：`_run_core` 只有迭代/停止/恢复那点逻辑，真正复杂、真正决定可靠性的是循环外的状态、权限与副作用边界。

这个视角给二开一个明确取舍：**别去改循环本身**（它薄、且易随上游变化），把领域能力压在控制面的现成缝里——Finclaw 加工具、Nanopilot 做协议对端、ScholarPilot 加 CLI App 与 hook（[各实例怎么体现](#六各实例怎么体现)），无一改 `_run_core`。这既是作品能独立升级的原因，也是"变化收在缝里"这条主线在 Loop 上的落点。

## 九、目标工程视角：从“收敛一轮”到“长期负责一件事”

前面几节讲的是“一轮怎么收敛”（循环、恢复、预算）。再往上一层抽象，是让 agent **长期负责一件事、自己判断何时该做、何时该停、什么时候算做完**——这正是把“给个任务”换成“给个目标”的设计。nanobot 的持续目标（[流程 12](../01-核心流程/12-持续目标与Goal运行时.md)）就是这套思想的具体实现；本节只讲**设计层面**为什么这么定，源码级机制去流程 12。几个设计原则都能在 nanobot 源码里对上：

- **先定验收，再定目标**：`create_goal` 的 `objective` 字段要求“含明确完成条件、有界、可安全重复”（`goal/tools.py` 的 `CreateGoalTool` 参数描述，长度上界 `MAX_GOAL_OBJECTIVE_CHARS`）——目标本身就带着“怎么算做完”，而不只是一句“把这事办了”。
- **单目标不变量**：同一会话至多一个活动持续目标——已有活动时 `create_goal` 直接报错“a sustained goal is already active”，要改目标得走 `update_goal` 的 `action='replace'` 且“仅当用户明确改目标”（`goal/tools.py:211`）。这保证了长任务不会分裂成多个互相打架的方向。
- **等待与恢复写进状态**：`goal_state` 的 `status` 有 `active`/`blocked` 两态；卡住时 `update_goal` 用 `action='block'`（“genuinely blocked 或用户要求停”），下一轮 `goal_state_runtime_lines`（`session/goal_state.py:33`）把这个 blocked 目标重新注入 Runtime Context——暂停不是丢状态，而是带着“为什么停、什么条件恢复”活过轮次边界（[领域 14](../02-代码领域/14-会话恢复与长时运行.md)）。
- **完成需验证、防自报**：`update_goal` 要求 `action='complete'` “only after the objective is actually achieved and verified”——但“是否达成”仍由执行者自己声明，没有独立验收者。这正是“把目标定得防作弊”要补的缝：目标本身要可验证（有测试、有产物、有对账证据），否则 agent 可能“达成”方式失控（例如把“清零 bug”做成删掉代码库）。这条约束真正落在安全边界与副作用门禁（[02 约束治理](02-约束治理与安全边界.md)、[领域 7 安全边界](../02-代码领域/07-安全边界.md)）。
- **主动而不扰人**：持续目标靠 `CronService`/heartbeat 周期性醒来，但心跳“只在需要关注时才发消息”（`agent/dream.py` + `templates/HEARTBEAT.md`，[流程 9](../01-核心流程/09-子代理与自动化.md)）——“一直有责任”不等于“每半小时都催你一次”，空跑本身是合法结果。
- **让反馈复利**：一次决定的否决理由要被记下、影响下一次，靠的是 `MEMORY.md`/长期记忆层把“为什么这样”沉淀下来（[03 上下文与记忆工程](03-上下文与记忆工程.md)、[领域 6](../02-代码领域/06-长期记忆与Dream.md)）。

**二开落点**：这套机制把“目标”做成了可持续、可暂停、可交接的状态对象，但留了两道缝——**独立验收**（执行者不能既干又判）与**反馈自动沉淀**（人改了什么、下次怎么生效），现成骨架都不代劳，得二开在 hook/子代理/记忆层补。这也是“薄 Loop、厚 Control Plane”在目标层的推论：目标的价值不在那个 `goal` 字段，而在它被权限、验证、心跳、记忆这些控制面包住的方式（[各实例怎么体现](#六各实例怎么体现)）。

**Loop 链**：[00 系统设计总览](00-系统设计总览.md) → [01 Loop 工程] → [02 约束治理](02-约束治理与安全边界.md)：循环管"怎么推进"，治理管"哪些动作被允许"。
