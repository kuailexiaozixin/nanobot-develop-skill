# 流程 4 · AgentRunner：模型—工具对话循环源码级剖析

> **流程链位置**：Core Flow 第 4 站，面向模型的循环。**源码级剖析**——依据权威安装源码 `agent/runner.py`。它把一次 `AgentRunSpec` 跑成一个 `AgentRunResult`，处理流式、推理、工具调用、迭代上限、长度恢复、空响应重试。上游＝[流程 3 Loop](03-AgentLoop.md)，左右手＝[流程 5 Provider](05-Provider.md)/[流程 6 Tools](06-Tools.md)。静态视角见[领域 3](../02-代码领域/03-模型工具对话循环.md)。

## 一、契约：AgentRunSpec → AgentRunResult

Runner 的公开面是一对 dataclass（`runner.py:252/282`）：

- `AgentRunSpec`：一次执行的全部输入——`initial_messages`/`tools`(ToolRegistry)/`runtime`(LLMRuntime)/`max_iterations`/`max_tool_result_chars`/`transcript_input`/`hook`/`concurrent_tools`/`checkpoint_callback`/`consolidate_history`/`injection_callback`/`terminal_injection_callback`/`continuation_callback`/`provider_state`/`events` 等；
- `AgentRunResult`：输出——`final_content`/`messages`/`tools_used`/`usage`/`round_usages`/`stop_reason`/`error`/`tool_events`/`reply_delivered`/`pending_stream_content`/`provider_state`/`summary_checkpoint` 等。

Loop 负责填 Spec，Runner 只管执行——这正是两者边界。

## 二、`run()`：三层 try 的生命周期 envelop（runner.py:404）

```python
async def run(self, spec) -> AgentRunResult:
  hook = spec.hook or AgentHook()
  context = AgentRunHookContext(messages=[])
  token = bind_llm_usage_source(...)
  try:
    try:
      try:
        messages, compaction = await self.prepare_prompt(self._initial_transcript_and_compaction, spec)
        await hook.before_run(context)
        result = await self._run_core(spec, hook, messages, compaction)
      except Exception as exc:
        context.stop_reason = "error"; context.exception = exc
        await hook.on_error(context); raise
      else:
        await hook.after_run(context); return result
    except asyncio.CancelledError as exc:
      context.stop_reason = "cancelled"; raise
    finally:
      if has_run_hooks: await hook.on_finally(context)
  finally:
    reset_llm_usage_source(token)
```

关键点：
- **hook 全包围**：`before_run` → `_run_core` → `on_error`(异常时)/`after_run`(成功时) → `on_finally`(总是) → reset contextvar；
- `prepare_prompt` 把初始 transcript + compaction 的构建放到 bounded background worker（`ContextGovernor.prepare_in_background`），避免大文件读取阻塞事件循环；
- `_run_context_snapshot()` 用 `asyncio.to_thread(deepcopy, messages)` 给 hook 隔离快照（只在有 run hook 时深拷贝，省开销）。

## 三、`_run_core()`：主迭代循环（runner.py:502）

这是真正的"模型—工具对话循环"。循环条件：

```python
while (iteration + 1 < spec.max_iterations
    or followup_requested
    or await self._continuation_prompt(spec) is not None):
```

即使达到 `max_iterations`，若有 follow-up 注入或 continuation 请求仍继续——**迭代上限不是硬截断**。

每轮做的事（按源码顺序）：

1. **drain 注入**：`drain_inputs("before model call")` 把 mid-turn follow-up/goal 注入 messages；`end_length_segment(interrupted=...)` 根据是否被注入打断，决定是否续接上一次 length recovery 段。
2. **response_input_ids**：`_response_input_ids(messages)` 找连续的用户输入 id，供事件关联。
3. **请求模型**：`_request_model(...)` 拿回 `response` + usage；`conversation_state.observe_response()`、`compaction.accept_request()` 更新状态。
4. **推理分离**：`extract_reasoning(...)` 把 reasoning/thinking 从 content 剥离；若有推理且未流式过，`hook.emit_reasoning()` + `emit_reasoning_end()`。
5. **工具分支**：`response.should_execute_tools` 为真时——
  - `build_assistant_message(...)` 构造含 tool_calls 的 assistant 消息并入 messages；
  - `_emit_checkpoint(phase="awaiting_tools")`；
  - `capture_message_reply(...)` 包裹 `execute_tool_calls(...)`（支持并发 `spec.concurrent_tools`）；
  - `settle_tool_results()` 把结果逐条写回 messages（中断的调用补一条 "Task interrupted; outcome unknown" 工具消息，不伪造结果）；
  - `_emit_checkpoint(phase="tools_completed")`；`continue` 进入下一轮。
