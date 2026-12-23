# nanobot 回归测试套件

本目录镜像 `HKUDS/nanobot` 上游 `tests/` 子树，配套 [conftest.py](./conftest.py) 测试环境快照。
测试强绑定 `nanobot` 包，须在与快照版本配对的源码树中按上游布局运行；独立抽取本目录无法执行。
conftest.py 定义 pytest fixture 与 workspace 隔离；其锚点 `STALE` 表示上游已更新，须人工核对后重拉并同步技能台账。

下面按依赖层次展开：架构与配置 → 核心运行时 → 模型与工具 → 接入层 → 调度与保障 → 命令行 → WebUI → 跨模块根文件。
每段介绍一组测试所保障的契约与应使用时机，链接嵌在说明其内容的句子里；改动某行为时沿命中的子系统进入对应段落，不必通读。

## 架构与依赖边界

改动任何模块的 import 关系前，先看 [test_import_boundaries.py](./tests/architecture/test_import_boundaries.py)：它把允许的运行时与配置依赖写成白名单，拒绝越界的反向依赖，验证 CLI 能报告违规并接受合法的配置导入，确保核心与会话存储不在运行时加载适配器。[test_documentation_links.py](./tests/architecture/test_documentation_links.py) 保护文档与导航链接：既校验仓库内相对链接与锚点可解析，也验证导航检查本身能捕获断链与坏锚点。

## 配置加载、迁移与持久化

配置是多数行为的输入源，改动配置模型时按环节取用。写入环节由 [test_config_atomic_save.py](./tests/config/test_config_atomic_save.py) 保障：保存能往返、保留文件权限、写入失败时保留原文件；加载环节由 [test_config_load_errors.py](./tests/config/test_config_load_errors.py) 覆盖默认值与环境变量解析、非法 JSON 的快速失败以及错误脱敏。升级旧配置时，[test_config_migration.py](./tests/config/test_config_migration.py) 验证 retired 设置被忽略并丢弃、安全与 WebUI 默认值重建，而 [test_home_selectors.py](./tests/config/test_home_selectors.py) 确保缺失配置不被重新创建、显式选择器被记住。

专项配置域各有归属：运行时与媒体路径由 [test_config_paths.py](./tests/config/test_config_paths.py) 约束，dream 调度由 [test_dream_config.py](./tests/config/test_dream_config.py) 覆盖默认 interval 与 legacy cron 兼容，环境变量模板由 [test_env_interpolation.py](./tests/config/test_env_interpolation.py) 验证解析与 OAuth 凭据排除，网关重启模式见 [test_gateway_config.py](./tests/config/test_gateway_config.py)，shell 执行计时见 [test_shell_config.py](./tests/config/test_shell_config.py)，共享代理与 OAuth 豁免见 [test_network_proxy.py](./tests/config/test_network_proxy.py)，时区探测与 UTC 回退见 [test_timezone.py](./tests/config/test_timezone.py)。

模型预设的解析、序列化校验与目录路由在 [test_model_presets.py](./tests/config/test_model_presets.py)；配置层的 import 纯净性由 [test_tool_config_boundaries.py](./tests/config/test_tool_config_boundaries.py) 守护，文件监听的目录过滤与原子替换观察由 [test_watcher.py](./tests/config/test_watcher.py) 覆盖。

## Agent 核心运行时：主循环

agent 是核心运行时，测试面最广。主循环的并发与恢复分别由 [test_loop_concurrency.py](./tests/agent/test_loop_concurrency.py) 与 [test_loop_recovery.py](./tests/agent/test_loop_recovery.py) 守护：前者验证默认并发不设上限而显式上限被遵守，后者确保已提交的模型失败能带着工具结果继续、不重发请求，并区分显式停止与网关关闭。轮次落盘与工具上下文由 [test_loop_save_turn.py](./tests/agent/test_loop_save_turn.py)、[test_loop_tool_context.py](./tests/agent/test_loop_tool_context.py) 覆盖，前者验证运行时上下文早持久化与媒体脱敏，后者验证循环在注入的注册表中注册默认工具并在并发任务间隔离请求上下文。迭代上限的提示与停止语义见 [test_loop_iteration_limit.py](./tests/agent/test_loop_iteration_limit.py)，进度事件见 [test_loop_progress.py](./tests/agent/test_loop_progress.py)，定时工具的时区注册见 [test_loop_cron_timezone.py](./tests/agent/test_loop_cron_timezone.py)。

运行器与循环集成的细节按侧面就近取用：[test_loop_runner_integration.py](./tests/agent/test_loop_runner_integration.py) 验证运行时上下文持久化与工具预算，[test_loop_session_policy.py](./tests/agent/test_loop_session_policy.py) 验证瞬时会话隔离与日志隐私，[test_loop_consolidation_tokens.py](./tests/agent/test_loop_consolidation_tokens.py) 验证压力下的摘要提交与降级，[test_loop_direct_websocket_status.py](./tests/agent/test_loop_direct_websocket_status.py) 验证直连 WebSocket 清除运行状态并复用会话锁，[test_loop_image_generation_media.py](./tests/agent/test_loop_image_generation_media.py) 防止生成图片被附加到最终回复。改动循环行为时从命中的具体侧面进入，不必通读全部。

## Agent 核心运行时：上下文与压缩

上下文组装与治理决定提示正确性：[test_context_builder.py](./tests/agent/test_context_builder.py) 验证消息合并、workspace bootstrap 加载与常驻记忆注入，[test_context_governance.py](./tests/agent/test_context_governance.py) 清理孤儿工具结果，[test_context_prompt_cache.py](./tests/agent/test_context_prompt_cache.py) 保证系统提示前缀稳定，[test_context_aware.py](./tests/agent/test_context_aware.py) 与 [test_context_source_hook.py](./tests/agent/test_context_source_hook.py) 覆盖感知注入与来源钩子的并行隔离。游标损坏恢复见 [test_cursor_recovery.py](./tests/agent/test_cursor_recovery.py)。

压缩与整合是一组彼此咬合的用例：[test_consolidator.py](./tests/agent/test_consolidator.py) 验证摘要前缀、冷 tokenizer 按 token 而非字节容纳归档以及重试预算，[test_auto_compact.py](./tests/agent/test_auto_compact.py) 验证空闲扫描节流、归档回滚与心跳事件，[test_autocompact_unit.py](./tests/agent/test_autocompact_unit.py) 覆盖时间戳边界与过期会话调度，[test_codex_context_pressure.py](./tests/agent/test_codex_context_pressure.py) 验证压力压缩在并行调用与生成重试后存活，[test_compaction_serialization.py](./tests/agent/test_compaction_serialization.py) 保证压缩与 SDK 轮次互斥且复用摘要。

历史回放与轮次交付由 [test_history_replay.py](./tests/agent/test_history_replay.py)、[test_turn_delivery.py](./tests/agent/test_turn_delivery.py)、[test_turn_hooks.py](./tests/agent/test_turn_hooks.py) 守护：分别锁定回放边界、压缩投递与路由粘性、轮次钩子的注册顺序与隐私。新命令归档见 [test_new_command_archival.py](./tests/agent/test_new_command_archival.py)，停止保留上下文见 [test_stop_preserves_context.py](./tests/agent/test_stop_preserves_context.py)，进度内联推理的段落分隔见 [test_progress_inline_reasoning.py](./tests/agent/test_progress_inline_reasoning.py)，提示响应性与取消见 [test_prompt_responsiveness.py](./tests/agent/test_prompt_responsiveness.py)。

