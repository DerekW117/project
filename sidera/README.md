# Sidera 后端 · P0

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