6. **终态分支**：无工具时——
  - **空响应重试**：finish_reason 非 error/length/refusal 且 content 空白且无答案 → `empty_content_retries += 1`，未达 `_MAX_EMPTY_RETRIES` 则重试；达上限走 `_request_finalization_retry()`；
  - **length 恢复**：`finish_reason == "length"` 且 `attempts < _MAX_LENGTH_RECOVERIES` → `_LengthRecoveryState.record_truncation()` 记录截断片段、降 reasoning effort、续写；
  - 正常收尾：`hook.finalize_content()` → 组装 assistant message → `_emit_checkpoint(phase="final_response")` → break。

## 四、长度恢复状态机（runner.py:145 `_LengthRecoveryState`）

这是 Runner 里最精巧的子系统。`finish_reason='length'`（输出被 max_tokens 截断）不是一个错误，而是一个可恢复状态：

- `record_truncation()` 按三种情形处理：
 - **有 tool call 被截断** → 清空 prose 链，生成"重建工具调用"的恢复提示，可能降 reasoning effort；
 - **有可见文本** → 把文本存入 `parts`，生成"继续"提示，保持流式气泡存活；
 - **空 + reasoning 压力** → 降低 `reasoning_effort`，若无已恢复文本则发空长度恢复提示。
- `join_with_final()` / `join_with_terminal()` 在恢复成功后把片段与最终文本拼接，并 `_restore_outer_whitespace()` 保留原文首尾空白。
- 工具执行/用户注入/完成答案都会 `reset()` 状态机——恢复链被中断即清零。

`_MAX_EMPTY_RETRIES=2`、`_MAX_LENGTH_RECOVERIES=3` 是硬上限（防死循环）。测试落点 `test_runner_core.py`、`test_runner_errors.py`。

## 五、Context Budgets：超预算的两级降级

当文件读取把请求撑超上下文预算（[architecture.md § Context Budgets](../../../docs/architecture.md#context-budgets) 专章）：
1. Runner 先让 ContextGovernor **总结模型已收到的历史**；
2. 若新读文件仍放不下，**只替换必要的未读文本结果**为"请读更小范围"的预算错误，并同样存盘供重放；
3. 源文件、已收历史、tool call id、tool schema 都不变。

这保证"不绕过预算、不把 read_file 结果转存别处"。测试落点 `test_runner_file_reads.py`、`test_runner_governance.py`。

## 六、Checkpoint：可恢复的执行边界

`AgentCheckpointState`（`runner.py:97`）在四个 phase 打点：`model_input` / `awaiting_tools` / `tools_completed` / `final_response`，携带 iteration、model、assistant_message、completed_tool_results、pending_tool_calls、provider_state、summary_checkpoint。`checkpoint_callback` 把这些交给 Loop 固化到 session——这是取消/崩溃后能精确续做的基础（呼应[流程 3 第五节](03-AgentLoop.md#五并发取消与恢复loop-engineering-的硬核)）。

## 七、二开时怎么扩展 Runner 而不改它

Runner 的迭代/恢复/预算逻辑是全系统最复杂的部分（`_run_core` 一个函数含长度恢复、空响应重试、checkpoint），实践中**不要 fork 改写**。扩展它有三条正规缝，按侵入性从低到高：

1. **hook**：`AgentHook` 提供 `before_model_request` / `before_iteration` / `on_stream` / `before_execute_tool` / `finalize_content` 等回调（[流程 3 第六节](03-AgentLoop.md#六hook-生命周期)）——观测、改内容、拦截都在这里做，零改 Runner 源码。
2. **工具**：新增能力做成 `Tool` 注册进 `ToolRegistry`，Runner 通过 `spec.tools` 自动暴露给模型、经 `execute_tool_calls()` 执行（[流程 6](06-Tools.md)、[拓展 3](../03-扩展类型/03-Tool.md)）——Finclaw 就是这么做领域化的。
3. **prompt**：改 system prompt / bootstrap 文件影响模型行为，不动循环（[流程 8](08-State.md)）。

一个具体对照：Nanopilot 作为外部客户端，既不 fork Runner 也不用 hook——它在协议层用 `stream_end` 事件对齐这一环的流输出终点（`ServerFrame` 的 `event` 字段），拿到的是 Runner `emit` 出来的增量帧，完全在进程外。

## 源码核对基准

权威源码 `agent/runner.py`+ `test-suite/tests/agent/test_runner_*.py`；行号随版本变动，以当场源码为准。

**流程链**：[流程 3 Loop](03-AgentLoop.md) → [流程 4 Runner] → [流程 5 Provider](05-Provider.md)。
