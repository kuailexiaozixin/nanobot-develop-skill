# Web API 源码级解读：aiohttp + 集中手工分派

> **接入与集成 · Web API**。官方文档 [websocket.md](../../../docs/websocket.md) 讲的是 WebSocket 线协议、token 签发、二进制附件上传，[webui.md](../../../docs/webui.md) 讲的是界面操作；**它们都没有系统讲 WebUI 背后那批 `/api/*` HTTP 业务端点**。本篇补这块：依据权威安装源码 `webui/ws_http.py`、`webui/settings_routes.py`、`webui/automation_routes.py` 等，逐端点讲方法、路径、鉴权、响应，是官方文档之外的增量。返回[组五 README](README.md) 与 [WebUI 篇](03-WebUI浏览器工作台.md)。

## 一、框架与分派：不是 FastAPI，是 aiohttp 手工路由

先看"这些 API 是怎么来的"。权威安装源码全树**没有任何 `import fastapi`**、没有 OpenAPI/Swagger 自动路由（文档站的 `nanobot.wiki/docs` 是产品文档不是 API 文档）。WebUI 的 HTTP 层建立在 **aiohttp** 上——`webui/gateway_services.py`、`channels/websocket/attachment_http.py`、`binary_http.py` 都 `from aiohttp import web`，用的是 aiohttp 的 `web.Request` / `web.FileResponse` / `web.Response`。

但 nanobot **没有用 aiohttp 的装饰器路由表**（`@routes.get(...)` 那套）。所有 HTTP 请求先进 `webui/ws_http.py` 的 `GatewayHTTPHandler`，由它统一分派：

```
请求 → GatewayHTTPHandler.dispatch()
     → _dispatch_resolved() 逐个 got == "/api/..." 比对
     → 委派给 settings_routes / automation_routes / _dispatch_session_routes /
       _dispatch_media_routes / _dispatch_misc_routes
     → 都没匹配且 got.startswith("/api/") → 404 "API route not found"
```

`dispatch()` 开头做三件事：① `_parse_request_path(request.path)` 解析路径；② 标记 `_nanobot_trusted_proxy_authenticated`（可信代理请求，后面鉴权用）；③ 若命中 `_is_webui_mutation_path` 直接返回 405（"WebUI mutations require an authenticated WebSocket"）——**写操作不走裸 HTTP，要经鉴权后的 WebSocket 命令路由**。整个调用套在 `bus.admission.activity()` 上下文里（网关更新验证期间抛 503）。

这条链路的含义：**API 清单不在一张路由表里，而是散在 `dispatch_resolved` 的各分支与各子模块的 `dispatch` 方法里**。要找全端点，得按前缀逐模块读——下面按功能分类整理。

## 二、鉴权：四种判定 + 本地限定

理解每个端点前，先理解统一鉴权（散落在 `ws_http.py`）：

| 判定 | 源码 | 含义 |
|---|---|---|
| `check_api_token(request)` | 先看 `_nanobot_trusted_proxy_authenticated`，否则 `self.tokens.check_api_token(request)` | 常规 API token；可信代理已认证则放行 |
| `_allow_local_access(connection, headers)` | 要求 `config.host` 是 loopback + 本地浏览器请求 + Origin 为空或 loopback | 防公网/反向代理获得本机桌面或 SSH 能力 |
| `_issue_route_secret_matches(headers, secret)` | 比对配置里的 `token_issue_secret`（无则用 `token`） | token 签发与 bootstrap 的密钥校验 |
| `_is_trusted_proxy_authenticated_request(...)` | `dispatch` 开头标记 | 可信代理透传认证 |