## Agent 核心运行时：技能与工具加载

技能与插件加载链：[test_skills_loader.py](./tests/agent/test_skills_loader.py) 验证发现、过滤与来源优先级，[test_agent_plugins.py](./tests/agent/test_agent_plugins.py) 检查插件清单、MCP 命名空间与符号链接 containment，[test_skill_creator_scripts.py](./tests/agent/test_skill_creator_scripts.py) 验证技能脚手架与打包校验脚本。工具加载入口与作用域见 [test_tool_loader_entrypoints.py](./tests/agent/test_tool_loader_entrypoints.py)、[test_tool_loader_scopes.py](./tests/agent/test_tool_loader_scopes.py)，工具检索见 [test_tool_search_run.py](./tests/agent/test_tool_search_run.py)，工具提示见 [test_tool_hint.py](./tests/agent/test_tool_hint.py)，内置天气技能见 [test_builtin_weather_skill.py](./tests/agent/test_builtin_weather_skill.py)。

## Agent 核心运行时：Runner

runner 的构造与错误路径由 [test_runner_core.py](./tests/agent/test_runner_core.py)、[test_runner_errors.py](./tests/agent/test_runner_errors.py) 覆盖，回退、注入、治理与持久化分别由 [test_runner_fallback.py](./tests/agent/test_runner_fallback.py)、[test_runner_injections.py](./tests/agent/test_runner_injections.py)、[test_runner_governance.py](./tests/agent/test_runner_governance.py)、[test_runner_persistence.py](./tests/agent/test_runner_persistence.py) 守护；安全判定见 [test_runner_safety.py](./tests/agent/test_runner_safety.py)，工具执行见 [test_runner_tool_execution.py](./tests/agent/test_runner_tool_execution.py)，钩子生命周期见 [test_runner_hooks.py](./tests/agent/test_runner_hooks.py)。

推理、进度与文件读取是高频回归区：[test_runner_reasoning.py](./tests/agent/test_runner_reasoning.py) 验证 reasoning 提取与去重，[test_runner_progress_events.py](./tests/agent/test_runner_progress_events.py)、[test_runner_progress_deltas.py](./tests/agent/test_runner_progress_deltas.py) 覆盖进度事件与差异增量，[test_runner_interrupted_output.py](./tests/agent/test_runner_interrupted_output.py) 锁定失败流的可见段保留，[test_runner_file_reads.py](./tests/agent/test_runner_file_reads.py) 验证文件读取的去重与上下文隔离。

其余按行为就近取用：目标续跑 [test_runner_goal_continue.py](./tests/agent/test_runner_goal_continue.py)、运行时身份 [test_runner_runtime_identity.py](./tests/agent/test_runner_runtime_identity.py)、联网搜索错误 [test_runner_web_search_errors.py](./tests/agent/test_runner_web_search_errors.py)。

## Agent 核心运行时：子代理与目标控制

子代理的会话行为集中由 [test_subagent_sessions.py](./tests/agent/test_subagent_sessions.py) 守护：后台运行唤醒与会话读取、等待为真时不死锁、提升后的子代理在父会话停止/删除/取消后存活、中断恢复标记活跃子代理、取消阻止僵尸执行、完成只清理后台执行进程、分叉剥离子代理任务元数据、并发门控与准入上限；任务取消的分组跟踪与清理由 [test_task_cancel.py](./tests/agent/test_task_cancel.py) 覆盖。

目标与权限门：[test_goal_permission.py](./tests/agent/test_goal_permission.py) 防止消费的后台输入越权授权，[test_mid_turn_goal.py](./tests/agent/test_mid_turn_goal.py) 覆盖中途目标的权限与迭代排队。会话原子性与删除见 [test_session_atomic.py](./tests/agent/test_session_atomic.py)、[test_session_delete.py](./tests/agent/test_session_delete.py)，会话键冲突见 [test_session_collision.py](./tests/agent/test_session_collision.py)，收件箱控制见 [test_session_inbox_controls.py](./tests/agent/test_session_inbox_controls.py)，会话输入路由见 [test_session_inputs.py](./tests/agent/test_session_inputs.py)，句柄生命周期见 [test_session_lock_lifecycle.py](./tests/agent/test_session_lock_lifecycle.py)。

## Agent 核心运行时：会话、记忆与模型

会话管理器历史与模型运行时见 [test_session_manager_history.py](./tests/agent/test_session_manager_history.py)、[test_session_model_runtime.py](./tests/agent/test_session_model_runtime.py)，工作区作用域见 [test_workspace_scope.py](./tests/agent/test_workspace_scope.py)。记忆存储的原子写入、硬上限截断与迁移由 [test_memory_store.py](./tests/agent/test_memory_store.py) 守护。

MCP 连接、瞬态重试与崩溃恢复分别由 [test_mcp_connection.py](./tests/agent/test_mcp_connection.py)、[test_mcp_transient_retry.py](./tests/agent/test_mcp_transient_retry.py)、[test_mcp_reconnect_crash.py](./tests/agent/test_mcp_reconnect_crash.py) 覆盖，改动连接生命周期时一并运行。

模型运行时解析与预设：[test_model_runtime_resolver.py](./tests/agent/test_model_runtime_resolver.py) 验证快照不可变与刷新失效，[test_model_preset.py](./tests/agent/test_model_preset.py) 验证预设增删改与滚动回滚，[test_model_override_reuse.py](./tests/agent/test_model_override_reuse.py) 验证重复覆盖复用 provider，[test_model_request_events.py](./tests/agent/test_model_request_events.py) 验证请求生命周期事件。运行时上下文的投影与脱敏见 [test_runtime_context.py](./tests/agent/test_runtime_context.py)，刷新发布见 [test_runtime_refresh.py](./tests/agent/test_runtime_refresh.py)，空闲维护与后台任务见 [test_runtime_maintenance.py](./tests/agent/test_runtime_maintenance.py)，网关运行时字段传递见 [test_gateway_runtime_fields.py](./tests/agent/test_gateway_runtime_fields.py)。

运行时探针与附件：[test_gemini_thought_signature.py](./tests/agent/test_gemini_thought_signature.py) 验证 Gemini 思考签名的往返，[test_attachment_references.py](./tests/agent/test_attachment_references.py) 验证文档附件的按需引用与路径规范化，[test_image_generation_hot_reload.py](./tests/agent/test_image_generation_hot_reload.py) 验证图片生成热重载，[test_exec_session_isolation.py](./tests/agent/test_exec_session_isolation.py) 防止循环间共享执行会话。

dream 一组按行为取用：[test_dream.py](./tests/agent/test_dream.py) 验证提示默认、历史保留与写边界，[test_dream_run.py](./tests/agent/test_dream_run.py) 验证分页读取与重叠去重，[test_dream_session.py](./tests/agent/test_dream_session.py) 验证会话键保留最近 N 个，[test_dream_tools.py](./tests/agent/test_dream_tools.py) 验证仅返回记忆工具。git 存储见 [test_git_store.py](./tests/agent/test_git_store.py)，空闲输入与提示准备见 [test_idle_input.py](./tests/agent/test_idle_input.py)，响应来源归属见 [test_response_source.py](./tests/agent/test_response_source.py)，复合钩子见 [test_hook_composite.py](./tests/agent/test_hook_composite.py)。

