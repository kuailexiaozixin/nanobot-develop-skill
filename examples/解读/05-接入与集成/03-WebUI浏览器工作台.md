# WebUI 浏览器工作台：协议最完整的官方客户端（源码级）

> **接入与集成 · WebUI 浏览器工作台**。路线三的"另一面"：WebUI 既是给用户用的浏览器工作台，也是 [02 WebSocket 协议](02-WebSocket服务端协议.md) **最完整的官方参考客户端**。对二开的价值不在 UI 操作，而在它怎么把三大接入面串成一个宿主、怎么处理 workspace 边界与共享访问。**源码级**——依据权威安装源码 `webui/` 与 [webui.md](../../../docs/webui.md)。返回[组五 README](README.md)。

## 一、定位：WebUI 是 gateway 的宿主界面

`nanobot webui` 自动起 gateway 并打开浏览器工作台（默认 `http://127.0.0.1:8765`，[webui.md](../../../docs/webui.md#open-the-webui)）。它和另外两条路线的关系：

- SDK 是进程内库、WebSocket 是线上协议；
- WebUI 是**跑在 gateway 上的官方客户端**，把协议的全套能力（多会话、流式、推理、附件、apps/skills/automations）用浏览器呈现出来。

所以想给自己的客户端对齐协议，WebUI 是最好的参照——它用的就是[WebSocket 服务端协议](02-WebSocket服务端协议.md)那套完整事件，而不是 Nanopilot 的旧四事件子集。

## 二、客户端契约：能力协商与版本对齐

`webui/client_contract.py` 定义 `BINARY_ATTACHMENTS_CAPABILITY = "webui.attachments.binary.v1"`——WebUI 通过能力字符串与网关协商附件协议，对应 `ready` 帧里的 `upload` 字段（见[02 篇第四节](02-WebSocket服务端协议.md#四token-认证与签发)）。

**版本对齐是硬约束**：[webui.md](../../../docs/webui.md) 与 [websocket.md](../../../docs/websocket.md) 反复强调"WebUI/TUI 要和 gateway 一起更新"——跨版本组合可能能跑，但"协议检查通过 ≠ 所有功能可用"。这给二开的启示：**协议能力是协商出来的，客户端不能假设服务端支持某个事件/上传方式**，要看 `ready` 的广告字段。

## 三、会话组织：topics / panes / 临时会话 / 分叉

WebUI 的会话模型直接映射到 WebSocket typed envelope：

- **topics 与 panes**（[webui.md Topics and Panes](../../../docs/webui.md#topics-and-panes)）：一个 topic 可拆多个 pane 并行对比；对应协议的 `new_chat`/`attach` 多会话复用。
- **临时会话**：`new_temporary_chat` envelope，仅认证 WebUI 可用，连接私有、回 `attached` 带 `temporary:true`（源码 `webui/temporary_chats.py`）。
- **分叉**：`fork_chat` envelope 在指定用户消息前做非破坏性分叉，源码 `webui/forking.py` 的 `handle_webui_fork_chat()`——失败时发 `fork_chat_failed` 协议错误。**这些正是 [02 篇](02-WebSocket服务端协议.md) typed envelope 的官方实现**。

## 四、Workspace 与 Access：边界在宿主侧落地

[webui.md Workspace and Access](../../../docs/webui.md#workspace-and-access) 讲 WebUI 能访问哪些文件——源码落点是 `security/workspace_access.py` 的 `WorkspaceScope`（见[领域 7](../02-代码领域/07-安全边界.md)）。`webui/attachments.py`、`file_preview.py`、`channel_history.py` 都接 `WorkspaceScope` 做路径校验。

**共享访问与 LAN**（[webui.md Sharing Access / LAN Access](../../../docs/webui.md#sharing-access)）：WebUI 默认只绑本机；对外共享要走认证 + `allowFrom` + TLS，而不是简单改监听地址。这是"宿主把网络边界做进配置、不靠用户小心"的又一例。

## 五、快捷操作与手机配对：文档新增的两项宿主能力

上游 [webui.md § Keyboard shortcuts](../../../docs/webui.md#keyboard-shortcuts) 与 [webui.md § Pair a phone](../../../docs/webui.md#pair-a-phone) 在 `1cf27f6` 同步中新增。两节分别补上「交互护栏」与「设备授权」两块，均不改变 WebSocket 线协议。

**键盘快捷键**（[webui.md § Keyboard shortcuts](../../../docs/webui.md#keyboard-shortcuts)）：`?`（非输入框）、`Cmd/Ctrl+/`（输入中）或 **More → Keyboard shortcuts** 打开；`Cmd/Ctrl+K` 后输入 `>` 进入命令列表，只列当前视图可用命令，`↑`/`↓` 选择、`Enter` 执行、`Esc` 关闭。`Alt+↑/↓` 切同项目 topic，加 `Shift` 切 pane；`Cmd/Ctrl+Shift+E` 仅归档当前 topic；`F8` 聚焦最新可操作通知。当前 pane 有草稿时，切换/归档快捷键保持禁用（即使焦点移开），编辑已发消息也须先重发或取消才能通过命令列表切换——**草稿态即护栏**，与第二节的能力协商、第四节的网络边界同构，宿主把「别让用户误丢输入」做进交互而非靠提示。

**手机配对**（[webui.md § Pair a phone](../../../docs/webui.md#pair-a-phone)）：配对**不改变监听地址、不重启网关、不提供中继**。可信 LAN 可直连私有 IPv4 / IPv6 唯一本地地址（如 `http://192.168.1.5:8765`，要求网关已在该地址监听；HTTP/WS 明文传送凭证与对话）；公网地址、域名或代理须走 [gateway TLS](../../../docs/websocket.md#tlsssl) 或本地 HTTPS 反代（如 Tailscale Serve），保留 public host 并为 HTTP/WS 设置 `X-Forwarded-Proto: https`，必要时把 `channels.websocket.publicWsUrl` 配成公开 `wss://` 地址。流程：**Settings → Devices → Connect phone** 扫一次性码（5 分钟内有效），仅本人刚扫码才选 **Allow**（45 秒或码过期即失效），手机即获 WebUI 全部访问（含对话与设置）；从 **Devices** 移除即断连，需重新配对。也可 `nanobot mobile pair --host https://your-host` 在终端批准；带 `--no-wait` 或管道输出时改到 **Settings → Devices** 批准。

**与第四节/API 篇的边界**：手机配对是「设备授权」，不是多用户账号——WebUI 仍是单实例管理员工作台（[webui.md § Sharing Access](../../../docs/webui.md#sharing-access)）；它与 [05 Web API 篇](05-Web-API源码解读.md) §3.2 的 `/api/settings/pairing` 系列（channel 侧配对）是两回事，不可混用。

**源码落点（安装版 `1cf27f6`）**：手机配对由 `webui/mobile_pairing.py` 实现——`MobileDeviceStore`（`start_pair` / `cancel_pair` / `request_pair` / `approve_pair` / `finish_pair` / `verify_device` / `revoke_device` / `delete_device`）持久化设备与待配邀请；`_DEFAULT_PAIR_TTL_S = 300`、`_MAX_PENDING_PAIRS = 8`、`_MAX_DEVICES = 64`；邀请载荷为 `PAIRING_CODE_PREFIX = "nbmp1."` 与 `PAIRING_URI_SCHEME = "nanobot://pair"`，设备凭证走 `DEVICE_ID_HEADER` / `DEVICE_SECRET_HEADER` 两请求头。`MobilePairingHTTP` 处理 `POST /api/mobile/pair/redeem`（`_wait_for_approval` 以 0.4s 轮询长连等待批准，`_is_rate_limited` 300s 内 20 次失败限流，`http_utils.py` 的 `mobile_transport_allowed` 在非本地地址强制 HTTPS）；`webui/gateway_services.py` 将其单独分派，不走 `GatewayHTTPHandler` 的无体请求分派。CLI 侧 `cli/mobile.py` 的 `pair_mobile` / `list_devices` / `revoke_device` 对应 `nanobot mobile pair|list|revoke`（`--no-qr` 打印配对码、`--no-wait` 非交互输出、`--ttl` 60–900），用 `render_terminal_qr` 渲染终端二维码，HTTP 明文地址会先提示并需交互确认。快捷键指南与命令面板落在编译后的 `web/dist/` 前端产物，Python 侧不维护快捷键表——这与[06 改界面·外壳式二开](06-改界面-外壳式二开.md)"把 `web/dist/` 当黑盒"的口径一致。

## 六、Apps / Skills / Automations：三大扩展面的图形入口

WebUI 把 nanobot 的三类扩展做成可视化面板（[webui.md](../../../docs/webui.md#apps)）：

- **Apps**：Agent Plugin / CLI Apps 的启用与管理（对应[拓展 4](../03-扩展类型/04-Agent-Plugin.md)、[拓展 7](../03-扩展类型/07-CLI-App.md)）；
- **Skills**：技能的启停/安装/查看，从 skills.sh 与 SkillHub 双 provider 装（对应[拓展 6](../03-扩展类型/06-Skill.md)）；
- **Automations**：定时任务与后台自动化（对应[流程 9](../01-核心流程/09-子代理与自动化.md)）。

**要点**：这些面板不是新能力，而是把前几组讲的扩展点做成 GUI——WebUI 是"扩展面的呈现层"。

## 七、可观测：activity / 预览 / 失败提示

[webui.md Activity, Previews, and Subtasks](../../../docs/webui.md#activity-previews-and-subtasks) 对应协议的观测事件：上下文用量、文件/图表预览、模型失败提示（`turn_end outcome:failed`）、委派子任务——把[组零·可靠性](../00-方法论统领/04-可靠性工程.md)的 `EventSink` 事件流渲染成人能看的界面。源码 `webui/context_observer.py`、`active_dialogue_feed.py`（后者发 `access_denied` 事件）。

## 八、延伸：Web API 与改界面

本篇定位是"WebUI 作为协议最完整的官方客户端"，聚焦它**是什么、怎么把能力串成宿主**。两个更深入的主题已独立成篇：

- **Web UI 背后的 HTTP 业务 API**（aiohttp + `GatewayHTTPHandler` 手工分派、逐端点的方法/路径/鉴权/响应）→ [05 Web API 源码解读](05-Web-API源码解读.md)。官方文档只讲了 WebSocket 协议与 token，没有系统讲 `/api/*` 业务端点，该篇是源码级增量。
- **如何在不碰 nanobot 本体的前提下改界面**（外壳式二开、非侵入三层、fasthtml/pywebview 两形态）→ [06 改界面·外壳式二开](06-改界面-外壳式二开.md)。

- **Finclaw（源码 fork）**：它 fork 的旧版不含当前 WebUI 的 typed envelope/二进制附件/能力协商——若二开需要图形界面，得整体跟进 WebUI 前端（`web/dist/`）与 `webui/` 后端协议代码，代价高于纯后端工具注入。
- **Nanopilot（外部客户端）**：它是"WebUI 的极简替代品"——只实现了侧栏 + 快捷问答 + 旧四事件。要对齐 WebUI 的完整体验，缺口正是[02 篇](02-WebSocket服务端协议.md)列的那些事件与 typed envelope。WebUI 在这里是**Nanopilot 进阶的参照蓝图**。
- **ScholarPilot（vendor 深改）**：它不替代 WebUI，而是**把 WebUI 改造成科研工作台**——在 vendor 的 `webui/` 里自建 `figure_api.py`/`figure_host.py`/`library_wiki.py`/`demo_quota.py` 等接口，多阶段 Docker 构建把 React `dist/` 拷进 `nanobot/web/dist/`（见[实例 5](../04-实例解读/05-交付与升级.md)）。它是"WebUI 作为宿主、在此之上长出新界面"的完整范例。

**接入链**：[02 WebSocket 协议](02-WebSocket服务端协议.md) → [03 WebUI] → [04 ACP](04-ACP协议接入.md)：各接入路线解读完毕，回到[总索引](../README.md)。
