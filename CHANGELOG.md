# CHANGELOG — nanobot-develop-skill

> 记录本技能本地自研内容的变更（解读集、SKILL.md 导航、examples 快照）。上游同步记录见 [SYNCLOG.md](./SYNCLOG.md)，不在本文件重复。

## CI 构建线与安装包工具链升级

- `.github/workflows/build.yml` 按 pyinstaller 技能的单一 uv 路径重构：以 `setup-uv` + `UV_PYTHON_DOWNLOADS=never` + 显式固定解释器建立 `.venv` 并校验完整副本 `python.exe`，替代全局 pip 安装；构建固定 `--distpath`/`--workpath`/`--specpath` 并在构建前清场。
- Inno Setup 改为官方 release 直链安装 7.1.1 并校验 SHA-256，用固定候选路径加 `Test-Path` 定位 `ISCC.exe`，移除递归全盘搜索；静默进度沿用 `-qp`（6.x/7.x 均有效），编译后输出安装包 SHA-256 并写入 nightly release notes。
- `actions/checkout`、`setup-python`、`upload-artifact`、`action-gh-release` 升级至 Node 24 兼容大版本，消除 Node 20 弃用告警；`setup-uv` 钉死精确 tag（仓库无浮动大版本 tag）；`.iss` 路径替换改为分条语句（pwsh 多行链式 `.Replace` 解析失败）；smoke 测试以 `try/finally` 强制回收进程并缩短失败等待；`README.md` 同步更新 CI 段。
- `installer/` 中的本地安装包由 CI/Release 的 nightly 资产直接下载（`scripts/download_installer.py --force`），与 CI 输出逐字节一致。

## 语义级校准：runtime-context 与 AgentLoop 装配

- [流程 3 改动 4](./examples/解读/01-核心流程/03-AgentLoop.md) 按安装版 `1cf27f6` 改写：runtime context 已从 `ContextBuilder._RUNTIME_CONTEXT_TAG` 文本前缀迁移到 `runtime_context.py` 的 `RUNTIME_CONTEXT_MESSAGE_META` 元数据与 `append_runtime_context` / `detach_runtime_context` 机制，示例代码同步更新。
- [领域 2 轮次编排](./examples/解读/02-代码领域/02-轮次编排.md) 组件表补齐 `cron_service`、`local_trigger_store`、`runtime_event_publisher`、`execution_policy`、`_recovery_admission` 五项现行 `AgentLoop` 字段。

## 全语料校准：失效符号与测试落点

- 以安装版 `1cf27f6` 与 `test-suite/tests/` 为基准，对解读集全部文档做符号、路径、端点、锚点与测试落点审计，修正真实失效项：`AutomationTurnCoordinator` / `OUTBOUND_META_AGENT_UI` 常量、已合并的 `test_context_prompt_cache.py` / `test_context_source_hook.py` / `test_runtime_context.py` → `test_context_builder.py`、`test_llm_usage_context.py` → `test_llm_usage_store.py`、`test_goal_permission.py` → `test_mid_turn_goal.py`、`test_websocket_application_boundary.py` → `test_remote_instances.py`，以及更新子系统已拆并的 5 个测试文件映射。

## 对齐安装版 1cf27f6：手机配对源码落点与运行时准入

- 依据本机安装版 `_internal/nanobot` 与上游 `HKUDS/nanobot` `1cf27f6`，把 [WebUI 篇](./examples/解读/05-接入与集成/03-WebUI浏览器工作台.md) §五与 [Web API 篇](./examples/解读/05-接入与集成/05-Web-API源码解读.md) §3.6 升级为源码级：补 `webui/mobile_pairing.py` 的 `MobileDeviceStore` / `MobilePairingHTTP`、`/api/mobile/*` 端点与 `cli/mobile.py` 命令落点，移除「待同版本安装源码」临时口径。
- [领域 12 安装更新与迁移](./examples/解读/02-代码领域/12-安装更新与迁移.md) 新增 §十七「可选特性与运行时准入」，覆盖 `optional_features.py`、`runtime_admission.py::RuntimeAdmission` 与 `triggers/local_runner.py` 的维护期门禁接线。

## 代理弱网同步加固与跨进程缓存

