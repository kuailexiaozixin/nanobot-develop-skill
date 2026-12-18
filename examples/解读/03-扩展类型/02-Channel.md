# 拓展 2 · Channel：怎么加一个新聊天通道（源码级）

> **拓展链位置**：Extension Points 7 种的第 2 种。**源码级**——依据权威安装源码 `channels/base.py`、`registry.py`、`channels/plugin.py`、官方 `channel-package-guide.md`。运行时见[流程 1](../01-核心流程/01-Channel.md)。返回[总索引](../README.md)。

## 一、官方要求

导出一个 `ChannelPlugin` descriptor，把运行时与可选 setup 界面收在一个自包含包 `nanobot/channels/<channel>/`，遵循 [channel-package-guide.md § How It Works](../../../docs/channel-package-guide.md#how-it-works)。

## 二、发现机制（registry.py:8）

```python
def _channel_package_names() -> list[str]:
    import nanobot.channels as package
    return [name for _, name, is_package in pkgutil.iter_modules(package.__path__)
            if is_package and has_channel_package(name)]

def discover_plugins(enabled_names=None) -> dict[str, ChannelPlugin]:
    plugins = {}
    for name in _channel_package_names():
        if enabled_names is not None and name not in enabled_names: continue
        try:
            plugin = load_channel_package(name)   # 无依赖 descriptor
            if plugin: plugins[name] = plugin
        except Exception as exc:
            logger.warning("Failed to load channel descriptor '{}': {}", name, exc)
    return plugins
```

- **扫描自包含包** → 加载 descriptor（`manifest.py` 的 `PLUGIN`）→ `enabled` 才 `load_channel_class()` 加载 runtime；
- descriptor 无依赖、runtime 按需加载，单个失败不影响其他；
- `channel_default_enabled(name)` 读 descriptor 的 default_enabled。

## 三、包结构与单一事实源（[channel-package-guide.md § Ownership and Sources of Truth](../../../docs/channel-package-guide.md#ownership-and-sources-of-truth)）

```text
nanobot/channels/<channel>/
├── __init__.py     # 轻量标记，不 import runtime
├── manifest.py     # 无依赖的 ChannelPlugin descriptor（PLUGIN）
├── runtime.py      # 实现 + 可选 SDK imports
├── tests/          # 包内测试
└── webui/          # 可选设置 UI + 本地化
```

每个关注点一个 owner（源码 guide 的要点）：运行时在 `runtime.py`、Python 依赖在 `ChannelPlugin.dependencies`、可写配置字段在 `ChannelPlugin.setup`、配置展开在 `ChannelPlugin.management`、交互连接短期状态在 `ChannelPlugin.connector`、回复格式在 `ChannelPlugin.reply_format`、WebUI 在 `webui/index.ts(x)` + `webui/locales/<locale>.json`。

**单一事实源**：后端 setup 契约决定"能写什么字段"、TS 贡献决定"怎么呈现"、locale JSON 提供"用户看到什么词"。

## 四、BaseChannel 提供的现成能力（base.py）

新 channel 的 runtime 继承 `BaseChannel`，只实现 `start`/`stop`/`send` 三个抽象方法；配对/白名单（`is_allowed`）、流式（`send_delta`/`send_reasoning_delta`）、批量（`send_batch`）、格式化（`prepare_reply`）、错误重试（`should_retry_send_error`）都由基类提供（见[流程 1](../01-核心流程/01-Channel.md)第二节）。

## 五、测试落点

`test-suite/tests/channels/`：`test_channel_setup.py`（descriptor 契约、enabled 默认）、`test_channel_plugins.py`、`test_channel_contracts.py`、`test_websocket_application_boundary.py`。

## 六、两实例覆盖

两个实例在这一拓展点的做法：

- **Nanopilot 是"反向利用"**：不写 `ChannelPlugin`、不动 `channels/` 包。它让 nanobot 配置里启用现成的 WebSocket channel，自己在浏览器端实现这个 channel 的对端——`NanobotWsClient.connect()` 用 `ws://{host}:{port}{path}?client_id=browser-extension&token=...` 连上，`_handleFrame()` 消费服务端帧、`send(text)` 回发消息。从 nanobot 视角，它就是一个"通过 WebSocket 说话的 channel 用户"，无需新增适配器（[实例·扩展对接](../04-实例解读/02-扩展集成与协议对接.md)）。
- **Finclaw**：完全没碰 channel——它的改动集中在工具/技能层（[拓展 3](03-Tool.md)、[拓展 6](06-Skill.md)），聊天通道沿用上游全部适配器。

要接真正的新平台（如新的 IM），才需要按本节写自包含 Channel 包。

**拓展链**：[拓展 1 Provider](01-Provider.md) → [拓展 2 Channel] → [拓展 3 Tool](03-Tool.md)。
