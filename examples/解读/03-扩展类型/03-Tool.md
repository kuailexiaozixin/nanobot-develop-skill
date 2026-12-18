# 拓展 3 · Tool：怎么加一个新工具（源码级）

> **拓展链位置**：Extension Points 中的一种。**源码级**——依据权威安装源码 `agent/tools/{base,registry,loader,context,execution}.py`。运行时见[流程 6](../01-核心流程/06-Tools.md)。返回[总索引](../README.md)。

## 一、官方要求

在 `agent/tools/` 实现一个工具，或通过 plugin entry point 暴露；从这两处发现（`ToolLoader.discover()` + `_discover_plugins()`）。

## 二、实现一个 `Tool`（base.py）

```python
class MyTool(Tool):
    @property
    def name(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def parameters(self) -> dict[str, Any]: ...   # JSON Schema
    async def execute(self, **kwargs: Any) -> Any: ...
```

可选覆盖：`read_only` / `concurrency_safe` / `exclusive`（并发调度标记）、`enabled(ctx)` / `create(ctx)`（声明式装配）、`config_cls()`、`runtime_context_provider()`。

## 三、必须遵守的契约（[architecture.md § Tools](../../../docs/architecture.md#tools) + 源码）

1. **工具行为是模型契约**：工具名、schema、错误信息保持稳定，除非有意改；
2. **每请求状态用 contextvar**：`current_request_context()` 读状态，不在共享实例存（[流程 6](../01-核心流程/06-Tools.md)第五节）；
3. **错误用 `ToolResult.error(...)`**：`is_tool_error_result()` 判定；老插件的 `set_context()` + `"Error:"` 前缀由 `_LegacyErrorPrefixTool`（loader.py）兼容，**新代码不用**；
4. **参数无强制转换校验**：`validate_params()`（base.py）按 JSON Schema，数字字符串/类型不符即拒绝；MCP 用 server 原始 schema 独立校验；默认 draft 2020-12、不拉外部引用；历史中的原始 tool-call 参数不变。JSON Schema 整数含 2.0，内置工具在需索引处适配为 Python int。

## 四、注册路径

- 内置：放进 `agent/tools/`，`ToolLoader.discover()` 扫描、`load(ctx, registry)` 装配（Loop 的 `_register_default_tools`，见[领域 2](../02-代码领域/02-轮次编排.md)）；
- 插件：plugin entry point，`ToolLoader._discover_plugins()`；
- 视图隔离：`registry.excluding(disabled)` 给 session 级禁用工具的视图（[领域 2](../02-代码领域/02-轮次编排.md)）。

## 五、安全边界（必读）

改工具就是把安全当功能行为（`execution.py` 顶部）：
- **SSRF**：`_SSRF_MARKERS` 拦截私有地址，注入可恢复提示（不换工具重试；白名单在 `tools.ssrfWhitelist`）；
- **workspace 越界**：`_WORKSPACE_VIOLATION_MARKERS` + `WorkspaceScope`（`security/workspace_access.py`，[领域 4](../02-代码领域/04-上下文构建.md)）；
- `current_request_context().workspace` 是普通边界，跨根能力只读且显式。

## 六、测试落点

`test-suite/tests/test_tool_contextvars.py`、`test_file_tool_toggle.py`、`tools/` 目录。

## 七、各实例覆盖

各实例在这一拓展点的做法截然不同：

- **Finclaw 主战场**：在旧版 `_register_default_tools()` 里按两档注册领域工具——14 个核心无条件注册（`stock`/`financials`/`indicators`/`news`/`screener`/`watchlist`/`documents`），12 个重依赖用 `try/except ImportError` 降级；工具实现 `Tool` 基类四件套（`name`/`description`/`parameters`/`execute`），`WatchlistTool` 把领域状态落 `WATCHLIST.md`（见[流程 3 第七节](../01-核心流程/03-AgentLoop.md)、[实例·扩展对接](../04-实例解读/02-扩展集成与协议对接.md)）。
- **Nanopilot 未用**：它不往服务端注册工具——作为外部客户端，能力边界由协议允许的事件决定，加工具得改服务端，那超出它的范围。
- **ScholarPilot 声明式注册**：[research_ext/tools/](../../ScholarPilot/research_ext/research_ext/tools/) 的 16 个科研工具（paper_search/literature_search/record_experiment_result/research_figure 等）全部实现 `Tool` 契约，用 `@tool_parameters(_PARAMETERS)` 声明 JSON Schema、`create(ctx: ToolContext)` 声明式构造、`read_only` 标记副作用；与 Finclaw 在 loop 里手工 `register` 相比，这是走工具发现机制的另一种注册法（见[实例 2](../04-实例解读/02-扩展集成与协议对接.md)）。
- **QuantNodes 库级注入**：[agent/tools/](../../QuantNodes/agent/tools/) 的 17 个量化工具继承 nanobot `Tool`，由 `register_all_quant_tools(registry, ...)` 在宿主进程注册进上游 `ToolRegistry`，并支持 `entry_points(group="quantnodes.tools")` 插件发现——既不 fork 也不 vendor，是工具注入的第三种落点（见[实例 2 路线 D](../04-实例解读/02-扩展集成与协议对接.md)）。

**拓展链**：[拓展 2 Channel](02-Channel.md) → [拓展 3 Tool] → [拓展 4 Agent Plugin](04-Agent-Plugin.md)。