- `sync_upstream.py` 的 `_download_via_gh_fast` 在检测到 `HTTPS_PROXY` 时让位给 `curl.exe`，避免纯代理环境下 `gh_fast` 顶 IP 直连挂死；`DOWNLOAD_TIMEOUT` 收敛为单通道上限，`curl` 显式设置 `--connect-timeout` 与 `--max-time`，失败仅在文件存在时清理。
- `download_tarball` 新增 `TARBALL_DISK_CACHE` 磁盘级解包缓存（按 `repo + sha` 建目录、`.ok` 标记），跨进程重试直接复用，不再重复下载同一 tarball；进程内 `_TARBALL_EXTRACT_CACHE` 保留。
- `compare_changes` 在 GitHub compare 清单触顶时改由 `_compare_via_trees` 对 old/new 全树 blob sha 求差，不再把截断误判为「compare 不可用」，仍由 `sync_incremental` 的 `INCR_MAX_FILES` 决定是否回退全量。
- 配套 `github/github-access/scripts/gh_fast.py` 的 `_proxy_for` / `_open_conn` / `_try_hosts` 支持 HTTP CONNECT 隧道并跳过顶 IP 直连，代理环境下单连接下载可正常工作。

## 上游大版本对齐（docs / .agent / tests / conftest）

- **官方文档与指南收缩**：上游删除 `architecture.md`、`development.md`、`channel-package-guide.md`、`update-protocol.md`、`releasing.md`、`ci.md` 等文档，`.agent/` 仅保留 `navigation.md`（Code and test map）。`SKILL.md`、`README.md` 与解读集全面改引 `concepts.md`、`providers.md`、`configuration.md`、`webui.md`、`navigation.md` 与 `test-suite/README.md`；台账结构锚点同步改指 `navigation.md` 的现行标题。
- **测试快照与 conftest**：`test-suite/conftest.py` 按上游重拉（`image_dimensions` → `media_metadata`、`sessions.project_history` → `sessions._store.project_history`、`append_transcript_object` 归属 `agent.session_helpers` 等），台账 `file_blob_sha` 锚点与 SYNCLOG 同步更新；`test-suite/README.md` 清理已删测试并补入新增测试契约。
- **源码级解读核验**：修正 `_assemble_outbound` → `_prepare_outbound`/`TurnDelivery`、`drain_inputs` → `_drain_session_inputs`、`INTERNAL_CONTINUATION_META` → `internal_continuation_meta()` 等过期符号；补充 `utils/media_metadata.py` / `utils/video_dimensions.py` 的媒体尺寸探测说明；清除残留行号与不稳定计数，修正断链与锚点。

## 安装包聊天平台定制

- **CI 定制聊天平台**：`build.yml` clone 后移除 linear/mattermost/napcat/signal/whatsapp_agent/whatsapp 目录、pip 预装飞书/钉钉/企微/微信/QQ/Telegram 的运行依赖，新增 Verify channel customization 步骤断言"5删6留 + 依赖可 import"；`Nanobot.spec` 的 `_hidden` 排除被删 channel、`_hidden_channels` 补 6 平台依赖子模块（qq 实际 import 名为 `botpy` 非 `qq_botpy`）。

## 案例融入正文

- **解读集案例呈现方式重构**：删去各篇独立的「各实例怎么体现/各实例覆盖」小节（原多为突兀罗列），把四案例的源码佐证融入正文对应机制段落——以例为证（如 Channel 篇用 Nanopilot 反向利用印证发现机制、Tool 篇用四种注册法印证注册路径、可靠性篇用四案例印证三套机制）。低关联的「各实例均未用 MCP」等直接删除；同步重排受影响的节号、修正交叉引用与标题粘连。

## 同步提速：接入 gh_fast

- `sync_upstream.py` 的 `download_tarball()` 在 codeload 通道优先复用 github 技能的 `gh_fast.py`（松耦合定位：环境变量 `GH_FAST_PY` → 同级 user_skills/github/...，找不到则降级原 curl 链；纯标准库、退出码+JSON 契约）。gh_fast 做延迟择优 IP + 分段 + 换线，实测同一 codeload tarball 从默认 28–134 KB/s 提到 0.42 MB/s；SYNCLOG 通道名记为 `gh_fast` 便于溯源。

## installer 分段自愈加固

- `download_installer.py` 新增 `_clean_all_stale_segments()`，在 main 所有入口(含 `--list`)最前无条件清理上次被强杀遗留的 `.exe.part/.partN/.part.tmp`——断点续传的段文件在正常/异常路径都会清，但进程被 SIGKILL 时 cleanup 没机会跑；本次加固确保任何后续调用先自愈、不残留。实测造 4 种残留跑 `--list` 全清、主 exe 完好。