agent 包内的共享定义与夹具 [__init__.py](./tests/agent/__init__.py)、[conftest.py](./tests/agent/conftest.py)、[runner_helpers.py](./tests/agent/runner_helpers.py)、[session_helpers.py](./tests/agent/session_helpers.py) 不单独作为测试目标，而是本组其它用例依赖的基础；tools 子目录同理，[__init__.py](./tests/agent/tools/__init__.py) 为包初始化，[test_learn_about_runtime.py](./tests/agent/tools/test_learn_about_runtime.py) 验证运行时探查 confined 到公开快照，[test_long_task.py](./tests/agent/tools/test_long_task.py) 验证目标工具的生命周期与隔离，[test_runtime_control.py](./tests/agent/tools/test_runtime_control.py) 验证运行时控制装配与工作区隔离，[test_session_history.py](./tests/agent/tools/test_session_history.py) 验证会话工具的历史读取与快照隔离，[test_sessions.py](./tests/agent/tools/test_sessions.py) 验证会话工具的发现、排序与句柄隔离，子代理工具的默认参数与并发由 [test_subagent_sessions.py](./tests/agent/test_subagent_sessions.py) 覆盖。

## 会话存储、归档与恢复

会话持久化要求事务与迁移安全：[test_sqlite_schema.py](./tests/session/test_sqlite_schema.py) 验证有序升级保留记录、失败回滚 schema 版本后可重试，[test_sqlite_storage.py](./tests/session/test_sqlite_storage.py) 覆盖同步冲突回滚与提交检查点跨进程存活，[test_session_fsync.py](./tests/session/test_session_fsync.py) 确认事务启用 full synchronous 与外键。容量与快照边界由 [test_snapshot_capacity.py](./tests/session/test_snapshot_capacity.py) 约束。

增量提交与缓存一致性由 [test_session_incremental.py](./tests/session/test_session_incremental.py) 验证不重复提交已提交行、外部编辑保持存储与缓存同步，[test_session_cache.py](./tests/session/test_session_cache.py) 验证 LRU 淘汰与瞬时会话不入存储，[test_session_handles.py](./tests/session/test_session_handles.py) 覆盖句柄分配、并发解析与隔离，[test_session_location.py](./tests/session/test_session_location.py) 验证存储隔离与等价工作区路径共享。

历史与归档行为：[test_cold_archive.py](./tests/session/test_cold_archive.py) 验证冷归档在重开、搜索、fork 后仍可读，[test_history_graph.py](./tests/session/test_history_graph.py) 覆盖图编解码与字节上限，[test_display_history.py](./tests/session/test_display_history.py) 验证展示历史持久化与 fork 原子性，[test_followup_commit.py](./tests/session/test_followup_commit.py) 验证延迟消费提交与失败回滚，[test_turn_continuation.py](./tests/session/test_turn_continuation.py) 防止显式恢复写入合成用户输入，损坏偏移复位见 [test_consolidated_offset_clamp.py](./tests/session/test_consolidated_offset_clamp.py)。

恢复与并发是高风险区：[test_recovery.py](./tests/session/test_recovery.py) 验证启动扫描保留已结算会话与检查点恢复，[test_session_async.py](./tests/session/test_session_async.py) 覆盖跨会话并发、排序屏障与关闭排空，[test_session_message_recovery_boundary.py](./tests/session/test_session_message_recovery_boundary.py) 验证 session 发送拒绝命令并投递普通输入。

管理器与句柄：[test_session_store.py](./tests/session/test_session_store.py) 验证全量历史与私有状态往返，[test_session_messages.py](./tests/session/test_session_messages.py) 检查消息信封必填字段与会话键校验，[test_webui_titles.py](./tests/session/test_webui_titles.py) 验证重命名持久化与规范化，[test_goal_state.py](./tests/session/test_goal_state.py) 验证目标状态行的读取，子代理元数据查询由 [test_subagent_sessions.py](./tests/agent/test_subagent_sessions.py) 覆盖。[__init__.py](./tests/session/__init__.py) 为包初始化。

## 模型提供方：厂商适配与消息规范化

提供方层测试最多，厂商适配逐一固化配置字段、注册与路由。Anthropic 系由 [test_anthropic_thinking.py](./tests/providers/test_anthropic_thinking.py) 验证思考参数与预算、[test_anthropic_long_request_fallback.py](./tests/providers/test_anthropic_long_request_fallback.py) 验证长请求自动转流式、[test_anthropic_stream_idle.py](./tests/providers/test_anthropic_stream_idle.py) 验证空闲超时与增量回调，[test_anthropic_merge_consecutive.py](./tests/providers/test_anthropic_merge_consecutive.py)、[test_anthropic_tool_result.py](./tests/providers/test_anthropic_tool_result.py) 处理 assistant 合并、工具 ID 清洗与冲突重映射。OpenAI 兼容与 Responses API 由 [test_openai_compat_spec.py](./tests/providers/test_openai_compat_spec.py)、[test_openai_responses.py](./tests/providers/test_openai_responses.py)、[test_openai_compat_timeout.py](./tests/providers/test_openai_compat_timeout.py) 覆盖，Codex 家族由 [test_openai_codex_provider.py](./tests/providers/test_openai_codex_provider.py)、[test_openai_codex_websocket.py](./tests/providers/test_openai_codex_websocket.py)、[test_openai_codex_oauth.py](./tests/providers/test_openai_codex_oauth.py)、[test_openai_codex_langfuse.py](./tests/providers/test_openai_codex_langfuse.py) 覆盖传输、WebSocket、设备登录与 tracing。

Azure 与 Bedrock 由 [test_azure_openai_provider.py](./tests/providers/test_azure_openai_provider.py)、[test_bedrock_provider.py](./tests/providers/test_bedrock_provider.py) 验证鉴权、base URL、采样、提示缓存点与流式聚合。小众提供方各自固化注册与请求归一化：[test_aimlapi_gateway.py](./tests/providers/test_aimlapi_gateway.py)、[test_ant_ling_provider.py](./tests/providers/test_ant_ling_provider.py)、[test_edenai_provider.py](./tests/providers/test_edenai_provider.py)、[test_longcat_provider.py](./tests/providers/test_longcat_provider.py)、[test_modelscope_provider.py](./tests/providers/test_modelscope_provider.py)、[test_novita_provider.py](./tests/providers/test_novita_provider.py)、[test_minimax_anthropic_provider.py](./tests/providers/test_minimax_anthropic_provider.py)、[test_skywork_provider.py](./tests/providers/test_skywork_provider.py)、[test_orcarouter_provider.py](./tests/providers/test_orcarouter_provider.py)、[test_xai_grok_provider.py](./tests/providers/test_xai_grok_provider.py)、[test_opencode_provider.py](./tests/providers/test_opencode_provider.py)、[test_stepfun_asr.py](./tests/providers/test_stepfun_asr.py)。

