# 05 接入与集成 04 · ACP 协议接入：让编辑器把 nanobot 当成一个 Agent 后端

> **接入链位置**：接入与集成组，源码 `nanobot/acp/` 子包 + `cli/commands.py` 的 `acp` 命令。**源码级**——依据权威安装源码，给出真实符号、行号与机制推演；行号随版本变动，以当场源码为准。ACP（Agent Client Protocol）把 nanobot 变成**编辑器里的一个 agent 后端**：编辑器负责界面，nanobot 负责推理和工具执行。本组前三篇见 [01 Python SDK](01-Python-SDK.md)、[02 WebSocket 服务端协议](02-WebSocket服务端协议.md)、[03 WebUI 浏览器工作台](03-WebUI浏览器工作台.md)。返回[总索引](../README.md)。

## 一、ACP 和前三条接入路线有什么不一样

前面那些路线里，**界面都是 nanobot 自己画的**：

- Python SDK 把 agent 嵌进你的程序，界面你自己写；
- WebSocket 服务端定义了线协议，但 `delta` / `stream_end` 这些帧是 nanobot 自己定的；
- WebUI 是 nanobot 自带的浏览器工作台。

ACP 反过来：**界面是别人的**。典型场景是 IDE 或编辑器插件内置一个 AI 面板——用户在编辑器里按一下，把当前文件、选区、项目目录交给 agent；agent 跑工具、改文件，过程实时回显在编辑器里。

这带来三个 WebUI 路线不会遇到的问题：

| 问题 | ACP 的答案 |
|---|---|
| 谁启动谁？ | 编辑器 spawn `nanobot acp` 子进程，双方走 **stdio** 通信 |
| 怎么知道对不对版本？ | **握手协商**（v1 / v2），不兼容就不接 |
| agent 怎么调编辑器的能力？ | **客户端 MCP**：客户端把自己的 MCP server 递给 agent |

第三条最有意思：**方向反了**。WebSocket / WebUI 是客户端连 nanobot 的服务端；ACP 是**客户端向 agent 递交工具**——编辑器可以把"读当前文件""取选中内容"暴露成一个 MCP server，让 nanobot 在推理时调用。

## 二、五个文件的分工

```
acp/
├── server.py    握手协商 + stdio 连接 + 路由
├── agent.py     与线格式无关的会话与轮次
├── v1.py      ACP v1 的线格式适配
├── v2.py      ACP v2 的线格式适配
└── session_mcp.py  会话级 MCP 连接
```

分层的关键在 `acp/agent.py` 的模块文档：

> "Session lifetime and streamed nanobot turns, **independent of the wire dialect**."

`NanobotAgent` 只管三件事：**会话生命周期、prompt 准入、流式回传**。它不知道外面跑的是 v1 还是 v2 的线格式——那是 `V1Agent` / `V2Agent` 的翻译工作。

```
客户端 ──► server.py (_Handshake) ──► v1.py / v2.py ──► agent.py ──► Nanobot
                     │         │
                   线格式翻译     会话与轮次
```

**这是典型的适配器模式**：协议方言变化只换一层适配器，底下的会话与轮次逻辑不动。对应[实例 6 方法论精要](../04-实例解读/06-方法论精要.md)里的"适配器 / 关注点分离"。

## 三、握手：一次连接，一次协商

`acp/server.py:106`：

```python
async def run_protocol(agent: NanobotAgent, version: str = "auto") -> None:
  """Serve one stdio connection. Caller owns the bot context; we own agent cleanup."""
  if version not in {"auto", "1", "2"}:
    raise ValueError("ACP version must be auto, 1, or 2")
  v2_agent = V2Agent(agent)
  router = _Handshake(V1Agent(agent), v2_agent, [1, 2] if version == "auto" else [int(version)])
  try:
    reader, writer = await stdio_streams(limit=50 * 1024 * 1024)
    async with Connection(router, writer, reader, listening=False) as conn:
      router.conn = conn
      v2_agent.notify = conn.send_notification
      await conn.main_loop()
  finally:
    try:
      await v2_agent.aclose()
    finally:
      await agent.aclose()
```

`version="auto"` 时支持 `[1, 2]`，指定时只支持那一个。stdio 读缓冲上限 50 MB。

### 协商规则（`server.py:75`）

