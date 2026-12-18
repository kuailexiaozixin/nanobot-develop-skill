# 组四 · 实例解读（四条二开路线）

> 本组是解读主线的收尾——用各真实实例（[Finclaw](../../Finclaw/) 源码 fork、[Nanopilot](../../Nanopilot/) 外部客户端、[ScholarPilot](../../ScholarPilot/) vendor 内嵌深改、[QuantNodes](../../QuantNodes/) 库级消费）把前面各组的机制落到实战。只留"怎么改/怎么接/怎么交付/怎么嵌"的实用内容。返回[总索引](../README.md)。

承接[组三 扩展类型](../03-扩展类型/README.md)，实例篇串成一条实战链，每篇都覆盖四条路线：

1. [01 路线的骨架](01-架构与工程骨架.md) — fork 继承 / 客户端三入口 / vendor 内嵌 / 库级消费门面
2. [02 扩展与协议对接](02-扩展集成与协议对接.md) — 工具注入 / 线协议契约 / 扩展点叠加 / SDK 注入工具
3. [03 安全与认证](03-安全与认证.md) — 配置命名空间 / 网络 DOM 边界 / CLI-App 信任源 / 请求上下文取会话
4. [04 数据与状态](04-数据与状态.md) — 领域数据记忆 / 会话流式状态 / 科研知识库 / 领域状态外置
5. [05 交付与升级](05-交付与升级.md) — 各套流程 + 交付形态 + 升级代价
6. [06 方法论精要](06-方法论精要.md) — 回望贯穿全程的工程方法

**四条路线速查**：

| 项目 | 路线 | 改造/对接面 | 用的拓展点 | 交付形态 |
|---|---|---|---|---|
| Finclaw | A · 源码 fork | 源码树改名（loop/context/schema/skills） | Tool + Skill | Python 包 / Docker |
| Nanopilot | B · 外部客户端 | WebSocket 协议 + token 端点 | 无（纯协议） | 浏览器扩展 `dist/` |
| ScholarPilot | C · vendor 内嵌深改 | vendor 保留原包名 + webui 加科研接口 + 扩展包 + React | CLI App + Tool + Hook + webui | Docker Compose |
| QuantNodes | D · 库级消费 | `Nanobot.from_config()` 门面 + 注入量化工具 + 配置映射 | Tool（注入 Registry）+ Skill + SDK stream | pip extra / 单进程 |

**选择判据**：改 agent 能力/人格走 A；改入口/呈现且不想碰内核走 B；既要用内核能力又要深度定制界面、愿维护 vendor 跟随上游走 C；**现有 Python 系统只想嵌一个 agent、复用上游全部能力而不碰其源码走 D**。耦合度 B < D < A ≈ C，定制深度 C > A > B，接入成本 D 最低（pip 依赖即可）。

解读链到此闭合，回到[总索引](../README.md)。