## 技能审查：provider 裁剪知识缺口

- **06-Tools 篇补「web_search 的 provider 链与裁剪连锁影响」**：源码级记 provider 选择链（`_effective_provider`/`SEARCH_PROVIDER_OPTIONS`/`WebSearchConfig` 默认/十余处 DDG fallback）+ 砍依赖必须同步改配置默认值与 fallback 的教训（本次裁 primp 后 `No module named primp` 的根因），并强调改后须实测 `execute()` 而非只看启动；四案例视角说明该经验主要作用于打包裁剪场景。

## 修复裁剪后搜索报错

- **问题**：卸载 primp 后 web.py 仍默认/fallback 到 duckduckgo（`web_config.py` 默认 provider=duckduckgo、11 处 fallback、`_effective_provider` 两处回退），检索时 `_search_duckduckgo` → `import primp` 报 ModuleNotFoundError，用户实测"搜索网页失败"。
- **修复**：新增 `scripts/patch_search_provider.py`，构建期（clone 上游后、打包前）把默认/fallback 搜索后端从 duckduckgo 改为 keenable（无需 key 的 `/public` 端点，国内实测可达且返回真实结果，nanobot 原生支持）；patch 幂等、改前核验锚点、改后核验无残留。CI 加 Patch 步骤 + Verify slimming 断言（确认 web.py/web_config.py 无 ddgs 残留）。实测 patch 后 `WebSearchTool.execute` 返回真实结果、effective provider=keenable。补第 3 条规则：已有配置显式写 `provider=duckduckgo` 时 `_refresh_config()` 会覆盖默认值，需在 `_effective_provider` 内把 duckduckgo 规范化为 keenable——否则用户实测仍报 `No module named primp`；实测显式 ddgs 配置现已规范化为 keenable 且搜索成功。

## 构建裁剪：setuptools 与 primp

- **spec excludes 加 `setuptools`/`_distutils_hack`**：源码级核实 nanobot 零引用、唯一 import 者 `cffi._shimmed_dist_utils` 仅在 CFFI 运行时编译路径触发（冻结包用预编译 `_cffi_backend.pyd`、不触发），其余模块仅 docstring 提及；排除安全。
- **build.yml 卸载 primp**：primp(约 9MB Rust 原生扩展)是 ddgs 的 HTTP 客户端，实测 ddgs 全部引擎在国内超时/连接被拒、不可用；卸载后 `ddgs.exceptions` 仍可 import（web.py 顶层依赖不崩），仅 DDG 后端降级不可用，其余搜索 provider 不受影响。ddgs 本身保留（web.py 顶层硬 import，排除会崩）。
- **CI 新增 Verify slimming 断言**：确认 primp/setuptools 实体目录移除、`cryptography`/`_cffi_backend` 保留；Smoke test 启动成功间接验证 PYZ 内 cffi/ddgs 完好。

## 知识分层补充与 installer 自愈

- **03 上下文与记忆工程 §二 补「记忆范围分层」**：源码级归纳 `dream.md` 的五层写入地图（SOUL/USER/MEMORY/wiki/skills 按作用域）、两条边界原则（常驻极少、成熟标签同范围流动）、四案例实证（Finclaw 领域事实提层 / ScholarPilot wiki 索引分层 / Nanopilot 客户端底线 / QuantNodes `topic-quant-dream.md` 在 wiki 层自建主题页）。
- **download_installer.py 自愈修复**：`_clean_stale()` 原来只按 `suffix=='.part'` 清理，漏掉下载中断遗留的 `.part0/.partN` 编号分段；改为复用 `_clean_segments()` 的前缀族 glob 清理。实测造 part0/part3 后 `--auto` 能自愈清掉、主 exe 不受影响。

## 恢复官方聊天平台原样

- **撤销聊天平台定制**：按用户决定，不再对官方聊天平台界面与功能做修改。`build.yml` 与 `Nanobot.spec` 回退到定制前基线，移除"删 5 平台（Linear/Mattermost/NapCat/Signal/WhatsApp）+ 预置 6 平台依赖 + spec 排除/hiddenimports/collect_all + Verify 断言"的全部改动，恢复官方原样（所有平台由用户自行按需启用）。此前平台定制与体积/依赖分析保留为历史记录。

## 仓库门面重写