配套安全点：`/api/*` 未匹配**绝不回退到 SPA**（明确 404，防 API 路径被前端吞掉）；`/webui/bootstrap` 默认 **localhost-only**（非本地浏览器且无密钥 → 403），`_handle_bootstrap` 里 terminal_probe 只探能力、不分配凭证。token 签发的上限、TTL 见官方 [websocket.md § Token Issuance](../../../docs/websocket.md#token-issuance)（本篇不重复）。

## 三、端点清单（按功能分类，源码级）

下面每个端点给出处理函数名与所在模块，鉴权标"token"= 走 `check_api_token`，"local"= 额外要 `_allow_local_access`，"secret"= `_issue_route_secret_matches`。

### 3.1 网关状态与引导（根级 + 命令）

| 方法 | 路径 | 处理 | 鉴权 | 响应 |
|---|---|---|---|---|
| GET | `/webui/bootstrap` | `_handle_bootstrap` | secret 或 localhost | gateway 身份/config/capability 快照；`terminal_probe` 模式只返回身份 |
| GET | `/webui/terminal` | 同上 `terminal_probe=True` | 同上 | 终端能力探测 |
| POST | `<tokenIssuePath>`（配置） | `_handle_token_issue` | secret | 一次性 WS token；超上限 429、secret 空仅告警 |
| GET | `/api/commands` | `_handle_commands` | token | 可用斜杠命令清单 |
| GET | `/api/sessions` | `_handle_sessions_list` | token | 会话列表 |

### 3.2 设置与 provider（`settings_routes.py`）

这是端点最多的一类。`settings_routes.dispatch()` 读、`dispatch_mutation` 写；`is_mutation_path` 判定写操作必须走 WebSocket。读类：`/api/settings`（含 usage/pairing/mcp-oauth/status）、`/api/settings/pairing`、`/api/settings/mcp-oauth/status`、`/api/settings/cli-apps`、`/api/settings/mcp-presets`。写类（都要鉴权 + local 判定，见 `_LOCAL_BROWSER_ACTIONS`）典型端点：

- provider：`/api/settings/provider/create|update|test|oauth-login|oauth-login/complete|oauth-logout`、`/api/settings/model-configurations/create|update|delete|migrate`、`/api/settings/model/probe`、`/api/settings/provider-models`、`/api/settings/model-api`
- MCP：`/api/settings/mcp-presets/enable|disable|remove|reconnect|test|proxy|sign-out|custom|import|tools`、`/api/settings/mcp-oauth/start|complete|cancel`
- 通道与配对：`/api/settings/channels/configure|validate`、`/api/settings/channels/<channel>/connect/<action>`（action∈start/poll/cancel）、`/api/settings/pairing/approve|deny`
- 系统：`/api/settings/update`、`nanobot-update/plan|plan/create|job|job/prepare|execute|settle|retry|channel`、`version-check`、`runtime-config/update`、`network-safety/update`、`sandbox/check`、`image-generation/update`、`transcription/update`、`web-search/update`、`cli-apps/install|update|uninstall|test`、`nanobot-features/enable|disable`
- 背景图（在 ws_http 而非 settings_routes）：`/api/settings/background` 返回 PNG binary、`/api/settings/background-style` 返回 JSON；两者都要 token，且 `no-store`

### 3.3 WebUI 专用（侧栏 / 技能 / 自动化 / 恢复）

| 方法 | 路径 | 处理 | 说明 |
|---|---|---|---|
| GET | `/api/webui/sidebar-state` | `_handle_webui_sidebar_state` | 侧栏折叠/展开状态 |
| GET | `/api/webui/skills`、`/search`、`/trending`、`/trends`、详情正则 `_SKILL_DETAIL_RE` | `_handle_webui_skills*` | 技能列表/搜索/趋势/详情 |
| GET | `/api/webui/automations`、`/counts`、`/result`、`/chats` | `automation_routes.dispatch_read` | 自动化任务、计数、结果、关联会话 |
| GET | `/api/webui/recovery/{op}` | `_mutate_recovery`/读 | 恢复操作 |
| GET | `/api/webui/local-document` | `ws_http.py` 的 `/api/webui/local-document` 读分支 | local + secret 双判定，凭 `X-Nanobot-Document` ticket 换真实文档路径 |
| WS-mutation | `skills/install|update|delete`、`subagents/promote|cancel`、`workspaces/favorite|resolve-project`、`sidebar-state/update`、`star_prompt/claim|dismiss` | `dispatch_webui_mutation` 的 `_DIRECT_MUTATIONS` 与 `_mutate_star_prompt` | 经鉴权 WebSocket 的 allowlist 动作，非裸 HTTP |

### 3.4 会话 / 媒体 / 工作区 / 检索

- `/api/sessions`（列表）、`/api/sessions/<key>/webui-thread/prompts`（`_SESSION_PROMPTS_RE`，线程提示词）
- `/api/session-search`（`session_search.py`）、`/api/search`（全文检索）、`/api/link-preview`（`link_preview.py`）
- `/api/media/`、`/api/media/local/`（`remote_proxy.py`，媒体代理）
- `/api/workspaces`、`/api/workspaces/directories`，写操作 favorite/resolve-project 走 WS mutation
- `/api/remote-instances`（token + local 双判定；`?check=<uuid>` 校验特定实例）、`/api/remote-instances/<id>`

### 3.5 二进制附件上传（websocket 模块）

`channels/websocket/attachment_http.py` 定义 `UPLOAD_PATH = "/api/attachments"`：POST 上传，靠 `ready` 帧 `upload` 对象里的**短时 capability token**（非一次性握手 token、非 API token）鉴权；反向代理须转发 `POST /api/attachments` 及其 authorization 头，且不对其开公网 CORS。这块的协议语义官方 [websocket.md § Binary attachments](../../../docs/websocket.md#binary-attachments-webui-and-tui) 已讲，本篇只点出它是 HTTP 层的一员。

### 3.6 手机配对：`/api/mobile/*` 与设备鉴权（源码级）

手机配对的 HTTP 面与 §3.2 的 settings 路由分离，源码落点 `webui/mobile_pairing.py`、`webui/gateway_services.py`、`webui/ws_http.py`：

| 方法 | 路径 / 动作 | 处理 | 鉴权与约束 |
| --- | --- | --- | --- |
| GET | `/api/mobile/devices`（`MOBILE_DEVICES_PATH`） | `ws_http.py::_read_mobile_devices` | `check_api_token`；`snapshot()` 返回 devices/pending_pairs/can_manage/pairing_origin，非 owner 或无管理权限时 `pending_pairs` 置空 |
| WS-mutation | `mobile_devices` → `pair_start` / `pair_approve` / `pair_cancel` / `delete` | `ws_http.py::_mutate_mobile_devices` | `is_device` 拒绝；须 `_mobile_allowed` 或 `_is_local_browser_request`；分别调 `start_pair` / `approve_pair` / `cancel_pair` / `delete_device` + `sign_out_devices` |
| POST | `/api/mobile/pair/redeem`（`MOBILE_PAIR_REDEEM_PATH`） | `gateway_services.py` 分派给 `MobilePairingHTTP.handle` | 带 JSON body（≤ `_REDEEM_BODY_MAX_BYTES`）；`mobile_transport_allowed`（非本地强制 HTTPS）、`_is_rate_limited`（300s/20 次失败）、`_wait_for_approval` 0.4s 长轮询等待 `finish_pair`，批准后下发设备密钥 |
| 已配对设备请求 | — | `ws_http.py` 调 `MobileDeviceStore.verify_device` | `DEVICE_ID_HEADER` (`X-Nanobot-Device-Id`) + `DEVICE_SECRET_HEADER` (`X-Nanobot-Device-Secret`) |

`MobileDeviceStore` 的邀请常量：`PAIRING_CODE_PREFIX = "nbmp1."`、`PAIRING_URI_SCHEME = "nanobot://pair"`、`_DEFAULT_PAIR_TTL_S = 300`（CLI `--ttl` 60–900）、`_MAX_PENDING_PAIRS = 8`、`_MAX_DEVICES = 64`；CLI `cli/mobile.py` 的 `pair_mobile` / `list_devices` / `revoke_device`（`nanobot mobile pair|list|revoke`）复用同一 store，公网用 `channels.websocket.publicWsUrl` 配公开 `wss://` 地址并按本文 §二 走 TLS 与可信代理边界。

**与 §3.2 的区分**：`/api/settings/pairing`、`/api/settings/pairing/approve|deny` 属于 channel 侧配对（见[流程 1](../01-核心流程/01-Channel.md)的 `is_allowed` / 白名单）；手机配对是 **WebUI 设备授权**，二者不是同一套端点或语义。同批新增的 [webui.md § Keyboard shortcuts](../../../docs/webui.md#keyboard-shortcuts) 属纯前端交互（`web/dist/`），不新增 HTTP 端点。

## 四、明确排除：不是 WebUI 服务端 API

源码里还有几组同名但**不属于 WebUI 服务端**的 `/api/*`，避免混淆：
- `/api/v1/check`、`/api/v1/rpc`（`channels/signal/runtime.py`）——signal 渠道**调用外部服务**的路径；
- `/api/messages`（`channels/msteams/`）——msteams 渠道的 webhook 入口；
- `/api/v4/*`（某 channel 客户端）——渠道侧对第三方 API 的调用。

它们出现在源码里只是字符串相同，不是 `GatewayHTTPHandler` 分派的 WebUI API。

## 五、二开落点

- **加读端点**：在 `_dispatch_resolved` 或对应 `_dispatch_*_routes` 加 `got == "..."` 分支，走 `check_api_token`，返回 `_http_json_response`；
- **加写端点**：不要开裸 HTTP 写路由——注册进 `dispatch_webui_mutation` 的 allowlist，让前端经鉴权 WebSocket 调用（`_is_webui_mutation_path` 会把裸 HTTP 写路径挡成 405）；
- **本地敏感操作**：务必叠加 `_allow_local_access`，否则公网 WebUI 可能触达本机能力；
- **端到端验证**：新增端点先过 `test_webui_http*.py` 体系（见[拓展 9 测试与验证](../03-扩展类型/09-测试与验证.md)）。

**各实例**：Finclaw 那版 nanobot 根本没有 WebUI（无 `webui/`、`web/`，只有 WhatsApp 的 WebSocket bridge 与报告 HTML 模板），因此没有 WebUI API 可改——它聚焦工具层；Nanopilot 是客户端、只用协议事件不碰服务端 API；ScholarPilot 在 vendor 里自建了科研 API（`webui/figure_api.py` 等，见[实例·扩展对接](../04-实例解读/02-扩展集成与协议对接.md)）——展示了"在 vendor 深改路线里加自有 HTTP API"怎么做。 QuantNodes 则**完全复用上游 HTTP API 不自建**——它配出上游 WebSocket channel（连带 WebUI SPA host），自己只在 FastAPI 侧做业务接口；说明库级消费路线下这套 API 是"开箱即用"的，无需像 ScholarPilot 那样在 vendor 里加工。

**Web API 链**：[02 WebSocket 协议](02-WebSocket服务端协议.md)（线协议+token）→ [03 WebUI 篇](03-WebUI浏览器工作台.md)（宿主客户端）→ 本篇（HTTP 业务 API）→ [改界面·外壳式二开](06-改界面-外壳式二开.md)（如何代理这些端点）。
