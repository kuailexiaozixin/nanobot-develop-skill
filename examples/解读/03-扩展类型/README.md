# 组三 · 扩展类型（Extension Points）

> 本组逐一阐述官方 [architecture.md](../../../docs/architecture.md) 的 Extension Points 表——nanobot 允许外部插入的缝，共 7 种。这是主线第 3 组，讲"怎么扩展"，并把 Providers/Channels/Tools/Security/Testing 章节融入对应篇。返回[总索引](../README.md)。

承接[组二 代码领域](../02-代码领域/README.md)，七种拓展点串成一条链：

1. [01 Provider](01-Provider.md) — `ProviderSpec` + schema 字段
2. [02 Channel](02-Channel.md) — `ChannelPlugin` + 自包含包 + Gateway/WebUI
3. [03 Tool](03-Tool.md) — `agent/tools/` + 契约 + 安全边界
4. [04 Agent Plugin](04-Agent-Plugin.md) — `<workspace>/plugins/` v1 包
5. [05 MCP](05-MCP.md) — `tools.mcpServers` + 应用层基础设施
6. [06 Skill](06-Skill.md) — 四种投放途径
7. [07 CLI App](07-CLI-App.md) — CLI Apps catalog + Testing/Verification
8. [08 Transcription Provider](08-Transcription-Provider.md) — `audio/transcription_registry.py` + `providers/transcription.py` 两层（[development.md § Adding a Transcription Provider](../../../docs/development.md#adding-a-transcription-provider) 的独立转写后端）

交付质量专题：

- [09 测试与验证](09-测试与验证.md) — 按改动面选最小验证、测试套件的依赖层次组织、二开实例的正反经验

**数量核对**：用户口径提到"8 种"。本地与上游 [architecture.md § Extension Points](../../../docs/architecture.md#extension-points) 的扩展点表均为 **7 种**，本技能 SKILL.md 正文也称"七个一等扩展点"。常见的"8"来自把 Skill 的四种投放途径（`.agents/skills/`、`workspace/skills/`、Agent Plugin 打包、内置 `nanobot/skills/`）与扩展类型混算——它们在原文里同属 Skill **一种**扩展点的四条路径。本篇按原文 7 种逐一阐述，不虚构第 8 种。第 8 篇 [Transcription Provider](08-Transcription-Provider.md) 是 [development.md § Adding a Transcription Provider](../../../docs/development.md#adding-a-transcription-provider) 另列的转写后端——它是独立于 Extension Points 表的可插拔能力（走 `transcription_registry` 而非 `ProviderSpec.request_apis`），编号 08 只为排序，不代表它是 [architecture.md](../../../docs/architecture.md) 扩展点表的第 8 种。

**下一组 → [组四 实例解读](../04-实例解读/README.md)**：知道了理论上的缝，看两个真实实例怎么选用。
