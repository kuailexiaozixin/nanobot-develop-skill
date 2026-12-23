# 组二 · 代码领域（Main Files 六 Area）

> 本组逐一阐述 nanobot 运行时代码按职责的静态切分（依据 [navigation.md](../../../development-guide/navigation.md) 的「Code and test map」与 [concepts.md](../../../docs/concepts.md) 的 Main Building Blocks）。本组讲"静态代码 + 测试落点"，并把 Config/Paths、Memory/Sessions、Context Budgets、Loop vs Runner 等深度机制融入对应篇。返回[总索引](../README.md)。

承接[组一 核心流程](../01-核心流程/README.md)，六个领域与八环节一一映射：

1. [01 消息事件与队列](01-消息事件与队列.md) — `bus/events.py`、`queue.py`（对应流程 ②⑦）
2. [02 轮次编排](02-轮次编排.md) — `agent/loop.py`（对应流程 ③，含 Loop vs Runner 边界）
3. [03 模型工具对话循环](03-模型工具对话循环.md) — `agent/runner.py`（对应流程 ④⑤⑥，含 Context Budgets）
4. [04 上下文构建](04-上下文构建.md) — `agent/context.py`（含 Agent-owned vs Project context）
5. [05 会话存储与压缩](05-会话存储与压缩.md) — `session/manager.py`（双历史模型）
6. [06 长期记忆与 Dream](06-长期记忆与Dream.md) — `agent/memory.py`、`dream.py`（存储表）

六 Area 之外还有九篇横切专题：

- [07 安全边界](07-安全边界.md) — workspace scope / shell / SSRF / 安装租约 / channel 访问控制五类边界的源码落点
- [08 配置与路径体系](08-配置与路径体系.md) — schema/loader/paths 三文件、默认路径表、env 替换、agent-owned vs project workspace
- [09 提示词模板与软约束面](09-提示词模板与软约束面.md) — `templates/agent/` 模板群 + 引导文件、`render_template()`、工作区提示词覆盖；硬门禁之外的"软约束"怎么落地
- [10 上下文来源与图谱](10-上下文来源与图谱.md) — `record_source()` 记账、`PromptSourcesEvent`、`ContextNode`/`ContextEdge` 图谱、Markdown 引用解析
- [11 用量账本与成本观测](11-用量账本与成本观测.md) — SQLite `llm_calls` 表、`LLMCallRecord`、数据保留与清洗
- [12 安装更新与迁移](12-安装更新与迁移.md) — UpdatePlan / ReleaseFeed / 安装锁 / 回执 / 备份 / 恢复 / 交接的完整更新子系统
- [13 执行层与沙箱隔离](13-执行层与沙箱隔离.md) — bwrap/seatbelt 双沙箱、启动器来源校验、进程树托管、长命令会话、文件与 HTTP 执行的四道闸
- [14 会话恢复与长时运行](14-会话恢复与长时运行.md) — runtime_checkpoint / pending followup / 副作用不重放 / WebUI 恢复状态机 / 归档与图谱压缩
- [15 上下文治理与预算](15-上下文治理与预算.md) — ContextGovernor 净化管线 / input_budget 预算模型 / 压力下分层压缩 / provider 原生压缩对账 / write-select-compress-isolate 四类策略

**读法**：每篇给源码文件、关键符号、测试落点、二开落点，首尾咬合。排障分流：路由/session/workspace/outbound → 领域 2；provider/工具/流式/迭代上限 → 领域 3；提示词/软约束 → 领域 9；上下文溯源自查 → 领域 10；成本与用量 → 领域 11；装不上/更新失败 → 领域 12；命令执行被拦/沙箱问题 → 领域 13；进程中断/任务接不上/追加消息丢失 → 领域 14；上下文超限/工具结果爆窗/摘要压缩 → 领域 15。

**按层次读**：⑥ 之前先读 [09 提示词模板](09-提示词模板与软约束面.md)（软约束从哪来）与 [10 上下文来源](10-上下文来源与图谱.md)（上下文从哪来）——它们解释了 ④ 装配的两头。

**主线交棒 → [组三 扩展类型](../03-扩展类型/README.md)**：知道了代码落盘，看哪些位置允许外部插入。