消息与工具调用的规范化是跨厂公共契约：[test_enforce_role_alternation.py](./tests/providers/test_enforce_role_alternation.py) 合并连续同角色消息并保持多模态顺序，[test_llm_response.py](./tests/providers/test_llm_response.py) 规定何时执行工具调用，[test_provider_tool_arguments.py](./tests/providers/test_provider_tool_arguments.py) 保留畸形工具参数供回放修复，[test_reasoning_content.py](./tests/providers/test_reasoning_content.py) 提取并累积推理内容，[test_sanitize_surrogates.py](./tests/providers/test_sanitize_surrogates.py) 清洗载荷中的孤立 UTF-16 代理项，[test_custom_provider.py](./tests/providers/test_custom_provider.py) 规定自定义提供方的解析与错误提示。

## 模型提供方：OAuth、图像与横切能力

OAuth 与模型目录决定凭据安全：[test_github_copilot_oauth_flow.py](./tests/providers/test_github_copilot_oauth_flow.py) 保证设备流取消后不得覆盖已存凭据，[test_github_copilot_routing.py](./tests/providers/test_github_copilot_routing.py)、[test_github_copilot_enterprise.py](./tests/providers/test_github_copilot_enterprise.py)、[test_github_copilot_concurrent_token.py](./tests/providers/test_github_copilot_concurrent_token.py) 处理 Responses API 路由、企业端点覆盖与并发令牌刷新；[test_oauth_model_catalog.py](./tests/providers/test_oauth_model_catalog.py) 覆盖目录缓存、并发刷新与失败降级，[test_xai_oauth.py](./tests/providers/test_xai_oauth.py) 处理回调服务器与远程码流，GitHub Copilot 的设备流另见前述用例。

图像能力由 [test_image_capability.py](./tests/providers/test_image_capability.py) 判定文本/图像候选的选择与回退，[test_image_generation.py](./tests/providers/test_image_generation.py) 覆盖各厂生成契约，[test_image_generation_security.py](./tests/providers/test_image_generation_security.py) 保证生成图下载的安全目标与重定向复核，[test_inline_images.py](./tests/providers/test_inline_images.py) 覆盖图片编码缓存与预算，横切配置与边界按主题取用：额外请求体 [test_extra_body_config.py](./tests/providers/test_extra_body_config.py)、额外查询参数 [test_extra_query_config.py](./tests/providers/test_extra_query_config.py)、默认请求头 [test_provider_default_headers.py](./tests/providers/test_provider_default_headers.py)，本地端点识别 [test_local_endpoint_detection.py](./tests/providers/test_local_endpoint_detection.py)、代理环境 [test_proxy_env.py](./tests/providers/test_proxy_env.py)，环境变量隔离 [test_provider_env_isolation.py](./tests/providers/test_provider_env_isolation.py)，重试与退避由 [test_provider_retry.py](./tests/providers/test_provider_retry.py)、[test_provider_retry_after_hints.py](./tests/providers/test_provider_retry_after_hints.py)、[test_provider_sdk_retry_defaults.py](./tests/providers/test_provider_sdk_retry_defaults.py) 覆盖，错误元数据见 [test_provider_error_metadata.py](./tests/providers/test_provider_error_metadata.py)，协议兼容决策见 [test_provider_compatibility.py](./tests/providers/test_provider_compatibility.py)。

会话状态与用量契约：[test_conversation_state.py](./tests/providers/test_conversation_state.py) 验证仅回放提供方输出之后的消息，[test_cached_tokens.py](./tests/providers/test_cached_tokens.py)、[test_llm_usage_observer.py](./tests/providers/test_llm_usage_observer.py)、[test_usage_contract.py](./tests/providers/test_usage_contract.py) 覆盖缓存 token 提取、用量估算与严格序列化，[test_stream_idle_timeout_config.py](./tests/providers/test_stream_idle_timeout_config.py) 覆盖各厂流式空闲超时解析。responses 家族的断路与终止流由 [test_responses_backend.py](./tests/providers/test_responses_backend.py)、[test_responses_circuit_breaker.py](./tests/providers/test_responses_circuit_breaker.py)、[test_responses_terminal_stream.py](./tests/providers/test_responses_terminal_stream.py) 守护。

其余解析与配置按名称取用：[test_custom_thinking_style.py](./tests/providers/test_custom_thinking_style.py) 思考风格、[test_mistral_provider.py](./tests/providers/test_mistral_provider.py) 推理 effort 映射、[test_stepfun_reasoning.py](./tests/providers/test_stepfun_reasoning.py) 推理字段回退、[test_xiaomi_mimo_thinking.py](./tests/providers/test_xiaomi_mimo_thinking.py) 思考开关、[test_model_api_presets.py](./tests/providers/test_model_api_presets.py) 验证 API 声明与路由契约，[test_prompt_cache_markers.py](./tests/providers/test_prompt_cache_markers.py) 验证提示缓存边界标记，[test_internal_streaming.py](./tests/providers/test_internal_streaming.py) 覆盖内部流式超时与分块解析，[test_transcription.py](./tests/providers/test_transcription.py) 验证语音转写路由。[stream_helpers.py](./tests/providers/stream_helpers.py) 为流式测试共享助手，[test_providers_init.py](./tests/providers/test_providers_init.py) 验证包导入的惰性。

## 工具执行、白名单与安全

exec 工具是主要风险面：[test_exec_platform.py](./tests/tools/test_exec_platform.py) 验证跨平台 shell 执行与环境变量过滤，[test_exec_env.py](./tests/tools/test_exec_env.py) 验证子进程环境、PATH 前后缀与元字符不被执行，[test_exec_security.py](./tests/tools/test_exec_security.py) 验证内部 URL 拦截与工作区网络约束，[test_exec_allow_patterns.py](./tests/tools/test_exec_allow_patterns.py) 验证允许/拒绝模式与续行分段。exec 会话的生命周期由 [test_exec_session_tools.py](./tests/tools/test_exec_session_tools.py)、[test_exec_session_startup.py](./tests/tools/test_exec_session_startup.py)、[test_exec_session_timeout.py](./tests/tools/test_exec_session_timeout.py)、[test_exec_session_capacity.py](./tests/tools/test_exec_session_capacity.py) 覆盖观察、启动抢占、硬超时与容量淘汰。改动执行策略时优先跑这一组。

沙箱是第二道边界：[test_sandbox.py](./tests/tools/test_sandbox.py) 验证布局挂载、cwd 与逃逸防护，[test_sandbox_shell_boundary.py](./tests/tools/test_sandbox_shell_boundary.py) 验证 shell 在沙箱内运行且启动器不可被 PATH 替换，[test_sandbox_launcher_compat.py](./tests/tools/test_sandbox_launcher_compat.py) 覆盖非标准启动器安装，[test_seatbelt_native.py](./tests/tools/test_seatbelt_native.py) 直接检验内核读写策略而非仅检查 SBPL 文本。

shell 执行的细节按关注点取用：[test_shell_execution_budgets.py](./tests/tools/test_shell_execution_budgets.py) 验证运行时与空闲预算终止进程树，[test_shell_output.py](./tests/tools/test_shell_output.py) 验证终端序列过滤与输出限额，[test_shell_reap.py](./tests/tools/test_shell_reap.py) 验证进程回收与取消时不误杀会话等待器，[test_session_messages_tool.py](./tests/tools/test_session_messages_tool.py) 验证会话消息工具的校验、限流与回复超时取消。

