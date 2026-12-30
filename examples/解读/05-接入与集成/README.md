# 组五 · 接入与集成：把 nanobot 接进外部系统

> 本组是解读集的"接入面"层——前面四组讲 nanobot 内部怎么运转、怎么改，本组讲**外部系统怎么用它**。nanobot 对外提供四条接入路线，对应三份官方文档（[python-sdk.md](../../../docs/python-sdk.md)、[websocket.md § Wire Protocol](../../../docs/websocket.md#wire-protocol)、[webui.md § Overview](../../../docs/webui.md#overview)）加一套外部协议（ACP）。全部用权威安装源码核对。返回[总索引](../README.md)。

## 四条接入路线

| 路线 | 面向谁 | 契约 | 源码 |
|---|---|---|---|
| Python SDK（进程内嵌入） | Python 程序把 agent 嵌进自己进程 | `Nanobot` facade + `sdk/` | `nanobot.py`、`sdk/` |
| WebSocket 服务端 | 任意语言客户端（Web/CLI/脚本） | JSON 帧协议 + token 认证 | `channels/websocket/` |
| WebUI 浏览器工作台 | 终端用户在浏览器操作 | HTTP + WebSocket 宿主 | `webui/` |
| ACP（编辑器 agent 后端） | IDE / 编辑器插件把 nanobot 当后端 | 外部定义的 ACP 协议 + stdio + 客户端 MCP | `acp/`、`cli/commands.py` |

**和前四组的关系**：[组四实例解读](../04-实例解读/README.md)里的 Nanopilot 走的是路线二（当时它只对接了旧版四事件协议）；本组把**服务端完整协议**讲全，并补充其余路线——各条路合起来，才是"二开之外，集成"的全貌。前三条界面由 nanobot 侧负责，ACP 的界面是别人的。

## 接入路线一览

| 篇 | 解读主题 | 落到源码 |
|---|---|---|
| [01 Python SDK：进程内嵌入](01-Python-SDK.md) | facade、run/stream、RunResult/StreamEvent、三个 client、SDKStreamingHook | `nanobot.py`、`sdk/{clients,runtime,streaming,types}.py` |
| [02 WebSocket 服务端协议](02-WebSocket服务端协议.md) | 完整线协议、token 签发、多会话复用、二进制附件、与 Nanopilot 旧协议对照 | `channels/websocket/`、[docs/websocket.md](../../../docs/websocket.md) |
| [03 WebUI 浏览器工作台](03-WebUI浏览器工作台.md) | topics/panes、workspace/access、apps/skills/automations、共享访问与 LAN、键盘快捷键与手机配对 | `webui/`、[docs/webui.md](../../../docs/webui.md) |
| [04 ACP 协议接入](04-ACP协议接入.md) | stdio 接入、v1/v2 握手协商、`_Handshake` 安全加固、会话准入、客户端 MCP、幂等与取消 | `acp/{server,agent,v1,v2,session_mcp}.py`、`cli/commands.py` |
| [05 Web API 源码解读](05-Web-API源码解读.md) | aiohttp 非 FastAPI、`GatewayHTTPHandler` 集中手工分派、四种鉴权、逐端点清单（settings/webui/sessions/media/workspaces） | `webui/ws_http.py`、`settings_routes.py`、`automation_routes.py` |
| [06 改界面·外壳式二开](06-改界面-外壳式二开.md) | 非侵入三层、`#root` 注入点、静态白名单、fasthtml/pywebview 两形态、实测坑 | `web/dist/index.html`、`webui/local_client_assets.py`、`cli/webui_support.py` |

**读法**：各路线平级，按你要接的面选读。每篇都给真实符号、协议字段、并以实例佐证各形态（Finclaw 继承 SDK 底座、Nanopilot 走 WebSocket 路线）。想接编辑器面板读 ACP 篇前，建议先看[实例 2 协议对接](../04-实例解读/02-扩展集成与协议对接.md)里"谁定义协议"的判据。

**主线闭合**：本组是解读链末端，收束回到[总索引](../README.md)。完整符号反查见[总索引·按符号定位](../README.md#按符号定位倒着找符号--篇)。