```python
requested = params.get("protocolVersion")
if type(requested) is not int or not 0 <= requested <= 65535:
  raise RequestError.invalid_params({"reason": "protocolVersion must be an integer from 0 to 65535"})
selected = max((v for v in self.supported if v <= requested), default=0)
if not selected:
  raise RequestError(-32022, "Unsupported protocol version", {"requested": requested, "supported": self.supported})
```

| 客户端请求 | 服务端行为 |
|---|---|
| 高于支持的最高版 | **降级**到能支持的最高版 |
| 低于最低支持版 | 拒绝，错误码 **-32022** |
| 不是 `int` 或越界 | `invalid_params` |
| 请求 > 选中版 | 按旧版裁剪字段后再校验 |

注意 `type(requested) is not int` 而**不是** `isinstance`——`True` 是 `int` 的子类，`isinstance(True, int)` 为真。用 `type` 判断才不会把 `protocolVersion: true` 当成版本 1。

### 降级时的宽容（`server.py:83-104`）

```python
init = {k: v for k, v in params.items() if k != "_meta"}
init["protocolVersion"] = selected
if selected == 2:
  try:
    v2.schema.InitializeRequest.model_validate(init)
  except ValidationError:
    if requested == selected:
      raise
    # A newer client's fields need not parse in the selected version.
    # Nanobot needs neither client identity nor client capabilities.
    init = {"protocolVersion": 2, "info": {"name": "unknown", "version": "unknown"}}
```

**降级场景下多余字段解析失败不报错**——选中的旧版本本来就不认识新客户端的字段。注释给了底气：nanobot 既不需要客户端身份，也不需要客户端能力。但如果请求版本就等于选中版本，解析失败照样抛错——那时是客户端真的发了非法数据。

v1 分支同理：`if requested > selected: init = {"protocolVersion": 1}`。

### 三处安全细节

**（1）剥离 `_meta`**（`server.py:71`）：

```python
# ACP _meta keys are opaque. Both SDK dialects expand them into kwargs,
# which could otherwise replace validated session IDs or MCP parameters.
if "_meta" in params:
  params = {k: v for k, v in params.items() if k != "_meta"}
```

ACP 的 `_meta` 是不透明扩展键，官方 SDK 两个方言都会把它**展开成 kwargs**。不剥离的话，恶意客户端可以在 `_meta` 里塞 `session_id` 或 MCP 参数，**覆盖已校验的值**。这属于[组零 02 约束治理与安全边界](../00-方法论统领/02-约束治理与安全边界.md)说的"入口处就把不可信输入隔离掉"。

**（2）校验错误不回显输入**（`server.py:45`）：

```python
except ValidationError as exc:
  # SDK error payloads may contain non-JSON validator context (e.g. ValueError).
  # Bad input must still receive an answer; don't echo client secrets in diagnostics.
  raise RequestError.invalid_params(
    {"errors": exc.errors(include_input=False, include_context=False)}
  ) from None
```

`include_input=False, include_context=False`——不回显输入值、不带上下文。校验错误里常含用户提交的原文（可能带密钥），回显给客户端等于泄密。注意"坏输入也必须收到答复"——不能因为输入坏就沉默。

**（3）初始化只能一次，且必须最先**（`server.py:51-58`）：

```python
async with self.lock:
  if method == "initialize" and not notification:
    if self.used:
      raise RequestError.invalid_request({"reason": "Session operations have already started"})
    return await self.initialize(params)
  if self.handler is None:
    raise RequestError.invalid_request({"reason": "Initialize the ACP connection first"})
  self.used = True
```

`_Handshake` 的类文档解释了为什么要自己补这层：

> "SDK 1.1.0's experimental router predates -32022 and repeat initialization."

实验性的 SDK 路由器还不支持 -32022 错误码和重复初始化的正确处理，所以 nanobot 在自己的握手层补上。这是**对第三方库能力缺口的外层加固**，不是重写 SDK。

## 四、会话准入：cwd 必须是 nanobot 的工作区

`acp/agent.py:66` 的 `_session_setup()` 是会话创建的闸门：