文件系统工具由 [test_filesystem_tools.py](./tests/tools/test_filesystem_tools.py) 验证授权后符号链接交换不被跟随、命名管道不打开，[test_apply_patch_tool.py](./tests/tools/test_apply_patch_tool.py) 验证补丁的增删改、试运行与失败回滚，[test_read_enhancements.py](./tests/tools/test_read_enhancements.py) 验证去重失效、编码与 PDF/Office 提取，[test_file_state_store.py](./tests/tools/test_file_state_store.py) 验证文件状态缓存的 LRU 淘汰，[test_json_schema_validation.py](./tests/tools/test_json_schema_validation.py) 验证 Schema 校验与纠正。

MCP 工具链：[test_mcp_tool.py](./tests/tools/test_mcp_tool.py) 验证连接取消、图标与工具执行，[test_mcp_probe.py](./tests/tools/test_mcp_probe.py) 验证 URL 连通性与 SSRF 处理，[test_mcp_oauth.py](./tests/tools/test_mcp_oauth.py) 验证凭据隔离与并发刷新，[test_mcp_proxy.py](./tests/tools/test_mcp_proxy.py) 验证共享代理，[test_mcp_metadata.py](./tests/tools/test_mcp_metadata.py) 验证图标元数据，[test_mcp_schema_integration.py](./tests/tools/test_mcp_schema_integration.py) 验证输入输出校验。搜索与检索工具见 [test_search_tools.py](./tests/tools/test_search_tools.py)、[test_rg_tool.py](./tests/tools/test_rg_tool.py)、[test_search_xlsx_locators.py](./tests/tools/test_search_xlsx_locators.py)，联网工具见 [test_web_fetch_security.py](./tests/tools/test_web_fetch_security.py)、[test_web_fetch_url_sanitization.py](./tests/tools/test_web_fetch_url_sanitization.py)、[test_web_fetch_jina_privacy.py](./tests/tools/test_web_fetch_jina_privacy.py)、[test_web_search_tool.py](./tests/tools/test_web_search_tool.py)，图像生成工具见 [test_image_generation_tool.py](./tests/tools/test_image_generation_tool.py)。

消息与本地触发工具：[test_message_tool.py](./tests/tools/test_message_tool.py)、[test_message_tool_suppress.py](./tests/tools/test_message_tool_suppress.py) 覆盖投递与抑制，[test_local_trigger_tool.py](./tests/tools/test_local_trigger_tool.py) 覆盖本地触发器生命周期。

工具注册与描述由 [test_tool_registry.py](./tests/tools/test_tool_registry.py)、[test_tool_loader.py](./tests/tools/test_tool_loader.py)、[test_tool_validation.py](./tests/tools/test_tool_validation.py)、[test_tool_descriptions.py](./tests/tools/test_tool_descriptions.py)、[test_tool_search_index.py](./tests/tools/test_tool_search_index.py) 守护，隐私日志由 [test_private_tool_logging.py](./tests/tools/test_private_tool_logging.py) 验证。[__init__.py](./tests/tools/__init__.py) 为包初始化。

## 命令分发与内建命令

斜杠命令的注册与分发由 [test_command_results.py](./tests/command/test_command_results.py)、[test_router_dispatchable.py](./tests/command/test_router_dispatchable.py) 守护，内建命令见 [test_builtin_dream.py](./tests/command/test_builtin_dream.py)，目标相关命令见 [test_cancel_goal.py](./tests/command/test_cancel_goal.py)、[test_model_command.py](./tests/command/test_model_command.py)，压缩与提示器命令见 [test_compact_command.py](./tests/command/test_compact_command.py)。

技能列表由 [test_skill_command.py](./tests/command/test_skill_command.py) 覆盖，配对命令见 [test_pairing_command.py](./tests/command/test_pairing_command.py)，触发器命令见 [test_trigger_command.py](./tests/command/test_trigger_command.py)，用户 shell 命令见 [test_user_shell_command.py](./tests/command/test_user_shell_command.py)，停止队列反馈见 [test_stop_pending_queue.py](./tests/command/test_stop_pending_queue.py)，导入顺序见 [test_goal_imports.py](./tests/command/test_goal_imports.py)。改动命令面时一并运行。

## 渠道契约与管理器

渠道基类契约与管理器行为是接入层核心：[test_base_channel.py](./tests/channels/test_base_channel.py)、[test_channel_contracts.py](./tests/channels/test_channel_contracts.py) 固化基类契约，[test_channel_plugins.py](./tests/channels/test_channel_plugins.py)、[test_channel_setup.py](./tests/channels/test_channel_setup.py)、[test_channel_validation.py](./tests/channels/test_channel_validation.py) 覆盖插件发现、安装清单与配置校验。管理器的并发、增量合并、热重载与压缩通知分别由 [test_channel_manager_concurrency.py](./tests/channels/test_channel_manager_concurrency.py)、[test_channel_manager_delta_coalescing.py](./tests/channels/test_channel_manager_delta_coalescing.py)、[test_channel_manager_hot_reload.py](./tests/channels/test_channel_manager_hot_reload.py)、[test_channel_manager_compaction_notices.py](./tests/channels/test_channel_manager_compaction_notices.py) 覆盖，推理路由见 [test_channel_manager_reasoning.py](./tests/channels/test_channel_manager_reasoning.py)。新增渠道前先跑这一组。

各渠道专属行为按名称取用：飞书见 [test_feishu_login_url.py](./tests/channels/test_feishu_login_url.py)、[test_feishu_post_files.py](./tests/channels/test_feishu_post_files.py)，QQ 见 [test_qq_compaction_notices.py](./tests/channels/test_qq_compaction_notices.py)、[test_qq_inbound_ssrf.py](./tests/channels/test_qq_inbound_ssrf.py)、[test_qq_reconnect_backoff.py](./tests/channels/test_qq_reconnect_backoff.py)，投递与重试见 [test_scheduled_delivery.py](./tests/channels/test_scheduled_delivery.py)、[test_send_retry_policy.py](./tests/channels/test_send_retry_policy.py)，WebSocket 边界与健康检查见 [test_websocket_application_boundary.py](./tests/channels/test_websocket_application_boundary.py)、[test_websocket_listener_health.py](./tests/channels/test_websocket_listener_health.py)。

## 网关服务与生命周期

网关的启停与进程管理由 [test_gateway_service.py](./tests/gateway/test_gateway_service.py)、[test_runtime.py](./tests/gateway/test_runtime.py)、[test_windows_shutdown.py](./tests/gateway/test_windows_shutdown.py) 守护，归档维护与空闲词汇见 [test_archive_maintenance.py](./tests/gateway/test_archive_maintenance.py)、[test_idle_vocabulary.py](./tests/gateway/test_idle_vocabulary.py)，就绪探针见 [test_readiness.py](./tests/gateway/test_readiness.py)。部署网关时优先跑这一组。

## 事件总线与出站事件

