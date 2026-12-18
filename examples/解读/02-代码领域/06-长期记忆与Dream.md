# 领域 6 · Long-term memory and Dream：记忆日志与 Dream 执行（源码级）

> **领域链位置**：Main Files 6 个 Area 的第 6 个，源码 `nanobot/agent/memory.py`+ `agent/dream.py`+ `config/paths.py`。**源码级**，依据权威安装源码。运行时见[流程 8 State](../01-核心流程/08-State.md)。

## 一、职责

记忆是工作区长期状态；Dream 是周期后台任务，复盘已摘要对话、更新长期记忆，让偏好与事实跨会话延续。源码把"记忆存储（MemoryStore）"与"Dream 执行（dream.py）"分开——前者管数据、后者管调度。

## 二、存储落点（memory.py + config/paths.py）

| Store | 路径 |
|---|---|
| 长期记忆 | `<workspace>/memory/MEMORY.md`（`self.memory_file`） |
| 整合源日志 | `<workspace>/memory/history.jsonl`（`MEMORY_JOURNAL_PATH`） |
| 整合游标 | `memory/.cursor`（`MEMORY_CURSOR_PATH`） |
| Dream 游标 | `memory/.dream_cursor`（`DREAM_CURSOR_PATH`, `_dream_cursor_file`） |
| 引导身份 | `<workspace>/SOUL.md`/`USER.md`、`nanobot/templates/` |

`MemoryStore.__init__`（memory.py:88）设 `memory_file`、dream cursor 文件；`_maybe_migrate_legacy_history()`（121）+ `_parse_legacy_history()`（160）把旧格式 `.cursor` 迁移到新日志。

## 三、`MemoryStore` 的核心机制

- `read_memory()` / `write_memory()`（243/246）：读写 MEMORY.md；ContextBuilder 跳过模板占位内容（[领域 4](04-上下文构建.md)）；
- `append_history(entry, ...)`（272）：追加带 `cursor` 的日志条目，`_next_cursor()`（367）递增；
- `read_unprocessed_history(since_cursor)`（384）：读游标之后的条目——Dream 的输入；
- `compact_history()`（388）：压缩日志，源码明确"保留 `cursor > last_dream_cursor` 的条目"（395-402）——Dream 未处理的不能丢；
- 游标管理：`get/set_last_dream_cursor()`（465/471）、`get_latest_cursor()`（474）；
- `build_dream_prompt()`（510）：从 `since_cursor` 构造 Dream 提示；
- `git` property（110）：`GitStore`——Dream 变更可用 git 自动提交（可审计）。

`Consolidator`（memory.py 后半，含 1117/1145 的 `append_history` 调用）负责把会话历史摘要写入日志——Loop 的 `consolidate_history` 回调由它提供（[流程 3](../01-核心流程/03-AgentLoop.md)第四节）。

## 四、`run_dream()` 执行流程（dream.py:26）

```python
async with store.dream_lock:            # 串行化写入者
  history = store.build_dream_prompt()
  if history:
    prompt, last_cursor = history
    response = await loop.process_direct(
      prompt, session_key=MemoryStore.dream_session_key(),
      ephemeral=True, tools=store.build_dream_tools(),
      runtime=loop.dream_runtime(), ...)
    if MemoryStore.dream_run_completed(response):
      store.set_last_dream_cursor(last_cursor)  # 成功才推进游标
    else:
      result.error = dream_incompletion_reason(response)
  # finally:
  diff = store.dream_content_diff()
  if diff and store.git.is_initialized():
    result.commit_sha = store.git.auto_commit(...)
  store.compact_history()
  await loop.sessions.state.prune_dream_sessions()
```

机制要点：
1. **`dream_lock`**：串行化 Dream 写入者（定时 + 手动不能并发改记忆）；
2. ** ephemeral + 专用 runtime**：Dream 用 `dream_session_key()`、`ephemeral=True`、`dream_runtime()`（可配独立模型预设，见[领域 2](02-轮次编排.md)）——不与用户会话混；
3. **游标只在成功时推进**：`dream_run_completed(response)` 为真才 `set_last_dream_cursor`——失败不丢未处理条目；
4. **可审计**：`dream_content_diff()` + git `auto_commit`——记忆变更有 diff 和 commit sha（`DreamResult.commit_sha`）；
5. **收尾**：`compact_history()` 压缩日志、`prune_dream_sessions()` 清理 Dream 临时会话。

`DreamResult`（18）：`had_input`/`changed`/`error`/`commit_sha`——完整的可观测结果。

## 五、测试落点

`test-suite/tests/agent/test_memory_store.py`、`test_dream_session.py`、`test_dream_tools.py`、`test_dream.py`；用户向说明 [memory.md § Guiding Dream](../../../docs/memory.md#guiding-dream)、[concepts.md § Sessions, Memory, and Dream](../../../docs/concepts.md#sessions-memory-and-dream)。

## 六、二开落点

Finclaw 对记忆内核 `memory.py` 逐字继承（`MEMORY.md`/`HISTORY.md`/consolidate 原样保留），领域记忆另起一层：

- [data/memory_db.py](../../Finclaw/finclaw/data/memory_db.py) 的 `MemoryDB` 用 SQLite 建两张表——`analyses`（存分析结论）与 `events`（存事件），提供 `store_analysis()` / `store_event()` / `query_analyses()` / `query_events()` / `search_analyses()`；结构化金融数据走数据库，不塞进文本 `MEMORY.md`。
- `data/sentiment.py` 用 FinBERT（懒加载模型）做金融情绪分析，结果作为领域记忆供工具查询。

这是"记忆分层"的二开范式：上游文本记忆内核不动，领域的结构化记忆放 `data/` 层、由工具按需读写——避免每轮把所有领域数据塞进上下文（见[实例·数据与状态](../04-实例解读/04-数据与状态.md)）。注意 `Consolidator` 在当前主干换了实现，是 fork 升级迁移点（见[实例·交付与升级](../04-实例解读/05-交付与升级.md)）。

ScholarPilot 走的是同一范式的重型版：记忆内核 `memory.py` 不动，领域知识放 [research_ext/wiki/](../../ScholarPilot/research_ext/research_ext/wiki/)——`store.py` 用 `_frontmatter()` 生成带 YAML 头的知识页 md、`_footnotes(citations)` 写入原文页码，把"证据可回溯"做成文件化资产；[figures/store.py](../../ScholarPilot/research_ext/research_ext/figures/store.py) 用 `atomic_bytes()`/`atomic_json()` 保证图稿状态原子落盘、`write(bump_revision=True)` 推进版本（[实例·数据与状态](../04-实例解读/04-数据与状态.md)）。三者共同说明：领域记忆走"文件化 + 分层"，不动上游文本记忆内核。

**领域链**：[领域 5 会话存储与压缩](05-会话存储与压缩.md) → [领域 6 长期记忆与 Dream]。六领域闭合，下一步看拓展点 → [专题三](../03-扩展类型/README.md)。

**注**：流程 8 State 是这六个领域中"状态读写"的运行时汇合点，详见[流程 8](../01-核心流程/08-State.md)。
