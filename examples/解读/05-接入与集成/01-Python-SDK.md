# Python SDK：进程内嵌入（源码级）

> **接入与集成 · Python SDK**。第三条接入路线：不 fork 源码、不走网络协议，而是把 nanobot 当 Python 库 `import` 进来，在**同一个进程里**跑 agent。**源码级**——依据权威安装源码 `nanobot.py`（facade）、`sdk/{clients,runtime,streaming,types}.py`。返回[组五 README](README.md)。

## 一、定位：SDK 是"进程内 facade"

`nanobot.py` 的 `Nanobot` 类（`nanobot.py`）是 SDK 主对象，owns 一个配置好的 agent runtime。它和前两条路线的本质区别：

- **源码 fork（Finclaw）**：搬走源码改——改的是 nanobot 本身；
- **外部客户端（Nanopilot）**：进程外经 WebSocket 协议对话——改的是自己的客户端；
- **SDK（本篇）**：进程内 `from nanobot import Nanobot`——不改 nanobot，也不起网关，直接在你的 Python 程序里驱动它。

源码上，SDK 走的是 `AgentLoop.process_direct()`（`agent/loop.py`），**绕过 MessageBus**——没有 Channel 收发、没有网关，消息直接喂给 loop、结果直接返回。这就是为什么它能嵌进脚本、测试、其它服务。

## 二、构造：`from_config` → `from_runtime_config`

```python
@classmethod
def from_config(cls, config_path=None, *, workspace=None, model=None, model_preset=None):
    config = resolve_config_env_vars(load_config(resolved), config_path=resolved)   # 加载+env 替换
    if workspace: config.agents.defaults.workspace = ...                            # 覆盖工作区
    if model: ... elif model_preset: ...                                            # 覆盖模型（二者互斥）
    return cls.from_runtime_config(config)                                          # 组装 runtime
```

`from_runtime_config()`（`nanobot.py`）做真正的装配：建 `ToolRegistry`、注册图像生成工具、`MCPProvider.from_config`、`AgentLoop.from_config(...)`——注意它给 loop 注入了 `hook_factories=[create_file_edit_activity_hook]` 和 `builtin_assembly=install_goal`。**SDK 复用了和网关一样的 `AgentLoop.from_config` 装配线**，只是换了调用入口。这意味着 SDK 拿到的能力（工具/技能/MCP/hook/goal）与网关完全一致。

## 三、三种运行方式

| 方法 | 源码 | 用途 |
|---|---|---|
| `await bot.run(message, *, session_key=...)` | `nanobot.py` | 一次性拿 `RunResult` |
| `await bot.run_streamed(...)` |  | 拿 `RunStream`，边跑边读事件 |
| `bot.stream(...)` |  | 流式迭代器入口 |

`_execute_turn()`是三者共用的内核：加一个 `SDKCaptureHook` 收集结果，若本轮指定了 model override 就塞进 kwargs，连一下 MCP，然后 `await loop.process_direct(...)`，最后 `result_from_response(response, capture)` 组装成 `RunResult`。

**`session_key` 是会话隔离键**（默认 `"sdk:default"`）：复用同一个 key 续聊，换 key 就是独立会话——这个设计让一个 SDK 实例能同时服务多路对话。

## 四、结构化结果：`RunResult` 与 `RunStream`

- `RunResult`（`sdk/types.py`）：一次 run 的终态，由 `result_from_response()`从 loop 响应 + capture hook 的数据组装。
- `RunStream`（`sdk/streaming.py`）：`run_streamed` 返回，`stream_events()`异步产出 `StreamEvent`，另有 `wait()`（拿到 RunResult）/`text()`（拼全文）/`cancel()`/`aclose()`。
- `StreamEvent`（`types.py`）：类型化事件，如 `text.delta`、`tool.started`、`run.completed`。

**关键机制 `SDKStreamingHook`**（`streaming.py`）：SDK 的流式不是另起一套——它是一个 `AgentHook`，在 `before_execute_tools`/`after_iteration`/`emit_reasoning` 等生命周期点，经 `SDKStreamEmitter`把 hook 事件转成 `StreamEvent` 推入队列。**即 SDK 复用 [流程 3 第六节](../01-核心流程/03-AgentLoop.md) 的 hook 观测面，把它包装成流式 API**——这又是一次"在现成缝上扩展"的范例。

## 五、三个 helper client：`bot.sessions` / `bot.memory` / `bot.runtime`

SDK 把内部能力封装成三个客户端（对应 [python-sdk.md § Session, Memory, and Runtime Helpers](../../../docs/python-sdk.md#session-memory-and-runtime-helpers)）：

- **`SessionClient`**（`sdk/clients.py`）：`ingest`（校验并原子导入 transcript）/`get`（display-safe 视图）/`list`/`export`（含 model-only context 的 trusted 快照）/`restore`（原子恢复到空会话，要求 `require_empty`）/`clear`/`delete`。**安全边界很讲究**：`get` 返回脱敏快照，`export` 才含运行时上下文——避免把内部上下文泄露给聊天用户。
- **`MemoryClient`**（`clients.py`）：`bot.memory` 的长期记忆读写。
- **`RuntimeClient`**：运行时操作。

`bot` 还是 async context manager（`__aenter__`/`__aexit__`，`nanobot.py`），`aclose()` 释放 MCP 等资源——所以文档里的标准写法是 `async with Nanobot.from_config(...) as bot:`。

## 六、钩子和宿主集成

SDK 往外暴露 hook 注册（`hooks=` 参数），可挂审计、流式 token、最终内容后处理（`finalize_content`，见[流程 3 第六节](../01-核心流程/03-AgentLoop.md)）。宿主还能注册 per-turn runtime context provider 与轮次持久化回调——前者带宿主路由数据、不持久化、须按防注入范例处理；后者按序执行、异常抑制。这些是"SDK 作为库被宿主导入"时的集成契约。

## 七、各实例怎么体现

- **Finclaw**：它 fork 的是 loop/server 层，没用 SDK facade——但 SDK 复用的 `AgentLoop.from_config` 正是 Finclaw 改造的那条装配线；理解 SDK 有助于理解"fork 改 loop 会影响所有入口"。
- **Nanopilot**：走 WebSocket 路线、完全不经 SDK；但它客户端的 `SessionManager`/事件回调，在概念上对应 SDK 的 `SessionClient`/`StreamEvent`——一个是进程内类型化版本，一个是浏览器端 TS 复刻。
- **QuantNodes（库级消费的活样本）**：[`agent/nanobot_bridge.py`](../../QuantNodes/agent/nanobot_bridge.py) 的 `Agent` 就是 SDK facade 的薄包装——`Nanobot.from_config(config_path, workspace=...)` 建实例、`_bot.run()` 单轮、`_bot._loop.run_stream(spec)` 流式，并把上游事件转成自己的 v2.x 协议（`token`/`tool_call`/`done`）。它证明 SDK 路线最自然的用法是"保留旧签名 + 内部委派给 facade"：外层 `Agent(workspace, config)` 签名不变，内核已换成上游 Nanobot（[实例 1 路线 D](../04-实例解读/01-架构与工程骨架.md)）。

**接入链**：[01 Python SDK] → [02 WebSocket 服务端协议](02-WebSocket服务端协议.md)：SDK 是进程内嵌入，WebSocket 是跨进程/跨语言的线上契约。
