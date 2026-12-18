# CHANGELOG — nanobot-develop-skill

> 记录本技能本地自研内容的变更（解读集、SKILL.md 导航、examples 快照）。上游同步记录见 [SYNCLOG.md](./SYNCLOG.md)，不在本文件重复。

## 解读集体系化（examples/解读）

- 将 `examples/README.md` 与符号速查表合并为 `examples/解读/README.md`，形成"总索引 + 按问题定位 + 按符号定位 + 容易混淆辨析"的单一入口，不再单列速查文件。
- 解读集按专题划分为递进的组，组间、文件间、内容块间以语义化链接咬合成链，每组有 README 收口。
- Loop 相关专题深化到源码级：内核 while、调度层与执行层、7-stage、收敛与恢复、并发/取消、hook 生命周期、薄 Loop 厚控制面；所有论点落到权威安装源码的真实符号与调用链。
- 方法论内容按主题归位到各专题的"方法论视角"节，不再单列；描述文档规模的易变数字不写入正文。
- 三案例（Finclaw、Nanopilot、ScholarPilot）在各专题中实质体现各自怎么改/怎么接/怎么交付。

## 案例快照

- 纳入 ScholarPilot 作为源码 fork 深度定制（vendor 内嵌 + 扩展包 + 自研前端）案例；其克隆自带的 `.git` 不入仓（`.gitignore` 增 `**/.git/` 规则），`wiki/upstream/` 模板资源完整保留。

## 导航与结构

- SKILL.md 的解读集入口改为指向 `examples/解读/README.md`，并说明以官方架构/概念/开发/SDK/WebSocket/WebUI 文档为骨架。
- `.gitignore` 增嵌套 `.git/` 排除规则，避免克隆快照的元数据误入仓库。
