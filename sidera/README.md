# Sidera 后端 · P0

从 sidera/ 运行。使用 Python 3.12，运行环境和数据库均位于项目本地。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

打开 [健康检查](http://127.0.0.1:8765/health) 或 [接口文档](http://127.0.0.1:8765/docs)。启动时 Alembic 自动迁移 SQLite 到当前版本。默认数据库在 data/sidera.sqlite3，SIDERA_DB 可指定独立测试库。服务和备份均应以普通用户身份运行。

## Mac 自启和备份

在最终运行目录执行下面的命令生成 plist，然后检查其中的路径。项目或虚拟环境移动后需要重新生成。安装系统任务和修改电源设置均须事先经 Derek 确认。

```sh
.venv/bin/python ops/launchd.py
plutil -lint data/launchd/*.plist
```

两个系统级 LaunchDaemon 分别以当前用户身份启动本机服务和运行备份。服务随系统启动并在进程异常退出后重启。FileVault 冷启动需要解锁磁盘。备份任务按 Mac 本地时间每天中午运行，SQLite 在线备份会包含已提交的 WAL 数据，校验完成后原子替换当日副本，并保留最近 14 个日期的备份。目标为用户 iCloud Drive 的 Sidera/backups，云端同步依赖 iCloud 登录及网络。任务执行错误可以在 data/launchd/backup.log 查看。

```sh
for job in backend backup; do
  sudo install -o root -g wheel -m 644 "data/launchd/com.sidera.$job.plist" /Library/LaunchDaemons/ &&
  sudo launchctl bootstrap system "/Library/LaunchDaemons/com.sidera.$job.plist" || break
done
```

接电防休眠可用 `sudo pmset -c sleep 0`。洛杉矶本地 03:20 每日唤醒可用 `sudo pmset repeat wakeorpoweron MTWRFSU 03:20:00`。设置前先用 `pmset -g sched` 核对已有重复计划。锁屏和显示器熄灭不影响后台任务。

## 容器

在已安装 Docker 的主机执行 `docker compose up --build -d`。服务通过宿主机回环地址的 8765 端口访问，数据库保存在命名卷 database。容器和 Mac 原生服务使用相同宿主机端口，两种方式择一运行。
