# P3 日报选题用的训练标注

北京时间 2026-12-29 从 P6a 训练工作台导出，共 612 条标注，涉及 607 条新闻。两个视角分别保留。此快照供 P3 选题和后续训练使用，不代表 P3 日报流水线已完成。

| 视角 | 有用 | 没用 | 应该排更前 | 合计 |
|---|---:|---:|---:|---:|
| 美股 | 145 | 81 | 86 | 312 |
| 中国市场 | 155 | 74 | 71 | 300 |

[加密快照](../training/feedback.json.gz.fernet) 保存训练导出的新闻、对应模型预测（如有）、评分、影响判断和文字理由（含语音转写）。不包含原始录音、未标注的预测库、系统设置或 API 密钥。训练代码见 [app/training](../app/training/)。

## 恢复标注

请单独安全备份原 Mac 上的 `sidera/data/training-backup.key`。密钥不在 GitHub 上。换机后将密钥放回同一相对路径，限制为本人可读写。丢失密钥将无法解密此快照。

在 sidera 目录执行以下命令。第一条检查完整性并统计两个市场，第二条生成本机 data/feedback-restored.json，遇到已有文件会停止，不改数据库。

```sh
.venv/bin/python ops/training_snapshot.py verify
.venv/bin/python ops/training_snapshot.py extract
```

## 再次同步

本机后端运行时可执行 `.venv/bin/python ops/training_snapshot.py seal`。工具按视角调用训练导出接口，和本机 feedback 表核对后替换密文。只提交加密快照及对应文档。此操作不会自动推送。
