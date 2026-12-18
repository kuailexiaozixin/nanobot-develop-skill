# 流程 7 · MessageBus 出站：回复如何投递（源码级）

> **流程链位置**：Core Flow 第 7 站，[流程 2 入站](02-MessageBus入站.md)的回程。上游＝[流程 3 Loop](03-AgentLoop.md)的 respond stage，下游＝[流程 1 Channel](01-Channel.md) 投递给用户。**源码级**——依据权威安装源码 `bus/queue.py`、`agent/turn_delivery.py`。数据结构见[领域 1](../02-代码领域/01-消息事件与队列.md)。

## 一、职责

Loop 产出的 `OutboundMessage` 经 Bus 出站队列回到 Channel，投递给用户。回程不是"把 content 塞进消息发出去"这么简单——`TurnDelivery` 负责路由、代次校验、来源标注、完成事件、失败通知。

## 二、`publish_outbound()`（queue.py:48）

```python
async def publish_outbound(self, msg: OutboundMessage) -> None:
  if self.prepare_outbound is not None:
    msg = self.prepare_outbound(msg)   # channel 投递准备 hook
  await self.outbound.put(msg)
```

- `prepare_outbound` 让 channel 投递层在入队前准备/记录 envelope；
- Channel adapter 从 `consume_outbound()` 取消息，负责 wire 投影（见[流程 1](01-Channel.md)）；
- `publish_event()`（queue.py:54）把 typed event 包装成 OutboundMessage 走同一出站契约——流式 delta/状态卡片走这条路。

## 三、`TurnDelivery.complete()`：投递的真相（turn_delivery.py:339）

`_dispatch_one`（[流程 3](../01-核心流程/03-AgentLoop.md)）调用 `delivery.complete(response, ...)`，源码做了很多事：

1. **失败识别**：`failure = response.event if isinstance(TurnFailureNotice) else self._failure`——失败与投递成功独立判断；
2. **代次校验**：同 route 且 metadata 有 `HISTORY_GENERATION_METADATA_KEY` 时带上代次——防止旧会话的消息投递到新代次；
3. **来源标注**：若 `attribution.content` 去 think 后等于 response.content 且无失败，附 `response_sources`（可追溯答案来自哪个工具/来源）；
4. **`response_input_ids`**：同 route 时附带输入关联 id（[领域 3](../02-代码领域/03-模型工具对话循环.md)的事件关联）；
5. **避免重复通知**：WebSocket turn 的 failure 已由 `turn_end` 事件携带，独立 notice 不再发；
6. **DeliveryRequest**：从输入 metadata + session key + generation 构造投递请求，附上后再 `bus.publish_outbound(response)`；
7. **完成事件**：`_publish_completion(outcome="failed"/"completed", failure_kind/attempts/message ...)`——含模型重试次数等可观测字段。

## 四、Loop 侧的 respond stage（loop.py:2296）

`_prepare_outbound()`（流程 3 Stage 8）：
- `delivery.record_stop_reason()` 归类；
- `suppress_response`（工具已通过 message 工具发过）或 subagent 通道 → `ctx.outbound = None`（不再重复回）；
- USER/SYSTEM/failure 分别构造回复，经 `_assemble_outbound()` 带 `StreamedResponseEvent` + latency metadata。

## 五、流式回程

- `StreamDeltaEvent`/`StreamEndEvent`（bus/outbound_events.py）经 `publish_event` 入出站队列，channel adapter 投影成流式消息；
- Loop 的 `_run_agent_loop` 在 `max_iterations` 或有 `pending_stream_content` 时，把最终内容推过 stream（`StreamDeltaEvent` + `StreamEndEvent`）——避免飞书等流式 channel 卡片空白（见[流程 3](03-AgentLoop.md)第四节）；
- `TurnDelivery.abort_stream()`：取消时关闭流。

## 六、二开时怎么消费出站流

出站是外部客户端最容易切入的一环——因为流式增量从这里流出。Nanopilot 把出站流接成 UI 的完整链路是：

1. **收帧分派**：`NanobotWsClient._handleFrame()` 针对 `ServerFrame.event` 分派 `ready`（记 `chat_id`）/ `delta`（增量文本）/ `stream_end`（收尾）/ `message`（完整消息）；
2. **攒批节流**：`app.ts` 把每个 `delta` 的 `text` 累加进 `streamAccumulator`，喂给 `StreamingThrottler`——它按累计长度分级延迟（短文本约 80ms、长文本逐级到 220ms）再 commit，避免每来一个 token 就重绘 DOM；
3. **落库与渲染**：`stream_end` 时用 `SessionManager.appendToLastAssistant()` 把最终内容写入会话（带 `done` 标志区分流式中/完成），`renderMarkdown()` 经 marked → highlight.js → DOMPurify 渲染成安全 HTML。

这四步全在浏览器端——服务端 `publish_outbound()` 发什么、WebSocket channel 投影成什么帧，客户端只按协议消费（[实例·扩展对接](../04-实例解读/02-扩展集成与协议对接.md)、[实例·数据与状态](../04-实例解读/04-数据与状态.md)）。

一个关键认知：**服务端 `publish_outbound()` 发的是 `OutboundMessage`，WebSocket channel 把它投影成带 `event` 字段的帧**——客户端拿到的是协议层的帧，不是 Python 对象。所以做客户端要对着协议文档实现帧解析，而不是 import `bus/queue.py`。服务端侧若要自定义出站行为（如加结构化 UI 数据），用 `OutboundMessage.metadata` 的 `_agent_ui` 键，富客户端渲染、其他通道忽略。

## 源码核对基准

`bus/queue.py`、`agent/turn_delivery.py`、`bus/outbound_events.py`；随版本变动。

**流程链**：[流程 6 Tools](06-Tools.md) → [流程 7 出站] → [流程 8 State](08-State.md)。
