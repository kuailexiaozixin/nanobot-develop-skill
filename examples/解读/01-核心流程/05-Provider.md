# 流程 5 · Provider：模型后端与选择路由（源码级）

> **流程链位置**：Core Flow 第 5 站，Runner 的左右手之一。上游/下游＝[流程 4 Runner](04-AgentRunner.md)。**源码级**——依据权威安装源码 `providers/registry.py`、`providers/routing.py`。扩展写法见[拓展 1](../03-扩展类型/01-Provider.md)。

## 一、职责

Provider 把"给模型发消息"适配到各家 LLM 服务：认证、端点/模型规则、请求字段、托管工具、错误映射都由 provider adapter 处理；Runner 只面向 `LLMProvider` 抽象。

## 二、`ProviderSpec`：元数据的单一事实源（registry.py）

一篇真正的"声明式元数据"范本，字段非常多，关键分组：

| 组 | 字段 | 作用 |
|---|---|---|
| 身份 | `name` / `keywords` / `env_key` / `display_name` | 配置字段名、模型名关键词匹配、API key 环境变量 |
| 请求格式 | `request_apis`（chat_completions/responses/anthropic_messages/bedrock_converse/transcription） | 声明适配器实现的格式（注意：不代表远端一定支持） |
| 后端 | `backend`（openai_compat/anthropic/azure_openai/openai_codex/xai_grok/github_copilot/bedrock） | 选哪个实现路径 |
| 网关/本地 | `is_gateway` / `is_local` / `detect_by_base_keyword` / `default_api_base` | 网关型（OpenRouter 路由任意模型）、本地部署、按 api_base URL 子串识别 |
| 前缀 | `strip_model_prefix` / `strip_model_prefixes` | 发送前剥离 `provider/` |
| 推理控制 | `thinking_style` / `gateway_reasoning_style` / `reasoning_effort_remap` / `implicit_reasoning_models` / `reasoning_as_content` / `extract_thinking_blocks` / `strip_history_reasoning_content` | 各家 thinking/reasoning 的差异化处理（源码注释给了 DeepSeek/VolcEngine/DashScope/MiniMax/Mistral/StepFun 的具体映射） |
| 认证类型 | `is_oauth` / `is_direct` / `is_transcription_only` | OAuth（Codex）、直连（用户全给）、仅转录 |
| Responses | `responses: ResponsesCapabilities | None` | 共享 Responses 路径的模型规则/推理重放/回退策略 |

`PROVIDERS: tuple[ProviderSpec, ...]`（registry.py）是注册表，**顺序即优先级**；`find_by_name()`、`create_dynamic_spec()`（自定义 provider）在尾部。

**设计洞察**：一个 `ProviderSpec` 把"如何接入某家"的所有知识集中声明，环境变量、配置匹配、状态展示、模型目录、推理控制全从它派生——这正是[拓展 1](./../03-扩展类型/01-Provider.md)只需"加 spec + 加 schema 字段"的原因。

## 三、选择路由：`resolve_provider_route()`（routing.py）

源码实现比 [concepts.md § Providers and Model Presets](../../../docs/concepts.md#providers-and-model-presets) 的描述更精确。流程：

1. **模型覆盖隔离**：若传了 `model`，用 `isolate_request_overrides` 把请求级覆盖与 preset 隔离；
2. **定 provider**：`config.get_provider_name(model, preset=preset)` + `get_provider(...)`；
3. **定 backend**：`spec.backend`，若 `model_api.preferred_api == "anthropic_messages"` 则改走 `anthropic`；
4. **字段兼容性校验**：preset 的 `extra_headers/query/body` 若不被该 backend 的 `request_override_fields` 支持 → 报错；Codex Fast mode 仅 Codex preset 可用；
5. **代理/端点/密钥校验**：
  - `use_proxy` 仅支持 openai_compat/codex/xai_grok/anthropic；
  - Azure 必须有 api_base；direct provider 无默认 base 时也要 api_base；
  - 需要 key 但 OAuth/local/direct 豁免 → 报 "No API key configured"；
6. 返回 `ProviderRoute(model, provider_name, provider_config, spec, backend, model_api)`。

`resolve_automatic_model_api()`（routing.py）处理自动 API 选择，`validate_provider_setup()`做配置校验。

## 四、实现分布

- 多数托管商走 OpenAI 兼容实现；Anthropic/Azure/Bedrock/Codex/Grok/Copilot 有专用路径（由 `backend` 字段分流）；
- Responses API 路径共享 `openai_responses/backend.py`（构造协议输入、派发 SDK/HTTP-SSE、持有 WebSocket 会话、推进 replay/compaction）与 `openai_responses/parsing.py`（SDK/SSE/WS 事件统一解析）；
- "协议兼容 ≠ 启用 WebSocket/持久续接"——由 adapter 显式支持决定。

## 五、二开时怎么换/接 Provider

Provider 选择由配置与 `resolve_provider_route()` 决定，不是硬编码——所以二开时**先问是不是真需要新后端**：

- **用已有后端、只改模型**：设 `model` / `model_preset` 即可，`resolve_provider_route()` 会按 keywords 匹配 provider、按 `request_apis` 选 adapter；OpenAI 兼容的服务商大多只需加一条 `ProviderSpec`。
- **接真正的新后端**：走标准两步——`providers/registry.py` 的 `PROVIDERS` 加 `ProviderSpec`（name/keywords/env_key/request_apis/backend），`config/schema.py` 加对应配置字段；只有通用 `openai_compat` 后端不够时才写专用 adapter（[拓展 1](../03-扩展类型/01-Provider.md)）。

各实例都没新增 provider：Finclaw 沿用 nanobot 的 provider 层、把钱花在工具层；Nanopilot 根本不碰服务端 provider——它经 WebSocket 把用户消息送进 nanobot，由 nanobot 自己选模型，客户端只按 `ready`/`delta`/`stream_end` 消费结果。

## 源码核对基准

`providers/registry.py`、`providers/routing.py`、[providers.md](../../../docs/providers.md)、[navigation.md](../../../development-guide/navigation.md)；`test-suite/tests/providers/`。

**流程链**：[流程 4 Runner](04-AgentRunner.md) → [流程 5 Provider] → [流程 6 Tools](06-Tools.md)。
