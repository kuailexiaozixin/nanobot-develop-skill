# 拓展 4 · Agent Plugin：v1 包与指纹校验（源码级）

> **拓展链位置**：Extension Points 7 种的第 4 种。**源码级**——依据权威安装源码 `agent/plugins.py`、`config/schema.py` 的 `MCPServerConfig`。返回[总索引](../README.md)。

## 一、官方要求

在 `<workspace>/plugins/` 放一个 v1 包，从 Apps 启用。manifest 遵循 agent-plugins.org 1.0.0 schema，可打包 skills、MCP servers、数据目录与 logo。

## 二、Schema 常量与加载（plugins.py）

```python
AGENT_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
AGENT_PLUGIN_MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
```

`_load_manifest()`（plugins.py:223）校验 `payload["$schema"] == AGENT_PLUGIN_SCHEMA`——**schema 不符就不加载**。`AgentPlugin`（61）数据类含 `version` 等字段。

数据结构：`AgentPluginSkill`（27）、`AgentPluginSkillSummary`（53）、`_PackageSnapshot`（37）、`_SkillCacheEntry`（44）。

## 三、发现与启用

- `_installed_plugins(workspace)`（79）：扫描已安装包；
- `discover_agent_plugins(workspace)`（282）：发现可用插件；
- `set_agent_plugin_enabled(workspace, name, enabled)`（309）：从 Apps 显式启用/禁用；
- `_enabled()`（506）+ `_activation_marker()`（510）：启用状态有标记；
- `_package_fingerprint()`（196）+ `_enabled_package_fingerprint()`（475）：**包指纹校验**——启用时校验指纹，包被篡改会拒绝。

**关键约束**：未启用不加载（enabled_agent_plugin_skills/skill_dirs 都按 enabled 过滤），且加载时校验包指纹。这是"可分发 + 可信"的核心。

## 四、打包内容

- **skills**：`enabled_agent_plugin_skill_documents()`（104）/`_plugin_skill_files()`（523）加载插件内技能，`_skill_cache_key()`（185）+ `_invalidate_skill_cache()`（192）做技能缓存；
- **MCP servers**：`agent_plugin_mcp_servers()`（260）/`_plugin_mcp_servers()`（363）读插件的 mcp manifest（`_plugin_mcp_server()` 390、`_stdio_command()` 421、`_stdio_cwd()` 432），转成 `MCPServerConfig`；
- **数据目录**：`_plugin_data_dir()`（456，`create` 参数）为插件提供私有数据目录；
- **logo**：`_plugin_logo()`（340）。

## 五、CLI App 的关系

CLI App 的安装器会写一个"只含 skills 的 Agent Plugin"（见[拓展 7](07-CLI-App.md)）——Agent Plugin 是统一的分发容器。

## 六、测试落点

`test-suite/tests/apps/`、`test-suite/tests/cli_apps/`。

## 七、两实例覆盖

都未用：Finclaw 直接改源码、Nanopilot 独立扩展。Agent Plugin 是较新的声明式分发机制，两实例相对它"旧"。

**拓展链**：[拓展 3 Tool](03-Tool.md) → [拓展 4 Agent Plugin] → [拓展 5 MCP](05-MCP.md)。