[test_outbound_events.py](./tests/bus/test_outbound_events.py)、[test_notifications.py](./tests/bus/test_notifications.py) 验证出站事件的投递与范围，[test_runtime_events.py](./tests/bus/test_runtime_events.py) 保证事件总线分发隔离、订阅过滤与发布生命周期。改动事件汇聚与投递链时先跑这一组。

## ACP 协议与会话

[test_session_mcp.py](./tests/acp/test_session_mcp.py) 验证 ACP 服务端的信任门与传输映射，[test_v1_agent.py](./tests/acp/test_v1_agent.py)、[test_v1_stdio.py](./tests/acp/test_v1_stdio.py)、[test_v2_protocol.py](./tests/acp/test_v2_protocol.py) 覆盖 v1/v2 协议与 stdio 传输。接入 ACP 客户端时运行这一组。

## 定时任务与本地触发器

CronService 的加载、校验与持久化由 [test_cron_service.py](./tests/cron/test_cron_service.py)、[test_cron_persistence.py](./tests/cron/test_cron_persistence.py) 守护，编辑截止时间与激活重排见 [test_cron_edit_deadlines.py](./tests/cron/test_cron_edit_deadlines.py)、[test_cron_active_rearm.py](./tests/cron/test_cron_active_rearm.py)。cron 工具的列表、更新、历史、增删启停分别由 [test_cron_tool_list.py](./tests/cron/test_cron_tool_list.py)、[test_cron_tool_update.py](./tests/cron/test_cron_tool_update.py)、[test_cron_tool_history.py](./tests/cron/test_cron_tool_history.py)、[test_cron_tool_enable_disable.py](./tests/cron/test_cron_tool_enable_disable.py) 覆盖，Schema 契约与投递来源见 [test_cron_tool_schema_contract.py](./tests/cron/test_cron_tool_schema_contract.py)、[test_session_delivery.py](./tests/cron/test_session_delivery.py)，回复契约见 [test_cron_reply_contract.py](./tests/cron/test_cron_reply_contract.py)。

本地触发器由 [test_local_triggers.py](./tests/triggers/test_local_triggers.py) 验证存储生命周期、队列投递与中断恢复。

## 用量统计与设备配对

用量归属由 [test_llm_usage_context.py](./tests/llm_usage/test_llm_usage_context.py) 验证自动化元数据覆盖用户会话来源，[test_llm_usage_store.py](./tests/llm_usage/test_llm_usage_store.py) 验证元数据边界、载荷聚合与缓存分区。

配对存储由 [test_store.py](./tests/pairing/test_store.py) 覆盖码生成与 TTL、审批拒绝撤销、损坏存储恢复与失败关闭。

## 安全边界

网络安全由 [test_security_network.py](./tests/security/test_security_network.py) 验证回环判定、URL 目标校验、内网地址拦截与 DNS 重绑定防护，工作区策略见 [test_workspace_policy.py](./tests/security/test_workspace_policy.py)，它验证相对路径接受、父目录遍历与符号链接逃逸拦截。

工作区沙箱由 [test_workspace_sandbox.py](./tests/security/test_workspace_sandbox.py) 验证禁用态、应用守卫与环境变量来源。

## CI 门禁与发布流程

发布与 CI 正确性由 [test_ci_gate.py](./tests/scripts/test_ci_gate.py)、[test_ci_scope.py](./tests/scripts/test_ci_scope.py)、[test_ci_impact.py](./tests/scripts/test_ci_impact.py)、[test_ci_workflows.py](./tests/scripts/test_ci_workflows.py) 守护，覆盖路径分类、变更影响选择、失败闸门与工作流契约。[test_pytest_strict_config.py](./tests/scripts/test_pytest_strict_config.py) 锁定严格 pytest 配置（未知标记与未等待协程都会暴露），[test_tool_http_lint.py](./tests/scripts/test_tool_http_lint.py) 禁止工具模块直接引入无守卫的 HTTP 客户端并校验工具目录通过静态检查。候选与发布校验见 [test_release_plan.py](./tests/scripts/test_release_plan.py)、[test_native_acceptance_input.py](./tests/scripts/test_native_acceptance_input.py)、[test_pypi_release_trigger.py](./tests/scripts/test_pypi_release_trigger.py)、[test_pytest_timing.py](./tests/scripts/test_pytest_timing.py)。改动 CI 或发布流水线时先跑这一组。

## 应用子进程环境

应用以子进程启动时，[test_cli_subprocess_env.py](./tests/apps/test_cli_subprocess_env.py) 验证环境变量传递且不向子进程泄露 API 密钥，并验证子进程仍收到运行时目录。改动应用启动或环境注入时运行这一组。

## CLI 应用目录

CLI 应用的服务、工具与辅助由 [test_service.py](./tests/cli_apps/test_service.py)、[test_tool.py](./tests/cli_apps/test_tool.py)、[test_utils.py](./tests/cli_apps/test_utils.py) 覆盖目录载荷合并与缓存、已安装应用的运行与描述、以及运行时元数据注入。

## 命令行交互与启动

CLI 是用户第一入口：[test_cli_input.py](./tests/cli/test_cli_input.py)、[test_agent_interactive.py](./tests/cli/test_agent_interactive.py) 覆盖输入与交互，[test_commands.py](./tests/cli/test_commands.py)、[test_bot_identity.py](./tests/cli/test_bot_identity.py) 验证命令与身份，[test_channel_delivery.py](./tests/cli/test_channel_delivery.py) 检查渠道投递，[test_browser_launch.py](./tests/cli/test_browser_launch.py) 验证浏览器启动。配置诊断与错误见 [test_config_diagnostics.py](./tests/cli/test_config_diagnostics.py)。冷启动延迟导入由 [test_cold_start_imports.py](./tests/cli/test_cold_start_imports.py) 守护，保证版本与帮助快路径不拖入配置 schema 或 WebUI 模块；心跳任务导入由 [test_heartbeat_task_import.py](./tests/cli/test_heartbeat_task_import.py) 覆盖历史离线编辑、首份报告路由、禁用与冲突、失败重试且不阻塞 cron。

桌面与目标选择是独立一面：[test_desktop_target.py](./tests/cli/test_desktop_target.py)、[test_desktop_target_entrypoints.py](./tests/cli/test_desktop_target_entrypoints.py)、[test_desktop_target_windows.py](./tests/cli/test_desktop_target_windows.py)、[test_desktop_tui.py](./tests/cli/test_desktop_tui.py) 覆盖发现、协议、Windows 管道与 TUI 隔离，[test_dock.py](./tests/cli/test_dock.py) 覆盖 Dock 图标。

远程配对按关注点拆分：[test_remote_pair_admin.py](./tests/cli/test_remote_pair_admin.py)、[test_remote_pair_defaults.py](./tests/cli/test_remote_pair_defaults.py)、[test_remote_pair_host.py](./tests/cli/test_remote_pair_host.py) 覆盖权限提升、账号选择与主机探测。TUI 发布与 wheels 见 [test_tui_launcher.py](./tests/cli/test_tui_launcher.py)、[test_tui_release_packaging.py](./tests/cli/test_tui_release_packaging.py)、[test_tui_wheels.py](./tests/cli/test_tui_wheels.py)。

