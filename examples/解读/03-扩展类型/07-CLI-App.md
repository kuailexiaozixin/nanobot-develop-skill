# 拓展 7 · CLI App：catalog、安装器与 skills-only 插件（源码级）

> **拓展链位置**：Extension Points 中的一种。**源码级**——依据权威安装源码 `apps/cli/{service,discovery}.py`、`agent/tools/{cli_apps,cli_apps_config}.py`、`config/schema.py`。收尾承载 [architecture.md § Testing and Verification](../../../docs/architecture.md#testing-and-verification)。返回[总索引](../README.md)。

## 一、官方要求

把 CLI App 加入 CLI Apps catalog；安装器管理其可执行文件生命周期，并写一个只含 skills 的 Agent Plugin（见[拓展 4](04-Agent-Plugin.md)、[拓展 6](06-Skill.md)）。

## 二、配置：`CliAppsToolConfig`（cli_apps_config.py）

```python
class CliAppsToolConfig(Base):
    enable: bool = True
    install_timeout: int = Field(default=300, ge=1, le=3600)
    run_timeout: int = Field(default=60, ge=1, le=600)
    catalog_ttl_seconds: int = Field(default=3600, ge=60, le=86_400)
```

挂在 `ToolsConfig.cli_apps`（schema.py:471）。三个超时/TTL 都有边界校验。

## 三、`CliAppManager`（apps/cli/service.py:424）

catalog 与安装的管理中心：
- `_fetch_registry()` / `_fetch_registry_async()`（491/512）+ `_cached_registry()`（445）+ `_cache_within_ttl()`（488）：从 registry 拉 catalog、带 TTL 缓存；
- `catalog()`（547）/ `get_app()`（606）：查询目录/单个 app；
- `installed_names()`（467）/ `_load_installed()`/`_save_installed()`（458/463）：本地已安装清单；
- **写 skills-only 插件**：`_skill_name()`（215）/`_plugin_skill_relative_path()`（222）/`cli_app_skill_relative_path()`（227）/`managed_plugin_owners()`（471）——安装器为 CLI App 生成只含 skills 的 Agent Plugin（呼应官方要求）；
- **卸载逆操作**：`_pip_uninstall_args_from_command()`（265）从安装命令反推 pip uninstall 参数——安装创建的依赖卸载时清理（对齐项目的卸载原则）；
- `_safe_skill_path()`（381）+ `_brand_payload()`（336）：路径/品牌校验。

`discovery.py`（14）`catalog_command_available()` 只做"catalog 展示用的短期可用性探测，绝不用于运行命令"——源码注释明确这个边界。

## 四、工具：`CliAppsTool`（tools/cli_apps.py:46）

- 继承 `Tool`，`config_cls()` 返回 `CliAppsToolConfig`、`enabled(ctx)`（57）按配置开关、`create(ctx)`（61）工厂；
- `execute()`（123）：通过受控 argv subprocess 运行已安装 CLI App；
- `runtime_context_provider()`（106）+ `_provide_runtime_context()`（109）：把已安装列表注入运行时上下文（description 里列"Installed Settings CLI Apps"）；
- 强调"运行用户在 Settings 显式安装或 `@app` 附加的 CLI App"——显式授权边界。

## 五、收尾：Testing and Verification（[architecture.md § Testing and Verification](../../../docs/architecture.md#testing-and-verification) 末章）

任何扩展改动后按改动面选最小验证：

| 改动 | 最小验证 |
|---|---|
| Provider | provider 单测或 mock API；安全配置下 `nanobot agent -m "Hello!"` |
| Channel | channel 测试 + `nanobot gateway` 启动 |
| WebUI | WebUI 测试/构建；路由/设置/聊天改动经 gateway 做浏览器级验证 |
| Tool | tool 单测；schema/模型行为变化时跑 agent-run 路径 |
| Docs | 链接检查、命令对 CLI/schema、`git diff --check` |

常用：`pytest ... -v`、`ruff check nanobot/`、`cd webui && bun run test`、`bun run build`。用户向流程优先走真实入口（CLI/HTTP/WebSocket/chat channel/打包 import）至少验证一条。本地实测见 `test-suite/tests/cli_apps/`、`test-suite/tests/cli/`。

## 六、各实例覆盖

ScholarPilot 是唯一用到这个拓展点的实例，而且是**继承覆写式**的教科书案例：[apps/cli/research.py](../../ScholarPilot/vendor/nanobot/nanobot/apps/cli/research.py) 的 `ResearchCliAppManager(RegistryManager)` 继承 nanobot 的 `CliAppManager`，覆写 `catalog()` 把在线目录换成内置 `research_catalog.json`，`_manifest_source()`/`_trust_registry()` 返回自建 `"research-workbench"` 信任源，`run()` 对 draw.io 导出加 `is_path_within` 路径门禁与 mtime 校验——**改步骤不改骨架**，`super().run()` 保留通用执行（见[实例 2](../04-实例解读/02-扩展集成与协议对接.md)、[实例 3](../04-实例解读/03-安全与认证.md)）。Finclaw/Nanopilot 都未用（前者早于该机制、后者是纯协议客户端）。

**拓展链**：[拓展 6 Skill](06-Skill.md) → [拓展 7 CLI App] → 下一步看各实例怎么选用这些缝 → [实例解读组](../04-实例解读/README.md)。