- **GitHub 仓库描述与 README 重写**：聚焦技能的具体内容与用途——描述改为"使用与开发技能：知识对齐、六层源码研读、测试驱动实施、交付排障；随附源码级解读集与 Windows 安装包构建线"；README 按一条主线工作流（安装对齐→六层研读→TDD 实施→交付排障）组织，随附资源融入各阶段、删去并行速查表、易变数字改非数字表述。

## 编码工艺专题

- **00 组新增独立篇 `06-编码工艺与工程原则.md`**：从权威安装源码归纳四条编码纪律——单张可 grep 表驱动（`PROVIDERS` 表）、复用阶梯（省略→仓库已有→stdlib→已有包→最小代码）、信任边界（untrusted→干净错误 + `runtime_context` 方括号转义 + `utils/atomic_file.py` 原子写）、干净工艺（类型注解/`@dataclass(slots=True)`/深层路径局部绑定/可 grep 命名）；与约束治理/可靠性工程以链接衔接不重复，四案例实质体现。更新 00 组 README 篇表与总索引按符号定位。

## Prompt Engineering 完善

- **09 提示词模板与软约束面篇补三块源码级纵深**：① 渲染引擎"决定五：前缀稳定"——稳定区（identity/bootstrap/tool_contract）在前、易变区（项目路径）在后，为 provider prompt cache 让路（源码 `context.py` + `test_context_prompt_cache.py` 断言）；② 软约束封装边界——`runtime_context.py` 的 `RUNTIME_CONTEXT_TAG` + `webui_quote_runtime_context` 把 `[`/`]` 转义成 `[`/`]` 防闭合标记注入（对应 `test_webui_quote_cannot_close_the_runtime_context_envelope`）；③ §十二补 ScholarPilot（扩展点加领域提示）/QuantNodes（轻量字符串替换渲染 + 库级消费两层边界）两案例。

## 其他组补齐 QuantNodes

- **本体篇实质体现第四案例**：在 SDK 篇（库级消费门面 `Nanobot.from_config`）、Tools 篇（工具注入 Registry + `_filter_tools`/`SDKCaptureHook`）、可靠性篇（延迟导入降级 `NanobotNotInstalled`）、入口部署篇（单进程共存）、子代理自动化篇（`register_system_job` 叠加领域 cron）、安装更新篇（`[agent]` optional extra）、WS 协议篇（配置化开启 channel）、Web API 篇、约束治理篇（领域权限规则引擎）、上下文记忆篇（`QuantDreamHook` 领域记忆）各补一条源码级做法。
- **节号规范化**：Tools 篇新增节与 AgentLoop 篇"六点五"改为规范序号，同步修正全解读集对"流程 3 第七节→第八节"的引用。

## 引入 QuantNodes 案例

- **新增路线 D（库级消费）**：QuantNodes 作为第四个 example 纳入（manifest `example-quantnodes`，`subpath=QuantNodes/agent` 裁剪只同步解读核心，gitignore 排除不入库）。解读集确立"二开四路线"框架（A fork / B 协议 / C vendor 内嵌 / D 库级消费），组四 6 篇 + 总索引 + 系统设计总览/Tool/配置等本体篇均实质体现 QuantNodes（`Nanobot.from_config()` 门面、17 工具注入 Registry、配置映射、延迟导入降级、请求上下文取会话）。

## 同步目录不入库

- **三案例目录移出仓库**：按约定"纳入上游同步跟踪的文件夹不上传仓库、由用户安装后 Agent 同步补全"，把 `examples/ScholarPilot/`、`examples/Finclaw/`、`examples/Nanopilot/` 加入 `.gitignore` 并从 git 索引移除（本地文件保留不动、manifest 同步源不受影响）。自研 `examples/解读/` 仍跟踪。

## 架构原则强调

- **00-系统设计总览 §三 补「架构风格：模块化单体与四条代码组织原则」**：源码级强调模块化（顶层包按职责切、gateway 用 `asyncio.gather` 单进程并发而非微服务）、模块边界内聚（session 存储收在 `session/`）、依赖方向主流单向（`agent/`→`session/config`，诚实标注 `session/webui_*` 投影模块的少量反向 import 与 TYPE_CHECKING 例外）、关注点分离（意图/状态分工 + 7-stage）。

## 核实修正

- **Finclaw UI 表述**：核实源码后修正——Finclaw fork 的旧版 nanobot 没有 `webui/`、`web/` 目录（只有 WhatsApp WebSocket bridge 与报告 HTML 模板），不存在"改 UI/改 WebUI API"这回事。05/06 篇相应措辞从"未改 WebUI"改为"那版没有 WebUI"。

