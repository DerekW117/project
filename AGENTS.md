# Sidera 开发规则

每次开工先读本文件、sidera/docs/collab/TO_CODEX.md（Claude 的任务，做完在同目录 TO_CLAUDE.md 回复）、sidera/docs/PLAN.md、sidera-agent/handoff.md 和 sidera-agent/README.md。实施以 PLAN.md 为准。沿用旧系统的来源、事件去重、Top 10 排序与影响星级规则，冲突处按新计划执行。

1. 新代码全部放在 sidera/。保护 sites/market-desk 和 sidera-agent 下的原有文件。P3 验收通过且 Derek 明确通知后才可修改或删除旧代码。
2. 禁止提交任何密钥。.env 文件和 data/ 目录必须加入 .gitignore。API Key 只通过网页设置页输入，加密保存在本机，页面只显示末四位。主密钥保存在 macOS 钥匙串。
3. 修改系统设置前，把完整命令发给 Derek，取得确认后执行。此规则涵盖 pmset、安装 launchd 任务、Homebrew 安装软件、下载模型文件。
4. 停用旧 Codex 自动任务或 chatgpt.site 网站需要 Derek 明确要求。
5. 新闻来源仅限 sources.yaml 白名单，增加来源须由 Derek 指定。
6. 计划中未写清楚的地方先问 Derek。
7. 每次提交说明具体改动和对应阶段。

一次只做一个阶段。顺序为 P0、P1、P2 和 P6a、P3。P4、P5 可穿插在 P2、P3 期间。P6b 等约 300 条标注。P7、P8 暂缓。每阶段报告主要文件、测试、逐项验收依据、待办和决策，等待 Derek 回复「继续」再进入下一阶段。

Derek 已确认 .github/workflows/ 可放置 P0 的 GitHub Actions 入口。

每个阶段完成后，将含测试结果、逐项验收、待办和决策的汇报写入 sidera/docs/reports/P<阶段号>.md 并提交。项目文档归集到 sidera/docs/，由 Derek 在 Obsidian 建立 项目/Sidera 链接。运行时生成的 Markdown 遵循设置页的仓库路径和开关，只写仓库内真实的 Sidera/ 目录，只覆盖 YAML 文件头中标记 generator: sidera 的文件，同目录临时文件写完后原子替换。P3 正式制定评分标准时须纳入 config/models.yaml 中非美央行及美联储的区别。
