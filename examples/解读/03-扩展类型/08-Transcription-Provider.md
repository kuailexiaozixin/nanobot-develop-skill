# 拓展 8 · Transcription Provider：给语音输入加一个转写后端（源码级）

> **拓展链位置**：Extension Points 之外的第八种可插拔后端——语音转写。**源码级**——依据官方 [development.md](../../../docs/development.md) 的 Adding a Transcription Provider 六步 + 权威安装源码 `audio/transcription_registry.py`、`providers/transcription.py`。转写走独立两层，不复用 chat provider 的 request_apis 路由。返回[总索引](../README.md)。

## 为什么独立成两层

转写（speech-to-text）和聊天模型是两类能力：前者吃音频、输出文本，后者吃文本、输出文本。nanobot 把它拆成清晰的两层，各管一件事：

| 层 | 文件 | 职责 |
|---|---|---|
| 注册表层 | `audio/transcription_registry.py` | provider 名字、别名、默认模型、adapter 加载路径 |
| 实现层 | `providers/transcription.py` | 各家 HTTP 行为（请求、鉴权、重试、错误映射） |

凭据仍放在 `providers.<provider>` 下——这样聊天 channel 和 WebUI 解析 API key/API base 的方式与聊天 provider 一致，不另起一套配置语义。

## 注册表层：`TranscriptionProviderSpec`（transcription_registry.py）

一个 frozen dataclass，四个字段：

```python
@dataclass(frozen=True)
class TranscriptionProviderSpec:
  name: str      # provider 名
  default_model: str  # 默认转写模型
  adapter: str     # "module:Class" 形式的加载路径
  aliases: tuple[str, ...] = ()  # 别名

  def load_adapter(self) -> type[TranscriptionProviderAdapter]:
    module_name, _, class_name = self.adapter.partition(":")
    ...
    return getattr(import_module(module_name), class_name)
```

`TRANSCRIPTION_PROVIDERS` 是这些 spec 的元组；`_BY_NAME` / `_BY_ALIAS` 两个字典做索引，`get_transcription_provider()` / `resolve_transcription_provider()` 按名或别名解析——与 ProviderSpec 的 registry 模式同构。

## 实现层：adapter 协议（transcription_registry.py）

```python
class TranscriptionProviderAdapter(Protocol):
  def __init__(self, api_key=None, api_base=None, language=None, model=None) -> None: ...
  async def transcribe(self, file_path: str | Path) -> str: ...
```

一个关键约定：**provider 出错时 adapter 返回空字符串，不抛异常**——channel 的语音消息静默失败，而不是把 agent loop 搞崩（呼应 [Channel 篇的 transcribe_audio 设计](../01-核心流程/01-Channel.md)）。

## 新增一个转写后端的六步（源码级操作）

**第 1 步 · 加配置字段**：`config/schema.py` 的 `ProvidersConfig` 加一个 `ProviderConfig` 字段（如 `my_stt`）——凭据、apiBase 从此有了配置落点。

**第 2 步 · 加 ProviderSpec**：`providers/registry.py` 的 `PROVIDERS` 加一条，关键是把 `request_apis=("transcription",)` 且 `is_transcription_only=True`：

```python
ProviderSpec(
  name="my_stt",
  keywords=("my_stt",),
  env_key="MY_STT_API_KEY",
  request_apis=("transcription",),
  display_name="My STT",
  default_api_base="https://api.example.com/v1",
  is_transcription_only=True,
)
```

`is_transcription_only=True` 的作用是：让它在凭据/设置界面出现，但不进入聊天模型选择列表——`resolve_provider_route()` 会拒绝用它做 chat completion（见[流程 5](../01-核心流程/05-Provider.md)）。

**第 3 步 · 写 adapter 类**：`providers/transcription.py` 实现 `transcribe()`，接收解析好的凭据，返回转写文本；出错返回空串。

**第 4 步 · 注册 adapter**：`audio/transcription_registry.py` 的 `TRANSCRIPTION_PROVIDERS` 加一条 `TranscriptionProviderSpec`，`adapter` 字段用 `"模块:类名"` 路径：

```python
TranscriptionProviderSpec(
  name="my_stt",
  default_model="my-default-stt-model",
  adapter="nanobot.providers.transcription:MySTTTranscriptionProvider",
  aliases=("mystt",),
)
```

**第 5 步 · 加测试**：至少覆盖配置解析（`tests/providers/test_transcription.py`）、adapter 请求/响应与重试错误处理、WebUI 设置 payload（`tests/webui/test_settings_api.py`）、品牌映射。

**第 6 步 · 更新用户文档**：[configuration.md](../../../docs/configuration.md) 里加 `transcription.provider` 的可选值；实现细节留在本指南。

## 各实例覆盖

- **Finclaw**：继承上游语音链路，未新增转写后端——它的适配重心在金融工具/技能层（[流程 6](../01-核心流程/06-Tools.md)、[拓展 6](06-Skill.md)）。
- **Nanopilot**：浏览器扩展端不处理语音转写，语音能力取决于服务端 nanobot 配了什么 STT provider，客户端只发消息文本——它连的是协议，不碰转写实现。

**拓展链**：[拓展 7 CLI App](07-CLI-App.md) → [拓展 8 Transcription Provider] → 回到[总索引](../README.md)。
