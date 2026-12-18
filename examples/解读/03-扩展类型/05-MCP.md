# 拓展 5 · MCP：应用层基础设施而非 Loop 职责（源码级）

> **拓展链位置**：Extension Points 中的一种。**源码级**——依据权威安装源码 `config/schema.py` 的 `MCPServerConfig`（430）、`agent/tools/mcp.py`。返回[总索引](../README.md)。

## 一、官方要求

加 `tools.mcpServers` 配置，或把 server 打进 Agent Plugin。

## 二、配置契约：`MCPServerConfig`（schema.py:430）

源码比 [architecture.md § Extension Points](../../../docs/architecture.md#extension-points) 更精确——一个配置结构覆盖三种传输：

```python
class MCPServerConfig(Base):
    type: Literal["stdio","sse","streamableHttp"] | None = None   # 省略则自动探测
    auth: Literal["oauth"] | None = None                          # 远程 MCP OAuth
    command: str = ""       # stdio: 启动命令（如 npx）
    args: list[str] = ...   # stdio: 参数
    env: dict[str,str] = ...# stdio: 额外环境变量
    cwd: str = ""           # stdio: 运行时产物工作目录
    url: str = ""           # HTTP/SSE: 端点
    headers: dict[str,str] = ...
    use_proxy: bool = False
    tool_timeout: int = 30
    enabled_tools: list[str] = ["*"]   # 只注册这些工具；["*"]=全部能力
```

关键点：
- **type 自动探测**（省略时）；
- **`enabled_tools` 的语义**（源码注释）：`["*"]` 注册全部能力（tools/resources/prompts）；一旦加了限制，则**只有列出的 tools、没有 resources/prompts**——这是个容易踩的开关；
- **OAuth 校验**：`validate_client_metadata_url()`（schema.py:448）要求 HTTPS + path + 无凭据/fragment/空白——token 存在配置外。

`ToolsConfig.mcp_servers: dict[str, MCPServerConfig]`（schema.py:493）是配置入口。

## 三、连接是应用层基础设施（[architecture.md § Extension Points](../../../docs/architecture.md#extension-points)）

源码实证：`_OwnedMCPConnection`（tools/mcp.py:107）实现 `MCPConnection` Protocol（75：active_target/icons/aclose）。Loop 的 `__init__`（[领域 2](../02-代码领域/02-轮次编排.md)）不创建 MCP 连接——组合根创建 `MCPProvider`、与 `AgentLoop` 共享 `ToolRegistry`、用前 `await connect()`、关停 `aclose()`。因此 `AgentLoop.from_config()` 要求 caller-owned ToolRegistry（见[领域 2](../02-代码领域/02-轮次编排.md)第二节）。

**边界**：MCP 连接生命周期不属于 Loop；Loop 只使用注册进 ToolRegistry 的 MCP 工具。

## 四、工具名清理与校验

- `_sanitize_mcp_tool_name()` / `_sanitize_name()` / `_limit_tool_name()`（mcp.py:225/206/216）：MCP 工具名规整（加 `mcp_<server>_` 前缀、限长）；
- `_is_transient()`（229）：瞬时错误判断（重试用）；
- `_MalformedProgressNotificationFilter`（161）+ `_filter_malformed_mcp_progress_notifications()`（200）：过滤畸形 MCP 进度通知，防污染流；
- 校验用 server 原始 input schema，独立于 provider 侧适配（呼应[拓展 3 Tool](03-Tool.md)）。

## 五、测试落点

`test-suite/tests/acp/test_session_mcp.py`、MCP 相关配置测试；配置预设见 [mcp-presets.md § Hosted Services](../../../docs/mcp-presets.md#hosted-services)、接入见 [configure-mcp-tools.md](../../../docs/guides/configure-mcp-tools.md)。

## 六、各实例均未用 MCP（及原因）

都未涉及。

**拓展链**：[拓展 4 Agent Plugin](04-Agent-Plugin.md) → [拓展 5 MCP] → [拓展 6 Skill](06-Skill.md)。
