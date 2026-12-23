# WebSocket 服务端协议：跨进程/跨语言的线上契约（源码级）

> **接入与集成 · WebSocket 服务端协议**。路线二：nanobot 作为 WebSocket 服务端，让任意语言客户端（Web/CLI/脚本）经 JSON 帧协议实时对话。**源码级**——依据权威安装源码 `channels/websocket/`（runtime/attachment/manifest 等）与官方协议参考 [websocket.md](../../../docs/websocket.md)。返回[组五 README](README.md)。

## 一、定位：一条连接 + 一套事件语义

`nanobot gateway` 起来后，WebSocket channel 监听一个地址（默认随 WebUI，`127.0.0.1:8765`）。客户端连上后，服务端先发 `ready`（带 `chat_id`、`client_id`），此后双向走 JSON 帧。协议要点（对照 [websocket.md Wire Protocol](../../../docs/websocket.md#wire-protocol)）：

- 所有帧是 JSON 文本，每帧有 `event` 字段；
- 一条连接默认绑定一个 `chat_id`，但通过 typed envelope 可复用多会话；
- 服务端事件是"推送"，客户端按 `event` 分派——这条语义正是 Nanopilot 客户端复刻的核心。

## 二、Server → Client：事件全集

比 [组四·协议对接](../04-实例解读/02-扩展集成与协议对接.md)里 Nanopilot 认的四个事件（ready/delta/stream_end/message）丰富得多：

| 事件 | 载荷要点 | 用途 |
|---|---|---|
| `ready` | `chat_id`/`client_id`/可选 `upload` | 握手确认、广告上传能力 |
| `message` | `text`/`media`/`reply_to` | 完整回复 |
| `delta` / `stream_end` | `text`/`stream_id` | 流式正文分片与收尾 |
| `reasoning_delta` / `reasoning_end` | `text`/`stream_id` | 推理过程分片（仅 `showReasoning=true` 且模型返 reasoning 时） |
| `runtime_model_updated` | `model_name`/`model_preset` | 全局默认模型变更，客户端刷新目录 |
| `pairing_changed` | 无 | 配对变化通知（只发已认证 WebUI，不含数据） |
| `attached` | `chat_id`/可选 `live_turn_ids` | 多会话 attach/new_chat 的确认 |
| `turn_end` | `outcome:failed`/`failure_kind`/`failure_error_kind` | 一轮失败（不另有错误消息） |
| `turn_failure_notice` | 通知文本 | 会话级失败但不结束 turn |
| `error` | `detail` | 非法入站帧的软错误，连接不断 |

**关键辨析**：`/model <preset>` 是**会话级**的，通过 `session_updated` 和会话行的 `model_preset` 反映，**不是**全局 `runtime_model_updated`；而成功的 `/model` 会在实时回复上附 `command_result`。reply text 和 `turn_end` 都不确认切换——这类"哪个事件才是真相源"的细节，是协议解读的价值所在。

## 三、Client → Server：legacy 与 typed envelope

- **legacy**（默认 chat）：发纯字符串，或带 `content`/`text`/`message` 字段的 JSON（按此顺序识别）；非法 JSON 当纯文本。路由到 `ready` 宣告的默认 `chat_id`。
- **typed envelope**（带字符串 `type` 字段）：`new_chat`/`new_temporary_chat`/`fork_chat`/`attach`/`message`——支撑多会话复用。例：`new_chat` 让服务端铸新 `chat_id`、订阅本连接、回 `attached`；`fork_chat` 在指定用户消息前做非破坏性分叉。

**请求关联**：WebUI 给每个 new/fork 请求带 `request_id`（匹配 `[A-Za-z0-9._:-]{1,128}`），网关在 `attached` 和预期 error 上回显。客户端**按 ID 关联、不按到达顺序**；ID 只做关联不做去重——超时的请求结果未知，不能自动重放。这些是分布式请求关联的严谨契约。

## 四、Token 认证与签发

协议支持静态 token 与**短期签发 token**（`nbwt_` 前缀，这正是 Nanopilot 对接的机制）。`ready` 前客户端先拿 token：`GET {tokenIssuePath}`，带 `Authorization: Bearer <secret>`，换回一次性短时 token，再拼进 `ws://host:path?token=`。

- 签发 token **单次使用、短时过期**，比静态 token 安全；
- 配置侧有 `allowFrom` 白名单、TLS（强制 TLSv1.2+）、trusted-proxy no-token bootstrap（[websocket.md Token Issuance](../../../docs/websocket.md#token-issuance)）；
- 安全边界：只放行 `http(s)://` 目标、重定向逐跳校验（对应 [领域 7 安全边界](../02-代码领域/07-安全边界.md)）。

## 五、多会话复用与二进制附件

一条连接可多路复用多个 `chat_id`——`attach` 订阅已有会话、`new_chat` 建新会话、WebUI 侧栏就是典型用法（[websocket.md Multi-chat multiplexing](../../../docs/websocket.md#multi-chat-multiplexing)）。

**二进制附件**是较新的演进：网关广告 `webui.attachments.binary.v1`，`ready` 带一个短期 `upload` capability（`path` + 不透明 token），客户端把文件字节 `POST` 到该路径，拿 `reference` 放进 WebSocket envelope 的 `media` 字段。**旧版 `media.data_url` 上传已不再接受**——这是客户端必须跟网关版本对齐的破断点。附件落盘后，`channels/websocket/attachment_store.py` 与 `webui/media_api.py` 调用 `utils/media_metadata.py` 的 `record_media_dimensions()`/`read_media_dimensions()` 记录并读取图像与视频的内在尺寸（视频探测在 `utils/video_dimensions.py` 的 `video_dimensions()`），只读文件头且受 `_MAX_PREFIX`/`_MAX_CHUNKS`/`_MAX_PIXELS` 等硬上限约束，供布局提示而不必把整个媒体读进内存。

## 六、与 Nanopilot 旧协议的对照（二开落点）

Nanopilot 的 [`ServerFrame`](../../Nanopilot/src/lib/types.ts) 只认基础事件子集、`send()` 发纯文本——它停在这套完整协议的**早期子集**：没有 reasoning 事件、没有 typed envelope 多会话、没有二进制附件、没有 `request_id` 关联。

这正是协议路线的版本敏感性所在（对应[领域 6 交付与升级](../04-实例解读/05-交付与升级.md)）：

- **Finclaw（源码 fork）**：作为服务端，它继承的 websocket channel 也是旧版——若升级到新主干，协议帧变化要同步到它的 channel 实现；
- **Nanopilot（外部客户端）**：要把对接从旧四事件升到完整协议，改动集中在 `_handleFrame` 增补事件分支、`send` 支持 typed envelope、加附件上传——**不动 nanobot 服务端一行**，只需客户端跟进协议。这印证了"外部客户端升级代价小、但要跟协议帧版本"的判断。
- **QuantNodes（库级消费）**：它不自己实现 WS 服务端，而是由 [`config_mapper.py`](../../QuantNodes/agent/config_mapper.py) 的 `_build_websocket_config()` 把 `.env` 翻译成上游 `WebSocketConfig`——`websocketRequiresToken`（默认 True）、host/port（默认 8765）、路径，从而**配置化开启** nanobot 自带的 WebSocket channel + WebUI SPA host。也就是说库级消费路线拿 WS 能力是"配出来"的（配置上游、复用现成 channel），不是"写出来"的（fork 改 channel）也不是"接出来"的（外部客户端连协议）。

**接入链**：[01 Python SDK](01-Python-SDK.md) → [02 WebSocket] → [03 WebUI](03-WebUI浏览器工作台.md)：WebSocket 是协议契约，WebUI 是这套协议最完整的官方客户端参考实现。