```python
def _session_setup(self, cwd: str, mcp_servers: list[object] | None, kwargs: dict[str, Any]) -> SessionMCP | None:
  if self._closed:
    raise RequestError.invalid_request({"reason": "Initialize the ACP connection first"})
  if mcp_servers and not self.allow_client_mcp:
    raise RequestError.invalid_params({"reason": "Use --allow-client-mcp only with a trusted ACP client"})
  if any(kwargs.get(key) for key in ("additional_directories", "system_prompt", "config_options")):
    raise RequestError.invalid_params({"reason": "Unsupported session options"})
  path = Path(cwd)
  if not path.is_absolute() or path.resolve() != self.bot.runtime.workspace.resolve() or not path.is_dir():
    raise RequestError.invalid_params({
      "reason": "Open the nanobot workspace or start nanobot acp --workspace <project>",
    })
  return SessionMCP(self.bot, mcp_servers, path) if mcp_servers else None
```

四道门：

| 门 | 拦什么 |
|---|---|
| `_closed` | 连接已关闭还想建会话 |
| `allow_client_mcp` | 未显式信任客户端却递交 MCP server |
| 不支持的选项 | `additional_directories` / `system_prompt` / `config_options` |
| cwd 校验 | 必须**绝对路径**、必须**解析后等于 nanobot 工作区**、必须是目录 |

最后一道尤其关键：编辑器想让 agent 操作项目，就得让 nanobot 的工作区指向那个项目（`--workspace`），而不是让客户端随便给个路径。这样 nanobot 原有的工作区边界（见[领域 7 安全边界](../02-代码领域/07-安全边界.md)）在 ACP 这条路上依旧成立——**新接入面不绕开老门禁**。

CLI 入口在 `cli/commands.py:172`：

```python
@app.command()
def acp(
  workspace: str | None = typer.Option(None, "--workspace", "-w", help="Workspace directory"),
  config: str | None = typer.Option(None, "--config", "-c", help="Path to config file"),
  acp_version: Literal["auto", "1", "2"] = typer.Option("auto", help="Negotiate ACP or require a specific version"),
  allow_client_mcp: bool = typer.Option(False, "--allow-client-mcp",
                     help="Trust this client to supply MCP servers for its sessions"),
) -> None:
```

注意 `redirect_stdout(sys.stderr)`：**stdout 被协议占用**，任何日志写到 stdout 都会污染 JSON-RPC 帧，所以启动过程的输出被重定向到 stderr。`_turn()` 里报错时也提示 `check stderr`——同一个纪律。

## 五、一轮 prompt：从消息到流式事件

`acp/agent.py:131` 的 `prompt()`：

```python
async def prompt(self, session_id: str, message: str, emit: Emit) -> StopReason:
  if self._closed or session_id not in self.sessions:
    raise RequestError.resource_not_found(session_id)
  if self.sessions[session_id] is not None:
    raise RequestError.invalid_request({"reason": "Wait for the current prompt to finish"})

  turn = asyncio.create_task(self._turn(session_id, message, emit))
  self.sessions[session_id] = turn
  ...
```

`self.sessions` 是 `dict[str, asyncio.Task | None]`——`None` 表示空闲，非 `None` 表示该会话正有一轮在跑。第二轮进来直接 `invalid_request`，**一个会话同时只跑一轮**。

更关键的是 `_turn()`（`:158`）——它把 nanobot 的流事件翻译成 ACP 的流式更新：

```python
streamed = False
mcp = self._mcp.get(session_id)
run = await self.bot.run_streamed(
  message, session_key=f"acp:{session_id}", channel="acp", chat_id=session_id,
  tools=await mcp.ready() if mcp else None,
)
async with aclosing(run):
  async for event in run.stream_events():
    if event.type == "text.delta" and event.delta:
      await emit(session_id, event.delta)
      streamed = True
    elif event.type == "text.completed" and event.resuming:
      streamed = False
    elif event.type == "tool.started" and event.tool_call_id:
      await emit(session_id, ToolUpdate(event.tool_call_id, "in_progress", event.name or "Tool"))
    elif event.type in ("tool.completed", "tool.failed") and event.tool_call_id:
      await emit(session_id, ToolUpdate(
        event.tool_call_id, "completed" if event.type == "tool.completed" else "failed"))
      streamed = False # A later, non-streamed final answer still needs delivery.
  result = await run.wait()
if result.error:
  raise RequestError.internal_error({"reason": result.failure_error_kind or "Model request failed"})
if result.content and not streamed:
  await emit(session_id, result.content)
return "max_turn_requests" if result.stop_reason == "max_iterations" else "end_turn"
```

三个要点：

