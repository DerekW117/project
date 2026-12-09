# Sidera 后端

从 sidera/ 运行。使用 Python 3.12，运行环境和数据库均位于项目本地。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

打开 [健康检查](http://127.0.0.1:8765/api/health) 或 [接口文档](http://127.0.0.1:8765/docs)。启动时 Alembic 自动迁移 SQLite 到当前版本。默认数据库在 data/sidera.sqlite3，SIDERA_DB 可指定独立测试库。服务和备份均应以普通用户身份运行。

## Mac 自启和备份

登录 Mac 图形桌面后在终端执行。生成 plist 后，先卸载上个版本以管理员身份安装的两个系统任务，避免抢占端口或重复备份。仅清理旧 LaunchDaemon 需要 sudo。用户 LaunchAgent 安装在当前用户的 gui 域，登录后运行，退出登录后停止。

```sh
(
set -e
cd /Users/derek/.codex/worktrees/sidera-backend/project/sidera
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python ops/launchd.py
plutil -lint data/launchd/*.plist
domain="gui/$(id -u)"
mkdir -p "$HOME/Library/LaunchAgents"
for job in backend backup; do
  label="com.sidera.$job"
  old="/Library/LaunchDaemons/$label.plist"
  if launchctl print "system/$label" >/dev/null 2>&1; then
    sudo launchctl bootout "system/$label"
  fi
  if [ -f "$old" ]; then sudo rm "$old"; fi
  if launchctl print "$domain/$label" >/dev/null 2>&1; then
    launchctl bootout "$domain/$label"
  fi
  dest="$HOME/Library/LaunchAgents/$label.plist"
  install -m 644 "data/launchd/$label.plist" "$dest"
  launchctl bootstrap "$domain" "$dest"
done
)
```

登录后核验服务、备份日程和数据库。备份按本机时间每天 12:00 写入 iCloud Drive 的 Sidera/backups，保留最近 14 天。

```sh
launchctl print "gui/$(id -u)/com.sidera.backend"
launchctl print "gui/$(id -u)/com.sidera.backup"
curl -fsS http://127.0.0.1:8765/api/health
```

电源设置与用户任务独立。先检查现有设置，重复唤醒计划会替换现有重复计划。按需执行后两条命令。

```sh
pmset -g custom
pmset -g sched
sudo pmset -c sleep 0
sudo pmset repeat wakeorpoweron MTWRFSU 03:20:00
```

## 容器

在已安装 Docker 的主机执行 `docker compose up --build -d`。服务通过宿主机回环地址的 8765 端口访问，数据库保存在命名卷 database。容器和 Mac 原生服务使用相同宿主机端口，两种方式择一运行。

## P1 数据层

启动时自动升级至迁移 0002。feedback 支持单独关联原始稿件、单独关联事件，或同时关联两者。数据库检查至少存在一个目标，并验证目标外键。存在原始稿件反馈时，降级操作会停止，以保护已有标注。

在 sidera/ 内运行以下命令。采集器写入 news_item 与 source_health，保留合格来源和时间窗口内的原始稿供训练。重复采集更新同一出版商、同一链接的稿件，保留已有事件关系。当前阶段通过命令触发采集。

```sh
.venv/bin/python -m app.providers.news.collect
.venv/bin/python -m app.providers.news.collect --search 'OpenAI'
.venv/bin/python ops/compare_p1.py
```

白名单、出版商域名和 TradingView 供稿方映射集中于 config/sources.yaml。Google 搜索只用于发现链接，进入候选池须有白名单出版商原文及其发布时间。无法还原到出版商的 Google 包装链接跳过。RSS 解析器移植自旧项目 TrendRadar，许可证位于 app/providers/news/LICENSE，本版以原文发布时间为准。

同窗验收工具需要 Node，并从同仓库的旧分支目录读取原有采集函数。它并发启动两端，用独立临时库核对排名前的不同原文 URL。四类交易日边界见 tests/test_p1.py。P1 沿用交接手册的窗口以便与旧版比较；晨晚报的新窗口在 P3 实施。

接口为 GET /api/sources/health、GET /api/quotes?symbols=SPY,QQQ 和 GET /api/history/SPY?range=1mo。报价只使用当前时段近 30 分钟内带时间戳的成交或报价，无有效数据则返回空价格。

旧 Site 导入命令接受只含 watch、notes、templates、history 数组的 JSON，可重复执行。历史日报原文保存在 digest，白名单原稿和对应名次导入 news_item、event_cluster 和 digest_item。

```sh
.venv/bin/python -m app.import_legacy data/browser.json --events ../sidera-agent/sites/market-desk/events-20261202.json
```

## P2 模型设置

在 sidera/ 安装 requirements.txt。在 frontend/ 使用 Node 24 和 pnpm 11.25 运行 `pnpm install --frozen-lockfile`、`pnpm run build`，启动后打开 http://127.0.0.1:8765/settings/ 。Mac 上需要已登录且已解锁的 macOS 钥匙串。首次保存云端密钥时将生成 Fernet 主密钥，存在登录钥匙串的 Sidera Backend 条目。数据库备份的解密需要原主密钥。

四项任务默认 DeepSeek Flash。测试连接只请求选定模型，正常任务在超时后重试一次，云端不可用时回退本地 Qwen。已有 llama.cpp 和 GGUF 从旧项目读取，可用 SIDERA_QWEN_HOME 指定 .local 目录。模型配置和每百万 token 美元费率在 config/models.yaml。费用是按标准费率估算的预算占用，可能高于有缓存、折扣或免费额度的服务商账单。

预算按北京时间换日。云端请求前在 SQLite 写事务中预留该次额度，完成后按返回的用量结算。超时、响应丢失和异常退出时保留未核实的预留，避免重试透支；本地调用费用为零。GET /api/usage?day=YYYY-MM-DD 可按日期查询。P6a 尚未启用。

在本机用户级服务中，data/qwen/ 可存放已有 llama.cpp 和 GGUF 的本地副本。此目录优先于旧站的 Documents 路径，避免登录任务对 Documents 的访问差异；它随 data/ 排除在 Git 之外。
