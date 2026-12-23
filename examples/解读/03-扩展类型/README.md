# 组三 · 扩展类型（Extension Points）

> 本组逐一阐述 nanobot 允许外部插入的各类缝（依据 [concepts.md](../../../docs/concepts.md) 的 Main Building Blocks / Apps, Plugins, and Skills 与 [navigation.md](../../../development-guide/navigation.md) 的源码/测试映射）。本组讲"怎么扩展"，并把 Providers/Channels/Tools/Security/Testing 主题融入对应篇。返回[总索引](../README.md)。

承接[组二 代码领域](../02-代码领域/README.md)，七种拓展点串成一条链：

1. [01 Provider](01-Provider.md) — `ProviderSpec` + schema 字段
2. [02 Channel](02-Channel.md) — `ChannelPlugin` + 自包含包 + Gateway/WebUI
3. [03 Tool](03-Tool.md) — `agent/tools/` + 契约 + 安全边界
4. [04 Agent Plugin](04-Agent-Plugin.md) — `<workspace>/plugins/` v1 包
5. [05 MCP](05-MCP.md) — `tools.mcpServers` + 应用层基础设施
6. [06 Skill](06-Skill.md) — 四种投放途径
7. [07 CLI App](07-CLI-App.md) — CLI Apps catalog + Testing/Verification
8. [08 Transcription Provider](08-Transcription-Provider.md) — `audio/transcription_registry.py` + `providers/transcription.py` 两层（[configuration.md](../../../docs/configuration.md) 的 Transcription Settings 所列独立转写后端）

交付质量专题：

- [09 测试与验证](09-测试与验证.md) — 按改动面选最小验证、测试套件的依赖层次组织、二开实例的正反经验

**范围说明**：本组扩展点以 [concepts.md](../../../docs/concepts.md) 与源码注册表为准；常见的口径出入来自把 Skill 的多条投放途径（`.agents/skills/`、`workspace/skills/`、Agent Plugin 打包、内置 `nanobot/skills/`）与扩展类型并列计算——它们同属 Skill 一种扩展点的多条路径。[Transcription Provider](08-Transcription-Provider.md) 是独立于七个一等扩展点的转写后端（走 `transcription_registry` 而非 `ProviderSpec.request_apis`，配置见 [configuration.md](../../../docs/configuration.md) 的 Transcription Settings），放在本组只为归类，不代表它属于一等扩展点表。

**拓展链闭合** → 交棒[组四 实例解读](../04-实例解读/README.md)：知道了理论上的缝，看各实例怎么选用。
