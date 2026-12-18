# CHANGELOG — nanobot-develop-skill

> 记录本技能本地自研内容的变更（解读集、SKILL.md 导航、examples 快照）。上游同步记录见 [SYNCLOG.md](./SYNCLOG.md)，不在本文件重复。

## 同步跟踪与 WebUI 解读

- **manifest 纳入两个二开案例源**：`example-scholarpilot`（repo `qq1069730908/ScholarPilot`）、`example-nanopilot`（repo `chengyongru/Nanopilot`），`subpath=""` 整仓跟踪、`pinned_sha` 为各自 HEAD；实测 `--check` 全绿、改旧 pin 能精确报"有更新"、强制同步幂等且零 `.git` 混入。Finclaw 无公开上游仓库（SECURITY.md 为 `your-org/finclaw` 占位），不纳入同步。
- **解读集 05-接入与集成/03-WebUI 篇补两节**：§六点五讲实现骨架——WebUI 用 **aiohttp**（非 FastAPI，全树无 fastapi import/无 OpenAPI），API 由 `GatewayHTTPHandler.dispatch()` 集中手工分派 + 子模块 dispatch，端点按 `/api/settings|webui|sessions|media|workspaces|v1` 分类；官方改造途径只有 Apps/Skills/Plugin/CLI-App 与外观主题，无前端源码、无改界面结构的官方通道。§七补"非侵入"三层定性（文件/后端/运行时零侵入）与反向代理改 HTML（nginx sub_filter/Caddy）↔ fasthtml Python 实现版的类比。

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
