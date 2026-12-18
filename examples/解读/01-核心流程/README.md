# 组一 · 核心流程（Core Flow 八环节）

> 本组逐一阐述官方 [architecture.md § Core Flow](../../../docs/architecture.md#core-flow) 的 Core Flow 图——一条消息在 nanobot 里从进到出的 8 个运行时环节。这是解读主线的第 1 组，讲"动态数据流"；静态代码组织见[组二](../02-代码领域/README.md)。返回[总索引](../README.md)。

按消息时间序，八环节串成一条链：

1. [01 Channel（消息入口）](01-Channel.md) — 外部平台 ↔ Inbound/Outbound
2. [02 MessageBus 入站](02-MessageBus入站.md) — InboundMessage 进队列
3. [03 AgentLoop（轮次编排）](03-AgentLoop.md) — 面向通道的一轮
4. [04 AgentRunner（对话循环）](04-AgentRunner.md) — 面向模型的循环
5. [05 Provider（LLM 后端）](05-Provider.md) — Runner 的左手法
6. [06 Tools（工具执行）](06-Tools.md) — Runner 的右手
7. [07 MessageBus 出站](07-MessageBus出站.md) — OutboundMessage 回平台
8. [08 State（旁路状态）](08-State.md) — Session/memory/hooks/skills/templates

八环节之外还有四篇专题（后台、入口、命令、目标）：

- [09 子代理与自动化](09-子代理与自动化.md) — 子代理委派 + cron/trigger/heartbeat，都是"绕过 Channel 直接注入总线"的入站扩展
- [10 入口与网关部署](10-入口与网关部署.md) — 四种入口 + Gateway 启动项、双端口、受管进程与系统服务
- [11 命令路由与斜杠指令](11-命令路由与斜杠指令.md) — `/` 命令在进 Loop **之前**被拦截改写，priority/exact/prefix 三层匹配、15 个核心命令、多语言
- [12 持续目标与 Goal 运行时](12-持续目标与Goal运行时.md) — `/goal` 创建的持续目标怎么跨轮推进、谁能改目标、执行策略怎么接续

**读法**：环节 ④⑤ 与 Runner 双向往返、⑥ 是 ④ 的左右手、⑧ 是 ③ 的旁路。⑨⑥ 是入站扩展、⑩ 是部署。⑪ 在环节 ③（command stage）之前——先看它再读 ③ 更顺；⑫ 承接 ⑪ 的 `/goal`，是跨轮的目标层。每篇都标了"流程链位置"、"源码落点"、"二开视角"，并用上一篇/下一篇咬合。

**入站前置读法**：若关心"用户敲的命令怎么变成模型看到的话"，按 [11 命令路由](11-命令路由与斜杠指令.md) → [03 AgentLoop 的 command stage](03-AgentLoop.md) → [12 目标运行时](12-持续目标与Goal运行时.md) 读。

**下一组 → [组二 代码领域](../02-代码领域/README.md)**：知道了运行时环节，看它们的代码按哪十二个领域落盘（含提示词模板、上下文来源、用量账本、安装更新四个新增专题）。
