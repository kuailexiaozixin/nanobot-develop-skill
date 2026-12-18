# Loop 工程与收敛控制：从裸循环到有状态循环

> **组零第 2 篇**。剥开 nanobot 的外壳，它的内核是一段"模型判断下一步 → 程序执行 → 结果写回 → 模型再判断"的循环。本篇读 `agent/runner.py` 的真实循环，讲清一个裸循环要补上哪些工程才能跑长链路。返回[组零 README](README.md)。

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

## 六、两实例怎么体现

- **Finclaw**：完全继承 nanobot 的 Loop 状态机与收敛控制（`run`/`_process_message`/`_run_agent_loop` 一行没动），只在 `_register_default_tools()` 注入领域工具（[流程 3 第七节](../01-核心流程/03-AgentLoop.md)）——体现"最小循环不动、只扩能力目录"的纪律。
- **Nanopilot**：在循环之外，用 `stream_end` 事件对齐这一环的流输出边界，`ServerFrame` 的 `delta`/`stream_end` 复刻观察回环（[流程 7](../01-核心流程/07-MessageBus出站.md)）——体现"不碰内核循环、只做协议对端"。

**下一篇 → [02 约束治理与安全边界](02-约束治理与安全边界.md)**：循环管"怎么推进"，治理管"哪些动作被允许"。