其余按名称取用：入口路由 [test_entry.py](./tests/cli/test_entry.py)，网关命令与运行时 [test_gateway_commands.py](./tests/cli/test_gateway_commands.py)、[test_gateway_runtime.py](./tests/cli/test_gateway_runtime.py)，端口选择 [test_gateway_home_endpoints.py](./tests/cli/test_gateway_home_endpoints.py)，home 与实例 [test_instance_home.py](./tests/cli/test_instance_home.py)，重启 [test_restart_command.py](./tests/cli/test_restart_command.py)，进程身份 [test_process_identity.py](./tests/cli/test_process_identity.py)，流式刷新 [test_stream_refresh.py](./tests/cli/test_stream_refresh.py)，交互重试等待 [test_interactive_retry_wait.py](./tests/cli/test_interactive_retry_wait.py)，会话启动校验 [test_session_startup.py](./tests/cli/test_session_startup.py)，历史安全 [test_safe_file_history.py](./tests/cli/test_safe_file_history.py)，WebUI 支撑 [test_webui_support.py](./tests/cli/test_webui_support.py)，Windows 与 WSL 浏览器 [test_windows_browser.py](./tests/cli/test_windows_browser.py)、[test_wsl_browser.py](./tests/cli/test_wsl_browser.py)。

## 通用工具与辅助

路径与消息处理：[test_abbreviate_path.py](./tests/utils/test_abbreviate_path.py) 缩写文件系统与 URL 路径，[test_helpers.py](./tests/utils/test_helpers.py) 验证消息切分的缩进、CRLF 与边界，[test_rotating_output.py](./tests/utils/test_rotating_output.py) 覆盖轮转输出的体积与 UTF-8 边界，[test_log_config.py](./tests/utils/test_log_config.py) 验证日志转义。

媒体与图像：[test_media_metadata.py](./tests/utils/test_media_metadata.py) 统一记录图像与视频的内在尺寸并校验符号链接路径、布局预算与探针头开销，[test_media_decode.py](./tests/utils/test_media_decode.py) 验证 data URL 解码与体积限制，[test_artifacts.py](./tests/utils/test_artifacts.py) 保证生成图片的安全保存目录与 sidecar，[test_native_file_picker.py](./tests/utils/test_native_file_picker.py) 验证原生文件对话框。

文件编辑与 Git：[test_file_edit_events.py](./tests/utils/test_file_edit_events.py) 覆盖 diff 基线恢复与预算限制，[test_gitstore.py](./tests/utils/test_gitstore.py) 验证初始化、ignore 处理与绝对暂存路径。

重启与恢复：[test_restart.py](./tests/utils/test_restart.py) 验证重启通知的环境往返与过期清理，[test_length_recovery_runtime.py](./tests/utils/test_length_recovery_runtime.py) 验证长度恢复消息锚定现有尾部。

其余按主题取用：token 编码与估算 [test_token_encoding.py](./tests/utils/test_token_encoding.py)、[test_token_estimation.py](./tests/utils/test_token_estimation.py)；思考标签剥离 [test_strip_think.py](./tests/utils/test_strip_think.py)、流式思考增量与正则预编译 [test_think_streaming_perf.py](./tests/utils/test_think_streaming_perf.py)；搜索用量 [test_searchusage.py](./tests/utils/test_searchusage.py)；转录 [test_webui_transcript.py](./tests/utils/test_webui_transcript.py)、[test_webui_turn_helpers.py](./tests/utils/test_webui_turn_helpers.py)；侧栏状态 [test_webui_sidebar_state.py](./tests/utils/test_webui_sidebar_state.py)；WebSocket 日志 [test_webui_websocket_logging.py](./tests/utils/test_webui_websocket_logging.py)；工作区目录与违规限流 [test_workspace_browser.py](./tests/utils/test_workspace_browser.py)、[test_workspace_violation_throttle.py](./tests/utils/test_workspace_violation_throttle.py)；WebUI 工作区 [test_webui_workspaces.py](./tests/utils/test_webui_workspaces.py)。

## WebUI：构建、会话与消息线

产物新鲜度由 [test_build.py](./tests/webui/test_build.py) 判定：缺失 dist、源码新于产物、渠道自有 UI 源、共享客户端资产都会令产物过期；静态资源服务见 [test_static_assets.py](./tests/webui/test_static_assets.py)，开发服务器见 [test_dev.py](./tests/webui/test_dev.py)。HTTP 压缩与入口策略见 [test_http_utils.py](./tests/webui/test_http_utils.py)、[test_ingress_policy.py](./tests/webui/test_ingress_policy.py)。

会话与消息线由 [test_session_identity.py](./tests/webui/test_session_identity.py)、[test_session_list_index.py](./tests/webui/test_session_list_index.py)、[test_prompt_index.py](./tests/webui/test_prompt_index.py)、[test_record_pages.py](./tests/webui/test_record_pages.py) 守护；会话投影见 [test_session_projection.py](./tests/webui/test_session_projection.py)，提及见 [test_session_mentions.py](./tests/webui/test_session_mentions.py)，上下文隔离见 [test_session_context.py](./tests/webui/test_session_context.py)，会话正文搜索见 [test_session_search.py](./tests/webui/test_session_search.py)。出站线协议见 [test_outbound_wire.py](./tests/webui/test_outbound_wire.py)，回填顺序见 [test_backfill_order_regression.py](./tests/webui/test_backfill_order_regression.py)，流快照见 [test_stream_snapshots.py](./tests/webui/test_stream_snapshots.py)。

消息编辑与分叉由 [test_message_edit.py](./tests/webui/test_message_edit.py)、[test_forking.py](./tests/webui/test_forking.py) 验证，后台图片见 [test_background.py](./tests/webui/test_background.py)，文件预览见 [test_file_preview.py](./tests/webui/test_file_preview.py)，链接预览见 [test_link_preview.py](./tests/webui/test_link_preview.py)、[test_link_preview_proxy.py](./tests/webui/test_link_preview_proxy.py)。

## WebUI：设置、技能与能力

设置域契约分散在多份用例：[test_settings_api.py](./tests/webui/test_settings_api.py)、[test_settings_models.py](./tests/webui/test_settings_models.py)、[test_settings_runtime.py](./tests/webui/test_settings_runtime.py)、[test_settings_services.py](./tests/webui/test_settings_services.py)、[test_settings_system.py](./tests/webui/test_settings_system.py) 覆盖能力目录、模型预设、运行时补丁、服务隔离与系统域校验；能力选择、编辑准入、探测与路由见 [test_settings_capabilities.py](./tests/webui/test_settings_capabilities.py)、[test_settings_edit_admission.py](./tests/webui/test_settings_edit_admission.py)、[test_settings_probe.py](./tests/webui/test_settings_probe.py)、[test_settings_routes.py](./tests/webui/test_settings_routes.py)。

技能市场与 API 由 [test_skills_api.py](./tests/webui/test_skills_api.py)、[test_skills_marketplace.py](./tests/webui/test_skills_marketplace.py)、[test_skills_marketplace_identity.py](./tests/webui/test_skills_marketplace_identity.py) 覆盖开关持久化、安装来源身份与符号链接防护。MCP 预设见 [test_mcp_presets.py](./tests/webui/test_mcp_presets.py)、[test_mcp_presets_api.py](./tests/webui/test_mcp_presets_api.py)、[test_mcp_presets_runtime.py](./tests/webui/test_mcp_presets_runtime.py)，MCP OAuth 与操作 MCP 见 [test_mcp_oauth_api.py](./tests/webui/test_mcp_oauth_api.py)、[test_nanobot_op_mcp.py](./tests/webui/test_nanobot_op_mcp.py)。