## 同步跟踪与 WebUI 解读

- **manifest 纳入三个二开案例源**：`example-scholarpilot`（`qq1069730908/ScholarPilot`）、`example-nanopilot`（`chengyongru/Nanopilot`）、`example-finclaw`（`martinpmm/Finclaw`），均 `subpath=""` 整仓跟踪、`pinned_sha` 为各自 HEAD；实测 `--check` 全绿、改旧 pin 能精确报"有更新"、零 `.git` 混入。此前误判 Finclaw 无公开上游（仅凭 SECURITY.md 的 `your-org/finclaw` 占位），经用户纠正后查实其真实上游为 `martinpmm/Finclaw`（本地快照与其 `b33b5dc` README 逐字一致），已补齐纳入。
- **解读集 05-接入与集成新增两篇独立专题**：`05-Web-API源码解读.md`（aiohttp 非 FastAPI、`GatewayHTTPHandler.dispatch()` 集中手工分派、四种鉴权、按 settings/webui/sessions/media/workspaces 分类逐端点列方法/路径/响应，明确排除 signal/msteams 的同名外部 API；官方文档只讲 WebSocket 协议，本篇是 HTTP 业务端点增量）、`06-改界面-外壳式二开.md`（非侵入三层、`#root` 注入点、`LocalClientAssets` 白名单、fasthtml 服务端外壳 vs pywebview 原生窗口两形态与实测坑）。03-WebUI 篇的 §七/§八 相应收敛为指向两篇的指针。

## 上游同步脚本

- **`scripts/sync_upstream.py` token 后备**：会话未 export token 时，gh api 匿名请求在弱网下反复重试直至超时（实测 300s/600s 超时、`--force` 直接失败）。脚本新增 `_ensure_gh_token()`——环境无 `GH_TOKEN`/`GITHUB_TOKEN` 时从用户环境变量 `HKCU\Environment\GH_TOKEN` 补入进程环境（gh CLI 子进程继承），已有 token 不覆盖，非 Windows/读取失败静默跳过，不硬编码任何凭据。实测：无 token 会话下 `--check` 2 秒返回、`--ensure` 124 秒跑完三路增量（failed: 无）。

## 解读集体系化（examples/解读）

- **WebUI 外壳式二开知识落地**：SKILL.md 第三层补"外壳式 UI 二开"导航（把 `web/dist/` 当黑盒、外部反向代理原样托管、`#root` 外注入；边界是仅外围 UI），详细四点（注入点与 hash 路由、`LocalClientAssets` 静态白名单、必须代理的 `/api|/webui/bootstrap|/webui/terminal|/ws` 端点、`proxy_routes` 前缀剥离语义）就近补进自研解读集 `examples/解读/05-接入与集成/03-WebUI浏览器工作台.md §七`。`development-guide/` 属上游同步派生目录，已从早前误写中逐字节恢复原文、未留改动。

- 将 `examples/README.md` 与符号速查表合并为 `examples/解读/README.md`，形成"总索引 + 按问题定位 + 按符号定位 + 容易混淆辨析"的单一入口，不再单列速查文件。
- 解读集按专题划分为递进的组，组间、文件间、内容块间以语义化链接咬合成链，每组有 README 收口。
- Loop 相关专题深化到源码级：内核 while、调度层与执行层、7-stage、收敛与恢复、并发/取消、hook 生命周期、薄 Loop 厚控制面；所有论点落到权威安装源码的真实符号与调用链。
- 方法论内容按主题归位到各专题的"方法论视角"节，不再单列；描述文档规模的易变数字不写入正文。
- 三案例（Finclaw、Nanopilot、ScholarPilot）在各专题中实质体现各自怎么改/怎么接/怎么交付。

## 案例快照

- 纳入 ScholarPilot 作为源码 fork 深度定制（vendor 内嵌 + 扩展包 + 自研前端）案例；其克隆自带的 `.git` 不入仓（`.gitignore` 增 `**/.git/` 规则），`wiki/upstream/` 模板资源完整保留。

## 导航与结构

- SKILL.md 的解读集入口改为指向 `examples/解读/README.md`，并说明以官方架构/概念/开发/SDK/WebSocket/WebUI 文档为骨架。
- `.gitignore` 增嵌套 `.git/` 排除规则，避免克隆快照的元数据误入仓库。
