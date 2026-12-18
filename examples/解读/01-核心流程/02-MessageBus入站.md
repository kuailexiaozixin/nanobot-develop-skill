# 流程 2 · MessageBus 入站：消息如何进入 agent 核心（源码级）

> **流程链位置**：Core Flow 第 2 站，上游＝[流程 1 Channel](01-Channel.md)，下游＝[流程 3 AgentLoop](03-AgentLoop.md)。**源码级**——依据权威安装源码 `bus/events.py`、`bus/queue.py`。数据结构细节见[领域 1](../02-代码领域/01-消息事件与队列.md)。

## 一、这一环做什么

Channel 把平台消息翻译成 `InboundMessage`，`publish_inbound()` 投入入站队列；AgentLoop 的 `run()` 循环用 `consume_inbound()` 取出。Bus 是 producer（各 Channel）与 consumer（Loop）之间的解耦带。类注释（`queue.py:18`）明确："decouples chat channels from the agent core"。

## 二、源码契约：`InboundMessage`（events.py）

```python
@dataclass
class InboundMessage:
  channel: str
  sender_id: str
  chat_id: str
  content: str
  timestamp: datetime = field(default_factory=...)
  media: list[str] = field(default_factory=list)
  metadata: dict[str, Any] = field(default_factory=dict)
  session_key_override: str | None = None
  require_existing_session: bool = False
  input_role: Literal["user", "system"] | None = None
  session_generation: str | None = None

  @property
  def session_key(self) -> str:
    return self.session_key_override or f"{self.channel}:{self.chat_id}"

  @property
  def is_user_input(self) -> bool:
    if self.input_role is not None:
      return self.input_role == "user"
    return self.channel != "system"
```

两个关键 property 决定后续路由：
- **`session_key`**：默认 `channel:chat_id`，可被 `session_key_override` 覆盖（thread 级会话）——Loop 的 per-session 队列据此分组（[流程 3](03-AgentLoop.md)第三节）；
- **`is_user_input`**：显式 `input_role` 优先，否则"非 system channel 即用户输入"——决定这条消息是作为 user turn 还是 system turn（[流程 3](03-AgentLoop.md)的 `TurnKind`）。

`__post_init__` 规范化 `message_id`：非 str 的 int 转成 str，bool/其他置 None——防止 metadata 污染。

## 三、入站队列的实现（`queue.py:38`）

```python
async def publish_inbound(self, msg: InboundMessage) -> None:
  self.admission.check()
  # This queue is unbounded. Admission and enqueue must not yield apart.
  self.inbound.put_nowait(msg)
```

三个设计点：
1. **无界队列 + `put_nowait`**：入站不阻塞，注释强调"准入与入队不能分开 yield"——保证原子性；
2. **`admission.check()`**：关停时拒绝新入站（`RuntimeAdmission`），避免关停窗口漏进消息；
3. **`consume_inbound()` 就是 `await self.inbound.get()`**——阻塞取，配合 Loop 的 1 秒 timeout（[流程 3](03-AgentLoop.md)3.1）。

## 四、metadata 里的内部控制键（events.py 顶部常量）

入站 metadata 有一批 `_` 前缀的内部键，源码明确标注"由可信 transport 铸造，绝不从不可信客户端逐字接受"：

| 常量 | 用途 |
|---|---|
| `_runtime_control` / `session_discard` | 运行时控制（丢弃会话，见[流程 3](03-AgentLoop.md)3.2） |
| `_user_shell` | 用户 shell 命令标记 |
| `_model_options` / `_model_control` | 模型选择覆盖 |
| `_input_id` / `webui_turn_id` | 输入/turn 关联 |
| `local_media_paths` / `_webui_message_source` | 本地媒体/来源 |

**安全含义**：这些是信任边界的一部分——Channel 适配器负责只从可信来源填充，不能让外部客户端伪造 `_runtime_control` 来丢弃别人的会话。呼应[实例·安全与认证](../04-实例解读/03-安全与认证.md)的边界思维。

## 五、出站方向（回程预告）

`OutboundMessage`（events.py 下半）字段比入站多：`reply_to`/`buttons`/`event`(AgentEvent)/`delivery`/`delivery_id`/`sent`(Future)。`confirm_sent()` 用 Future 做进程内确认——"入队不等于发送完成"。回程详见[流程 7](07-MessageBus出站.md)。

## 六、二开时怎么用好入站总线

`bus/` 是稳定的接口层，二开时通常整块复用。具体怎么做：

- **fork 做领域 agent**：直接复用 `bus.publish_inbound()` / `consume_inbound()`，别动队列结构；你的领域消息仍是 `InboundMessage`，只是 `content` 里带领域语义。
- **外部客户端**：你在总线之外。Nanopilot 对接这套事件的具体做法是——

 - 在 [types.ts](../../Nanopilot/src/lib/types.ts) 定义 `ServerFrame`（`event`/`text`/`chat_id`），这就是服务端入站/出站事件在 TypeScript 侧的等价结构；
 - [ws-client.ts](../../Nanopilot/src/lib/ws-client.ts) 的 `_handleFrame()` 对 `JSON.parse(raw)` 后的 `event` 做分派：`ready` 存 `chat_id`、`delta` 发增量、`stream_end` 收尾、`message` 落完整消息、其余归 `unknown`（非 JSON 帧直接忽略）；
 - 用户发的消息经 `send(text)` 原样写回 socket，由服务端 WebSocket channel 转成 `InboundMessage` 投入 `bus.inbound`。

 所以两边不共享 Python 代码、也不 import `bus/events.py`——Nanopilot 按官方协议文档的帧类型对齐语义。要让你的客户端对接，就照 `ServerFrame` 的字段形状实现事件解析（[实例·扩展对接](../04-实例解读/02-扩展集成与协议对接.md)）。

要点：入站总线的耦合是"消息结构 + 事件语义"，不是实现——跨语言客户端照着 `events.py` 的字段结构发消息就能对接。

## 源码核对基准

`bus/events.py`、`bus/queue.py`（权威安装源码）+ `test-suite/tests/bus/`；随版本变动。

**流程链**：[流程 1 Channel](01-Channel.md) → [流程 2 入站] → [流程 3 AgentLoop](03-AgentLoop.md)。
