# 拓展 6 · Skill：五级发现与渐进加载（源码级）

> **拓展链位置**：Extension Points 中的一种。**源码级**——依据权威安装源码 `agent/skills.py`、`agent/skill_metadata.py`、`agent/skill_sources.py`。返回[总索引](../README.md)。

## 一、官方要求

四种投放途径：共享 Agent Skills 放 `.agents/skills/`、工作区技能放 `<workspace>/skills/`、打进 Agent Plugin、内置到 `nanobot/skills/`。内置技能目录实存 clawhub/github/summarize/weather/memory/skill-creator 等。

## 二、`SkillsLoader`（skills.py:39）

- `_sources()`（63）：按优先级产出 `SkillSource`（五级发现：项目 `.agents/skills` → 工作区 `skills/` → 共享 `~/.agents/skills/` → plugin → builtin）；
- `list_skills()` / `_discover_skills()`（100/125）：发现；`_entries()`（118）汇总；
- `load_skill()` / `_load_skill()`（147/160，`for_context` 参数）：加载单个；
- `load_skills_for_context()`（181）：加载常驻技能全文；
- `build_skills_summary()`（247）：构建技能摘要（给模型"有哪些技能可用"）；
- `get_always_skills()`（370）：`always` 常驻技能；
- `get_skill_availability()`（303）/ `_check_requirements()`（351）/`_binary_available()`（357）：技能可用性检查（依赖/二进制是否存在）。

**渐进加载**：always 全文、其余摘要——`ContextBuilder.build_system_prompt()` 据此拼装（[领域 4](../02-代码领域/04-上下文构建.md)）。

## 三、显式调用：`$skill-name`

`_SKILL_REFERENCE = re.compile(r"(?<![\w$])\$([A-Za-z0-9_-]+)")`（skills.py:26）匹配 `$skill`。`get_explicitly_invoked_skills()`（199）从文本提取；`build_explicit_skill_runtime_context()`（217）把显式技能作为 runtime context 注入——Loop 的 `_resolve_runtime_context_for_request()` 在文本含 `$` 时调用（[流程 3](../01-核心流程/03-AgentLoop.md)）。

## 四、metadata 兼容

`_parse_nanobot_metadata()`（335）+ `skill_metadata.py`：解析 SKILL.md frontmatter 的 metadata。Finclaw 的 `_parse_skill_metadata()` 兼容 finclaw/nanobot/openclaw 三品牌，就是在这一层做（见[实例·数据与状态](../04-实例解读/04-数据与状态.md)）——fork 沿用上游/第三方技能包必须做的兼容。

## 五、数量口径说明

常见的口径出入来自把 Skill 的多条投放途径（`.agents/skills/`、`workspace/skills/`、Agent Plugin 打包、内置 `nanobot/skills/`）与扩展类型并列——它们在原文里同属 Skill 一种扩展点的多条路径（见[拓展组 README](../README.md)范围说明）。

## 六、测试落点

`test-suite/tests/agent/test_context_source_hook.py`、`test-suite/tests/agent/test_skill*` 相关；`skill-creator` 内置技能可脚手架/校验/打包 `.skill`。

## 七、各实例里谁用了 Skill

**Finclaw 两处具体适配**：

1. **技能加载器兼容三品牌 metadata**：[agent/skills.py](../../Finclaw/finclaw/agent/skills.py) 的 `_parse_skill_metadata()`（`skills.py:169`）这样解析 frontmatter：

  ```python
  def _parse_skill_metadata(self, raw: str) -> dict:
    data = ... # 解析 metadata 字符串
    return data.get("finclaw", data.get("nanobot", data.get("openclaw", {})))
  ```

  按 `finclaw → nanobot → openclaw` 顺序取 metadata——fork 后加载上游/第三方技能包时，三种品牌的元数据键都能认。这是"换名后保持生态兼容"的实用适配。

2. **内置领域技能即知识包**：[ai-exposure](../../Finclaw/finclaw/skills/ai-exposure/) 自带 `SKILL.md` + `references/`（8 维度评分手册）+ `data/`（O\*NET 数据集 xlsx）+ `scripts/`（`calculate_scores.py`/`onet_lookup.py`）——把一整套领域方法论、数据表、计算脚本打包成一个 skill，agent 按需加载。这是"技能作为领域知识载体"的范本（见[实例·数据与状态](../04-实例解读/04-数据与状态.md)）。

**拓展链**：[拓展 5 MCP](05-MCP.md) → [拓展 6 Skill] → [拓展 7 CLI App](07-CLI-App.md)。