1. **一个会话同时只跑一轮**——跟 IDE 面板的交互习惯一致，不能并发塞两个 prompt；
2. **有流就不补、没流才补**——`streamed` 标记防止最终答案重复出现两遍；工具调用后跟的非流式答案仍能送达；
3. **`max_iterations` 映射成 `max_turn_requests`**——把 nanobot 的迭代预算术语翻译成 ACP 的停止原因术语。这是协议适配层的翻译职责，不该往上污染核心循环（见[流程 3 AgentLoop](../01-核心流程/03-AgentLoop.md)）。

`cancel()` 则是对当前 task 调 `cancel()`；`_turn()` 捕获 `CancelledError` 后返回 `"cancelled"`，让客户端收到一个明确的停止原因，而不是连接断掉。

## 六、客户端 MCP：会话私有，不动全局注册表

这是 ACP 篇最值得单独看的设计。`acp/session_mcp.py:1` 的模块文档一句话定调：

> "Session-owned MCP connections for trusted ACP clients; **never modify the bot's registry**."

### 校验先行（`:17`）

```python
def client_servers(servers: list[object], cwd: Path, reserved: set[str]) -> dict[str, MCPServerConfig]:
  """Translate only supported transports and validate the whole list before starting any commands."""
  result: dict[str, MCPServerConfig] = {}
  occupied = reserved | {NANOBOT_OP_SERVER}
  for server in servers:
    ...
    if not server.name.strip() or mcp_server_name_conflicts(server.name, occupied):
      raise RequestError.invalid_params({"reason": "Empty, duplicate, or conflicting MCP server namespace"})
    occupied.add(server.name)
    result[server.name] = config
  return result
```

**先校验完整张表，再启动任何命令**——避免"启动了前三个，第四个重名报错"这种半吊子状态。名字不能为空、不能重复、不能和已配置的 MCP server 或保留的 ops server 冲突。支持的传输类型：stdio（命令非空）、HTTP、SSE；其余一律 `invalid_params`。

v2 还多一条：`validate_mcp()`（`acp/v2.py:66`）要求 stdio 命令是**绝对路径**——防止客户端用相对路径诱导执行工作区里的意外程序。

### 两棵注册表叠一棵（`:37`）

```python
class _SessionTools(ToolRegistry):
  """Read through to configured tools, including registrations made lazily by the SDK."""

  def get(self, name: str) -> Tool | None:
    if name in self.disabled_names:
      return None
    return self.base.get(name) or self.client.get(name)
```

`_SessionTools` 自己是一棵 `ToolRegistry`，但读的时候**穿透到两棵底层注册表**：先查 bot 原有工具，再查客户端临时工具。这样 SDK 后面懒注册的工具也能被看到（注释里那句"including registrations made lazily by the SDK"就是这么来的）。

`get_definitions()` 带缓存，并且**客户端工具不能覆盖同名的基础工具**：

```python
self._cached_definitions = base + [
  s for s in client
  if (n := self._schema_name(s)) not in self.disabled_names and not self.base.has(n)
]
```

基础工具排序在前（和主注册表缓存友好的约定一致，见[流程 6 Tools](../01-核心流程/06-Tools.md)）；同名客户端工具被丢弃，防止恶意客户端顶替内置工具。

### 生命周期绑定会话（`:69`）

```python
class SessionMCP:
  def __init__(self, bot: Nanobot, servers: list[object], cwd: Path) -> None:
    self.servers = client_servers(servers, cwd, bot.configured_mcp_server_names)
    registry = ToolRegistry()
    self.provider = MCPProvider(self.servers, registry)
    self.tools = _SessionTools(bot.tool_registry, registry)

  async def ready(self) -> ToolRegistry:
    await self.provider.connect()
    if self.provider.connected_server_names != self.servers.keys():
      raise RequestError.internal_error({"reason": "Could not connect to session MCP servers; check stderr"})
    return self.tools

  async def aclose(self) -> None:
    await self.provider.aclose()
```

连接后校验**实际连上的 server 集合和声明的完全一致**——少一个就报错，不静默降级。关闭会话时 `aclose()` 断掉这条会话的连接。

`resume_session()` 里还有一层（agent.py:89）：如果客户端递交的 MCP server 列表和旧的不一样，**先关掉旧连接再建新的**，且注释明确这条列表"是完整的，缺失即视为撤销"——撤销是显式语义，不是 bug。

## 七、v1 与 v2：同一个内核，两种线格式