模型选择、会话自动化与目标状态见 [test_session_model_options.py](./tests/webui/test_session_model_options.py)、[test_session_automations.py](./tests/webui/test_session_automations.py)、[test_goal_state.py](./tests/webui/test_goal_state.py)。Copilot 设备登录与语音转写见 [test_copilot_device_login.py](./tests/webui/test_copilot_device_login.py)、[test_transcription_ws.py](./tests/webui/test_transcription_ws.py)。

## WebUI：远程、自动化与协议

远程实例与隧道是高风险面：[test_remote_instances.py](./tests/webui/test_remote_instances.py)、[test_remote_mux.py](./tests/webui/test_remote_mux.py)、[test_remote_pairing.py](./tests/webui/test_remote_pairing.py)、[test_remote_proxy.py](./tests/webui/test_remote_proxy.py)、[test_remote_proxy_bootstrap.py](./tests/webui/test_remote_proxy_bootstrap.py)、[test_remote_tunnel.py](./tests/webui/test_remote_tunnel.py) 覆盖配置持久化、多路复用、配对、代理隔离与隧道生命周期；远程发现见 [test_remote_discovery.py](./tests/webui/test_remote_discovery.py)，SSH 配置见 [test_ssh_config.py](./tests/webui/test_ssh_config.py)。

自动化与通知由 [test_automation_chat_binding.py](./tests/webui/test_automation_chat_binding.py)、[test_automation_results.py](./tests/webui/test_automation_results.py) 覆盖归属绑定与结果隔离，通知契约见 [test_notification_contract.py](./tests/webui/test_notification_contract.py)。客户端协议与网关终端见 [test_client_contract.py](./tests/webui/test_client_contract.py)、[test_gateway_terminal.py](./tests/webui/test_gateway_terminal.py)。

子代理面板与任务由 [test_subagent_api.py](./tests/webui/test_subagent_api.py) 覆盖（隐私提升与会话列表来源、取消 mutation、父会话含多个子代理时的删除），会话搜索基准见 [benchmark_session_search.py](./tests/webui/benchmark_session_search.py)，WebSocket OAuth 回环见 [test_ws_http_oauth.py](./tests/webui/test_ws_http_oauth.py)。

网关冒烟与更新计划由 [test_gateway_webui_smoke.py](./tests/webui/test_gateway_webui_smoke.py)、[test_update_plans.py](./tests/webui/test_update_plans.py) 覆盖，版本检查与点星提示见 [test_version_check.py](./tests/webui/test_version_check.py)、[test_star_prompt.py](./tests/webui/test_star_prompt.py)，渠道历史见 [test_channel_history.py](./tests/webui/test_channel_history.py)，CLI 应用目录 API 与上下文观察见 [test_cli_apps_api.py](./tests/webui/test_cli_apps_api.py)、[test_context_observer.py](./tests/webui/test_context_observer.py)。出站投递的上下文图谱与图片流清理见 [test_outbound_delivery_cleanup.py](./tests/webui/test_outbound_delivery_cleanup.py)，桌面配置与会话导入见 [test_profile_import.py](./tests/webui/test_profile_import.py)（保留回放与展示但不继承实时权限，预览与提交按代际校验）。

## 跨模块契约、安装、更新与发布

构建与版本信息：[test_build_info.py](./tests/test_build_info.py) 区分源码 checkout 与打包安装的 revision，[test_package_version.py](./tests/test_package_version.py) 验证源码导入读取 pyproject 版本，[test_bun.py](./tests/test_bun.py) 保证 Bun 运行时复用与下载校验，[test_build_status.py](./tests/test_build_status.py) 验证缓存命中率与上下文百分比。改动打包或版本读取时先跑这一组。

安装与更新是高风险区：[test_install_scripts.py](./tests/test_install_scripts.py)、[test_installation_lock.py](./tests/test_installation_lock.py)、[test_installer_exec.py](./tests/test_installer_exec.py) 覆盖安装器生命周期、跨进程锁与租赁释放，[test_integration_env.py](./tests/test_integration_env.py) 验证 pip 前缀隔离；[test_update.py](./tests/test_update.py)、[test_update_backup.py](./tests/test_update_backup.py)、[test_update_channels.py](./tests/test_update_channels.py)、[test_update_plan.py](./tests/test_update_plan.py)、[test_update_manager.py](./tests/test_update_manager.py)、[test_update_jobs.py](./tests/test_update_jobs.py)、[test_update_uv.py](./tests/test_update_uv.py) 验证更新策略、备份完整性、渠道变更与作业结算；更新引导、配置、停止、重启与 Windows 路径见 [test_update_guidance.py](./tests/test_update_guidance.py)、[test_update_profiles.py](./tests/test_update_profiles.py)、[test_update_stop.py](./tests/test_update_stop.py)、[test_update_restart.py](./tests/test_update_restart.py)、[test_windows_update_paths.py](./tests/test_windows_update_paths.py)。

发布链：[test_release_candidate.py](./tests/test_release_candidate.py)、[test_releases.py](./tests/test_releases.py)、[test_reconcile_pypi_release.py](./tests/test_reconcile_pypi_release.py)、[test_prepare_pypi_release.py](./tests/test_prepare_pypi_release.py)、[test_release_trust.py](./tests/test_release_trust.py)、[test_release_install_guide.py](./tests/test_release_install_guide.py)、[test_release_feed.py](./tests/test_release_feed.py) 保证候选可复现、产物完整、签名审批与安装指引绑定。发布前必须跑完这一组。

探针与冒烟：[test_installed_release_probe.py](./tests/test_installed_release_probe.py)、[test_packaged_update_probe.py](./tests/test_packaged_update_probe.py) 验证安装版本的探针与故障注入，[test_docker_smoke.py](./tests/test_docker_smoke.py)、[test_docker_config.py](./tests/test_docker_config.py) 覆盖 Docker 冒烟与配置渲染。

门面与上下文：[test_nanobot_facade.py](./tests/test_nanobot_facade.py) 固化公共导出与 request context 契约，[test_context_documents.py](./tests/test_context_documents.py)、[test_context_graph.py](./tests/test_context_graph.py) 验证用户内容组装与来源图谱链接，[test_documentation_build.py](./tests/test_documentation_build.py) 检查文档随安装刷新，[test_document_parsing.py](./tests/test_document_parsing.py) 覆盖文档解析的编码与安全边界。

其余按主题取用：文件工具开关 [test_file_tool_toggle.py](./tests/test_file_tool_toggle.py)、夹具隔离 [test_fixture_isolation.py](./tests/test_fixture_isolation.py)、数据访问租约 [test_data_access.py](./tests/test_data_access.py)、SDK 流式 [test_sdk_streaming.py](./tests/test_sdk_streaming.py)、工具 contextvars [test_tool_contextvars.py](./tests/test_tool_contextvars.py)。
