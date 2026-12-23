# 流程 1 · Channel：消息入口（源码级）

> **流程链位置**：Core Flow 第 1 站。**源码级**——依据权威安装源码 `channels/base.py`、`channels/registry.py`、`channels/manager.py`。上游＝外部平台，下游＝[流程 2 入站](02-MessageBus入站.md)。扩展写法见[拓展 2](../03-扩展类型/02-Channel.md)。

## 一、职责

Channel 把外部平台翻译成 `InboundMessage` 投入 Bus，把 `OutboundMessage` 发回平台。类注释（`base.py`）："Each channel should implement this interface to integrate with the nanobot message bus."

## 二、`BaseChannel`：抽象契约（base.py）

关键类属性（构造能力/呈现开关，不是 channel 配置项）：
- `name` / `display_name`：标识；
- `uses_shared_proxy`：是否用共享代理（注释明确"构造能力，非配置字段"）；
- `send_progress` / `send_tool_hints` / `show_reasoning` / `show_compaction_notices`：呈现开关。

构造函数：`__init__(self, config, bus, *, network=None)`——config 是 channel 专属配置、bus 是消息总线、network 是实例级共享网络设置。

抽象方法（子类必须实现）：
- `start()` / `stop()`：生命周期；
- `send(msg: OutboundMessage)`：发送。

丰富的非抽象能力（体现"基类做重活、子类只接平台"）：
- `transcribe_audio()`：用配置的 provider 转写音频，失败返回空串（不让语音消息搞崩 agent）；
- `send_command_result()` / `is_allowed()`（sender 白名单）/`_pairing_changed()`/`_send_pairing_reply()`：配对与访问控制；
- `send_delta()` / `send_reasoning_delta()` / `send_reasoning_end()` / `send_file_edit_events()`：流式与推理呈现；
- `can_batch_send()` / `send_batch()`：批量发送；
- `prepare_reply()` / `prepare_tool_events()` / `format_turn_failure_notice()`：回复/工具事件/失败通知的格式化；
- `should_retry_send_error()` / `start_error_message()`：发送错误重试策略；
- `supports_streaming` property。

**设计洞察**：BaseChannel 把"所有 channel 共有的复杂逻辑"（配对、流式、批量、格式化、错误重试）都实现好，子类只需接平台 SDK + 实现三个抽象方法——这是适配器模式的教科书应用（见[实例·方法论](../04-实例解读/06-方法论精要.md)）。

## 三、发现与生命周期（registry.py）

`_channel_package_names()`（registry.py）用 `pkgutil.iter_modules(package.__path__)` 扫描 `nanobot/channels/` 下的自包含包，筛 `is_package and has_channel_package(name)`。

`discover_plugins()` 加载**无依赖的 descriptor**（`ChannelPlugin`），`discover_enabled(enabled_names)` 只为 enabled 的加载运行时类（`plugin.load_channel_class()`）——**延迟加载**：descriptor 轻、runtime 重，按需加载。单个包加载失败只告警、不中断其他 channel。

`make_reply_format_resolver()` 汇总各 channel 的 `reply_format`（如数学定界符），供 context 构建时按媒介查回复格式（呼应[领域 4](../02-代码领域/04-上下文构建.md) builder "knows how to look up the medium's reply format"）。

`channels/manager.py`负责这些 channel 实例的运行时管理（启停、路由）。

## 四、安全边界

`is_allowed(sender_id)` + pairing 机制是 channel access control 的核心（`channels/base.py`、`pairing/`，见 [concepts.md § Tools and Safety](../../../docs/concepts.md#tools-and-safety) 与 [navigation.md](../../../development-guide/navigation.md)）。改 channel 时把访问控制当功能行为。

## 五、二开时怎么接 Channel

两条路，看你要接的是"入口"还是"出口"：

- **服务端加新聊天平台**：写一个自包含 channel 包放进 `nanobot/channels/<name>/`——`manifest.py` 导出 `ChannelPlugin`（runtime 与 setup 都收在包内）、`runtime.py` 继承 `BaseChannel` 实现 `start`/`stop`/`send`，把收到的话 `bus.publish_inbound(InboundMessage(...))` 投入总线。gateway 启动时 `discover_plugins()` 扫到 enabled 的包并实例化（[拓展 2](../03-扩展类型/02-Channel.md)）。
- **进程外做客户端**：不新增服务端 Channel。Nanopilot 走的是"复用现成 WebSocket channel + 实现客户端协议"的路——

 1. **让服务端开 channel**：通过 nanobot 配置启用 WebSocket channel（`host`/`port`/`path`），Nanopilot 不写一行服务端代码；
 2. **换 token 再握手**：`NanobotWsClient._issueToken()` 先 `GET http://{host}:{port}{tokenIssuePath}`，带 `Authorization: Bearer {tokenIssueSecret}` 换回一次性 token，再拼 `ws://{host}:{port}{path}?client_id={id}&token={token}` 连接（`client_id` 默认 `browser-extension`）；
 3. **扮演通道另一端**：连接后服务端把消息经这个 channel 推出，客户端 `_handleFrame()` 按 `event` 分派 `ready`/`delta`/`stream_end`/`message`，`send(text)` 把用户消息原样发回——对 nanobot 来说，这个浏览器就是又一个"聊天平台"，和 Telegram/Discord 无差别。

 关键：Nanopilot 完全没有继承 `BaseChannel`、没有碰 `channels/` 包——它在进程外实现了通道协议的对端。这是"接入口"而非"加适配器"的二开思路（[实例·扩展对接](../04-实例解读/02-扩展集成与协议对接.md)）。

## 源码核对基准

`channels/base.py`、`registry.py`、`manager.py`；`test-suite/tests/channels/`；随版本变动。

**流程链**：[流程 1 Channel] → [流程 2 入站](02-MessageBus入站.md)。