| 维度 | v1（`v1.py`） | v2（`v2.py`，实验性） |
|---|---|---|
| 会话模型 | `NanobotAgent` 直接持有 task | 另有 `_Session` 记录 history / generation / 幂等键 |
| 流式更新 | `s.AgentMessageChunk`、`ToolCallStart` / `ToolCallProgress` | `AgentMessageChunk`、`SessionToolCallUpdate`、运行状态更新 |
| 取消 | cancel 当前 task | `generation += 1` **同时撤回排队中的 prompt** |
| 幂等 | 无 | `WirePrompt.idempotencyKey`（1–255 字符），重复 key 直接返回上次的 `message_id` |
| 重放 | 无 | `replayFrom: start` 把 history 全量重发 |
| MCP 校验 | 只在 `_session_setup` 校验 | 额外要求 stdio 命令绝对路径 |

v2 的幂等实现（`v2.py:141` 起，`prompt()` 方法 `:136`）值得看：

```python
generation = rec.generation
async with rec.changed:
  token = rec.waiting_keys.setdefault(key, object()) if key else None
  try:
    await rec.changed.wait_for(lambda: rec.turn is None or generation != rec.generation or (
      key is not None and (key in rec.keys or rec.waiting_keys.get(key) is not token)
    ))
    if generation != rec.generation or not rec.active:
      raise RequestError.request_cancelled()
    if key in rec.keys:
      return s.PromptResponse(message_id=rec.keys[key])
```

**同一个 `idempotencyKey` 第二次进来，直接返回第一次的 `message_id`，不会重跑一轮**。这在 IDE 场景很实用：客户端不确定上一轮请求有没有送达，重试一次是常态；没有幂等，重试就会重复花钱、重复改文件。

`generation` 是另一层：取消时自增，正在排队等插入的 prompt 会因为 generation 变了而被拒绝——**取消不只是打断当前轮，还撤回所有在排队的轮次**。

`server.py:60` 对 v2 还有专门分支：`session/prompt` 走 `WirePrompt.model_validate` 把 SDK alpha 之后新增的 `idempotencyKey` 接住；`session/new` / `session/resume` 遇到 `additionalDirectories` / `configOptions` / `systemPrompt` 直接拒绝——不支持的选项明确拒绝，不 silently ignore。

## 八、测试落点与二开视角

测试在 `test-suite/tests/acp/`：

| 测试文件 | 覆盖的行为 |
|---|---|
| `test_v1_stdio.py` | stdio 流真的能跑起来、会话之间互不串扰 |
| `test_v1_agent.py` | 会话准入校验、工具进度与非流式补发、 busy 会话取消后不复活 |
| `test_v2_protocol.py` | 版本协商矩阵（supported / requested → selected）、v2 全生命周期 |
| `test_session_mcp.py` | 信任开关、传输通告、server 校验、网络守卫仍在、会话工具的注册与清理 |

验证命令（在权威源码树下）：

```bash
python -m pytest test-suite/tests/acp -q
```

**二开时改哪里**：

- 想让编辑器多递一种工具传输 → 改 `client_servers()`，同时补 `test_session_mcp.py`；
- 想放开某个会话选项 → 同时改 `_session_setup()`、`v1.py` / `v2.py` 的参数签名和 `_Handshake` 的拒绝分支，三处必须一起动；
- 想加第三个协议版本 → `run_protocol()` 的 `supported` 列表 + `_Handshake.initialize()` 分支 + 一个新的适配器文件，**不要动 `agent.py`**。

**各实例怎么体现**：

- Finclaw 走的是"改内核缝"路线——它直接在 loop 里注入领域工具（见[实例 2 扩展与协议对接](../04-实例解读/02-扩展集成与协议对接.md)）；ACP 提供的是"不改内核、换接入面"的另一条路，两者正好构成对照。
- Nanopilot 自己实现了一套 WebSocket 帧协议（同上实例篇）；ACP 则说明**当协议由外部定义时，该把适配层放在哪里**——`v1.py` / `v2.py` 就是答案：线格式只活在适配器里，会话逻辑一行不改。

**接入链闭合**：[01 SDK](01-Python-SDK.md) → [02 WebSocket](02-WebSocket服务端协议.md) → [03 WebUI](03-WebUI浏览器工作台.md) → [04 ACP]：各路共用同一个 Nanobot 内核，差别只在"界面是谁的、协议是谁定的"。返回[总索引](../README.md)。
