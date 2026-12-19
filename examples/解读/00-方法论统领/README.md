# 组零 · 系统设计：nanobot 为什么这么设计

> 本组是解读集的"为什么"层——从整体上解读 nanobot 的设计逻辑：它为什么把 agent 做成"控制面 + 概率引擎"的分层结构，7-stage 状态机、工具能力标记、上下文压缩、checkpoint 恢复、安全边界这些机制如何连成一体。全部论点都用权威安装源码核对。返回[总索引](../README.md)。

## 为什么需要这一组

后四组分别讲运行时流程、代码领域、扩展缝、实战实例，但缺一个更高层的问题：**nanobot 为什么要这么设计？** 它的 7-stage 状态机、`read_only`/`concurrency_safe` 工具标记、分层上下文压缩、checkpoint 恢复、安全边界——单看每个机制都合理，但背后有一条统一逻辑：把一台概率引擎嵌进确定的工程流水线。

懂了这层，读后四组就是从"记机制"变成"认设计"。

## 内容一览（一条主线：控制面 + 可靠性）

| 篇 | 解读主题 | 落到 nanobot 的哪里 |
|---|---|---|
| [00 系统设计总览](00-系统设计总览.md) | 控制面六要素、外层管状态内层管意图、四类设计陷阱的规避 | 全局：架构 = 一套控制面 |
| [01 Loop 工程与收敛控制](01-Loop工程与收敛控制.md) | 循环内核、预算/恢复/停止、先怀疑管道再怀疑模型 | runner.py 状态机、loop.py |
| [02 约束治理与安全边界](02-约束治理与安全边界.md) | fail-closed、最小能力目录、物理门禁与审批 | tools/base.py、security/ |
| [03 上下文与记忆工程](03-上下文与记忆工程.md) | 唯一真相源、渐进加载、压缩、跨会话记忆、四类策略与失效缓解 | context.py、memory.py、context_governance.py |
| [04 可靠性工程](04-可靠性工程.md) | 降级容错、事件可观测、错误工程 | fallback_provider.py、events.py、tools/registry.py |
| [05 目标工程视角](05-目标工程视角.md) | 长期负责一件事：先定验收、单目标不变量、等待入状态、完成需验证、主动不扰人、唤醒与停止、反馈复利 | goal/、session/goal_state.py、cron/、triggers/、dream/heartbeat、memory（与 Loop 平级的独立维度） |
| [06 编码工艺与工程原则](06-编码工艺与工程原则.md) | 从源码归纳的编码纪律：单表驱动/复用阶梯/信任边界/干净工艺 | providers/registry.py、runtime_context.py、utils/atomic_file.py、runner.py |

**读法**：本组讲"道"，[组一](../01-核心流程/README.md)之后讲"术"。每篇都让各实例（Finclaw/Nanopilot/ScholarPilot）落回各自怎么体现这些设计原则。

**组零链闭合** → 交棒[组一 核心流程](../01-核心流程/README.md)：带着控制面的视角，看一条消息具体怎么流。
