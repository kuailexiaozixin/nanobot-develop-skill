# 拓展 1 · Provider：怎么加一个新 LLM 后端（源码级）

> **拓展链位置**：Extension Points 7 种的第 1 种。**源码级**——依据权威安装源码 `providers/registry.py`（`ProviderSpec` + `PROVIDERS`）、`providers/routing.py`、`config/schema.py`。运行时选择见[流程 5](../01-核心流程/05-Provider.md)。返回[总索引](../README.md)。

## 一、官方要求的两处改动

[architecture.md § Providers](../../../docs/architecture.md#providers) / [development.md § Adding an LLM Provider](../../../docs/development.md#adding-an-llm-provider) 的口径：加 `ProviderSpec` 到 `providers/registry.py` 的 `PROVIDERS`，加字段到 `config/schema.py` 的 `ProvidersConfig`；仅通用后端不够时才实现专用 adapter。

## 二、`PROVIDERS` 的顺序即优先级（registry.py:268）

```python
PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(name="custom", keywords=(), env_key="",
                 request_apis=("chat_completions","responses","anthropic_messages"),
                 display_name="Custom", backend="openai_compat", is_direct=True),
    ProviderSpec(name="azure_openai", keywords=("azure","azure-openai"), ...),
    ProviderSpec(name="bedrock", keywords=("bedrock","anthropic.claude",...), ...),
    ...
)
```

- `custom` 排第一、`is_direct=True`（用户自给 base/key）、声明三种请求格式——是"自定义 OpenAI 兼容端点"的模板；
- 网关型（`is_gateway`，如 OpenRouter）靠顺序靠前来兜底路由任意模型；
- 每个 spec 的 `keywords` 用于模型名匹配（`config.get_provider_name`）。

## 三、`ProviderSpec` 必填与常用字段（registry.py:53）

- **必填**：`name` / `keywords` / `env_key` / `request_apis`（必填，声明适配器实现的格式）；
- **常用**：`display_name`、`default_api_base`、`backend`、`is_gateway`、`is_local`、`detect_by_base_keyword`、`strip_model_prefix`、`model_overrides`、`supports_max_completion_tokens`、`responses`；
- **推理差异**：`thinking_style`（DeepSeek/VolcEngine/BytePlus/DashScope/MiniMax 各异）、`gateway_reasoning_style`、`reasoning_effort_remap`、`implicit_reasoning_models`、`reasoning_as_content`（StepFun 型）、`extract_thinking_blocks`/`strip_history_reasoning_content`（Mistral 型）——源码注释逐项给了厂商案例；
- **认证/特殊**：`is_oauth`（Codex）、`is_direct`、`is_transcription_only`。

`request_apis` 的格式值：chat_completions / responses / anthropic_messages / bedrock_converse / transcription。`backend` 值：openai_compat / anthropic / azure_openai / openai_codex / xai_grok / github_copilot / bedrock。

## 四、路由校验（`routing.py:resolve_provider_route`）

spec 加进去后，选择会自动经过校验：preset 字段与 backend 兼容性、代理支持、Azure/direct 的 api_base、API key 豁免（oauth/local/direct）。新增 provider 要确保 spec 字段组合能通过这些校验（见[流程 5](./../01-核心流程/05-Provider.md)第三节）。

## 五、专用 adapter 与 Responses 路径

- 通用 OpenAI 兼容后端覆盖多数托管商；专用路径在 `nanobot/providers/` 下（`anthropic`/`azure`/`bedrock`/`codex`/`grok`/`copilot`）；
- Responses API 共享 `openai_responses/backend.py` + `parsing.py`——若新 provider 走 Responses，`responses=ResponsesCapabilities(...)` 声明模型规则即可复用解析/重放/压缩；
- 转录 provider 另走两层：`audio/transcription_registry.py`（名称/别名/默认模型/适配器加载）+ `providers/transcription.py`（HTTP 行为），配 `is_transcription_only=True`。

## 六、测试落点

`test-suite/tests/providers/`；config 解析见 [configuration.md § Where a Setting Lives](../../../docs/configuration.md#where-a-setting-lives)。

## 七、二开时怎么实际接一个 Provider

实践中大多数"新 provider"其实只是 OpenAI 兼容端点——不必写 adapter：

1. `providers/registry.py` 的 `PROVIDERS` 加一条 `ProviderSpec`：`name`（配置字段名）、`keywords`（模型名匹配，小写）、`env_key`（API key 环境变量）、`request_apis`（`chat_completions`/`responses`/`anthropic_messages` 里选）、`backend="openai_compat"`。
2. `config/schema.py` 的 `ProvidersConfig` 加同名字段，WebUI 和 `resolve_provider_route()` 才能看到它。

只有 `openai_compat` 不够（如 Azure 的 deployment 路由、Bedrock 的 sigv4）才指定其他 `backend` 或写专用 adapter。`PROVIDERS` 的顺序即匹配优先级——`custom` 放最前兜底。`resolve_provider_route()` 用 keywords 从模型名反查 provider，再按 `request_apis` 定 adapter，全程不构造 client（[流程 5](../01-核心流程/05-Provider.md)）。

两个实例都没走这条路：它们沿用现成 provider，把工程力气花在工具层和客户端层——这也说明"加 provider"在二开里往往不是重点。

**拓展链**：[拓展 1 Provider] → [拓展 2 Channel](02-Channel.md)。
