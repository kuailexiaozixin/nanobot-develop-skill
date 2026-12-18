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

## 五、Apps / Skills / Automations：三大扩展面的图形入口

WebUI 把 nanobot 的三类扩展做成可视化面板（[webui.md](../../../docs/webui.md#apps)）：

- **Apps**：Agent Plugin / CLI Apps 的启用与管理（对应[拓展 4](../03-扩展类型/04-Agent-Plugin.md)、[拓展 7](../03-扩展类型/07-CLI-App.md)）；
- **Skills**：技能的启停/安装/查看，从 skills.sh 与 SkillHub 双 provider 装（对应[拓展 6](../03-扩展类型/06-Skill.md)）；
- **Automations**：定时任务与后台自动化（对应[流程 9](../01-核心流程/09-子代理与自动化.md)）。

**要点**：这些面板不是新能力，而是把前几组讲的扩展点做成 GUI——WebUI 是"扩展面的呈现层"。

## 六、可观测：activity / 预览 / 失败提示

[webui.md Activity, Previews, and Subtasks](../../../docs/webui.md#activity-previews-and-subtasks) 对应协议的观测事件：上下文用量、文件/图表预览、模型失败提示（`turn_end outcome:failed`）、委派子任务——把[组零·可靠性](../00-方法论统领/04-可靠性工程.md)的 `EventSink` 事件流渲染成人能看的界面。源码 `webui/context_observer.py`、`active_dialogue_feed.py`（后者发 `access_denied` 事件）。

## 六点五、实现骨架：aiohttp + 手工 API 分派 + 官方改造途径

理解"怎么改 WebUI"，要先看清它**不是什么**、**是什么**。

**不是 FastAPI**：权威安装源码全树没有任何 `import fastapi`、没有 OpenAPI/Swagger 自动生成路由（搜索 `openapi`/`swagger` 无命中，文档站的 `nanobot.wiki/docs` 不是 API 文档）。WebUI 的 HTTP 层是 **aiohttp**——`webui/gateway_services.py`、`channels/websocket/attachment_http.py`、`binary_http.py` 都 `from aiohttp import web`，用的是 aiohttp 的 `web.Request`/`web.FileResponse`。

**API 怎么开发**：核心是 `webui/ws_http.py` 的 `GatewayHTTPHandler`（`:381`），它不走框架装饰器路由，而是**集中手工分派**：`dispatch()`（`:486`）按方法与路径判断，普通读路由用 `got == "/api/..."` 逐个比对，`settings_routes`、`automation_routes` 等子模块各自 `dispatch`/`dispatch_mutation` 承接一大类（`:524/:603/:615`），媒体/远程实例等又有独立处理器（`_read_remote_instances` `:652`、`_dispatch_session_routes` `:857`）。所以 API 清单散在各 webui 模块，而非一张 route 表。按路径前缀看，这些端点大致分为：`/api/settings/*`（最多，含 provider/model/MCP/skills/pairing/usage/theme 等设置变更）、`/api/webui/*`（sidebar/skills/automations/recovery/star-prompt）、`/api/sessions/*`、`/api/media/*`、`/api/workspaces/*`、`/api/v1/*`（技能搜索/下载）、`/api/search`、`/api/commands` 等；另有根级 `/webui/bootstrap`、`/webui/terminal` 与 WebSocket `/ws`（见 §七第3点）。无 FastAPI 的代价是**没有自动参数校验与 OpenAPI 文档**，好处是零额外依赖、路径与鉴权完全自控。

**官方提供哪些改造途径**：nanobot 官方**没有**提供"改 Vite 前端源码再编译"的公开指南——安装版的 `web/` 下只有编译产物 `dist/`，没有 Vite 源码。官方支持的扩展是通过 WebUI 的 **Apps / Skills** 页面（[concepts.md Apps, Plugins, and Skills](../../../docs/concepts.md#apps-plugins-and-skills)）：Agent Plugin（打包 skill/MCP）、Skill（`SKILL.md` 可复用指令）、MCP server（外部工具）、CLI App（本地命令适配器）——这些改的是 agent 能力，不是界面本身。界面层官方只给**外观设置**：Settings → Appearance 的 System/Light/Dark 主题、阅读字号、活动/差异详略，以及自定义背景图（PNG/JPEG/WebP ≤ 6 MiB，存本浏览器，见 [webui.md Appearance](../../../docs/webui.md#settings)）。也就是说：**想改界面结构（加菜单/改布局）官方无通道**，这正是 §七外壳式二开与[pywebview/fasthtml 外壳](../../../README.md)要解决的问题——在非侵入前提下从产物外部注入 DOM，而不等官方开放前端源码。

**任务3的类比——反向代理改 HTML 与 fasthtml 实现**：nginx `sub_filter` / Caddy 的 `rewrite` 是"服务端反向代理时改写上游响应体"的经典手法（如把 `<head>` 前插入一段脚本/CSS）；fasthtml 外壳是这套思路的 **Python 实现版**：它用 `fast_app(routes=[Mount('/assets', StaticFiles(dist/assets))])` 原样托管 `dist/`，用 `@rt('/')` 读 `index.html`、在 `#root` 外插入菜单 DOM 后返回（等价于 sub_filter 的响应体改写），用 `proxy_routes` 把 `/api`/`/webui`/`/ws` 转发到 nanobot 后端。差别是 nginx/Caddy 是 C 写的通用代理、改写靠配置正则；fasthtml 版是 Python 代码、改写靠 DOM 字符串操作，且能顺带用 Starlette 的静态文件/鉴权能力。`fasthtml-skill` 的 fasthtml-skill 的 `references/05-coding/fasthtml-fastapi.md`「混合前端」节有完整骨架与 `proxy_routes` 前缀语义（详见 §七第4点）。

## 七、外壳式 UI 二开：把编译产物当黑盒

前六节讲 WebUI 内部机制。还有一种低耦合二开：**只想加导航/菜单/品牌外框、不想卷入 Vite 构建**时，把 `web/dist/` 当黑盒、用外部反向代理原样托管，在 `index.html` 的 `#root` 外注入 DOM。边界：仅适合外围 UI；改 React 内部行为仍需改源码重编译。

**非侵入性（本方案的核心价值）**：fasthtml 服务端外壳与 pywebview 原生窗口两种形态都**不侵入 nanobot 本体**，分三层看——① **文件层**：`web/dist/` 与 nanobot 源码零改动，更新覆盖产物后外壳依旧有效；② **后端层**：不改动 gateway/API/WS 实现，请求要么经代理转发、要么由原生窗口直达；③ **运行时层**：只在外围附加一个 HTTP 服务或桌面窗口进程，不注入 nanobot 进程、不改其配置。与路线 A（源码 fork 改内核）、路线 C（vendor 深改）相比，这是唯一"上游怎么更新都不影响改造"的形态——代价是只能改外围 UI，动 React 内部仍需回到改源码重编译。落实这套做法有四个源码事实（均可在权威安装版核对）：

1. **注入点与 hash 路由**：`web/dist/index.html` 的 `<div id="root">` 是 React `createRoot(#root)` 唯一挂载点（内含 startup-shell 骨架屏）；`#root` 外 DOM 稳定、不被覆盖，菜单插在 `<body>` 内 `#root` 之前即可。hash 路由 `#/new`（新建对话）、`#/chat/*`、`#/settings`、`#/overview`、`#/temporary`、`#/remote` 可复用原生导航。

2. **静态安全基线**：`webui/local_client_assets.py` 的 `LocalClientAssets` 只放行 `_ROOT_FILES`（index.html/manifest.json/asset-manifest.json/sw.js/notification.wav/favicon.ico/robots.txt）与 `_HASHED_ASSET` 正则匹配的 `assets/` 哈希文件，防路径穿越、自动 `.gz`，注释明确"远程数据不得替换可执行前端代码"。外部托管 `web/dist/` 须复刻这份白名单，否则引入安全回归。

3. **必须代理的端点**：前端启动不只请求 `/api/*`，还有根级 `/webui/bootstrap`（localhost-only、按 `channels.websocket.tokenIssueSecret` 鉴权）与 `/webui/terminal`，外加 WebSocket `/ws`。只代理 `/api` 会让 React 报"无法连接 / bootstrap failed"。带 `bootstrapSecret` 的登录 URL 形如 `http://<host>/#/?bootstrapSecret=<secret>`（构造见 `cli/webui_support.py` 的 `_webui_browser_url`，secret 取自 `webui_bootstrap_secret`）。

4. **代理前缀语义**：若用 `fasthtml.proxy.proxy_routes(prefix, target)`，它把 `prefix/path` 重写为 `target/path`（前缀被替换、不保留），故 target 要带原前缀：`/api`→`BACKEND/api`、`/webui`→`BACKEND/webui`、`/ws`→`BACKEND`。

**两种外壳形态取舍**：同样是"产物外包一层"，fasthtml 是**服务端外壳**——另起 HTTP 服务（如 `fast_app(pico=False, routes=[Mount('/assets', StaticFiles(...))])` 挂静态、`@rt('/')` 返回注入 DOM 的 HTML），用 `proxy_routes` 转发 `/api`/`/webui`/`/ws`，适合需要浏览器/多端访问的场景；pywebview 是**原生桌面外壳**——`webview.create_window(title, url=<后端 URL>)` 直接让窗口访问 WebUI（请求天然直达、无需自建代理），在 `window.events.loaded` 后 `evaluate_js` 往 `#root` 外插菜单，`window.dom` 可读回几何验证，适合打包成桌面应用。两者的注入点（`createRoot(#root)` 外）、自动登录（带 `bootstrapSecret` 的 URL）与静态安全基线完全相同，差别只在"壳是 HTTP 服务还是原生窗口"。实测注意：pywebview `webview.start(private_mode=True)` 会在 cwd 误建字面量 `%SystemDrive%/ProgramData/...` 空目录（库行为），需在脚本结束清理；注入时机要等 loaded 后短暂延时（`threading.Timer`），避免 React 首帧未稳。

这条路线正是 ScholarPilot 之外的又一种 UI 二开形态：ScholarPilot 是"在 vendor 源码里深改"，外壳式是"在产物外面包一层"——两者取舍见[实例 1](../04-实例解读/01-架构与工程骨架.md)的路线表。

## 八、各实例怎么体现

- **Finclaw（源码 fork）**：它 fork 的旧版不含当前 WebUI 的 typed envelope/二进制附件/能力协商——若二开需要图形界面，得整体跟进 WebUI 前端（`web/dist/`）与 `webui/` 后端协议代码，代价高于纯后端工具注入。
- **Nanopilot（外部客户端）**：它是"WebUI 的极简替代品"——只实现了侧栏 + 快捷问答 + 旧四事件。要对齐 WebUI 的完整体验，缺口正是[02 篇](02-WebSocket服务端协议.md)列的那些事件与 typed envelope。WebUI 在这里是**Nanopilot 进阶的参照蓝图**。
- **ScholarPilot（vendor 深改）**：它不替代 WebUI，而是**把 WebUI 改造成科研工作台**——在 vendor 的 `webui/` 里自建 `figure_api.py`/`figure_host.py`/`library_wiki.py`/`demo_quota.py` 等接口，多阶段 Docker 构建把 React `dist/` 拷进 `nanobot/web/dist/`（见[实例 5](../04-实例解读/05-交付与升级.md)）。它是"WebUI 作为宿主、在此之上长出新界面"的完整范例。

**接入链**：[02 WebSocket 协议](02-WebSocket服务端协议.md) → [03 WebUI] → [04 ACP](04-ACP协议接入.md)：各接入路线解读完毕，回到[总索引](../README.md)。
