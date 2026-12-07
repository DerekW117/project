"""个人微信日报。仅在本机运行，收件令牌保存在用户私有目录。"""
import argparse
from datetime import datetime, timezone, timedelta
import fcntl
from getpass import getpass
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

SITE = "https://sidera-agent.chalky-bell-4891.chatgpt.site"
STATE = Path.home() / ".config" / "sidera-agent"
BEIJING = timezone(timedelta(hours=8))


def post(url, body):
    request = Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)


def message(report):
    parts = list(report["lines"])
    for index, news in enumerate(report["news"], 1):
        if index == 1 or index == report["topCount"] + 1:
            parts.append("**重点新闻**" if index <= report["topCount"] else "**更多新闻**")
        item = f'{index}. [{news["title"]}]({news["url"]})'
        impact = news.get("impact")
        if impact:
            item += f' — {impact["target"]} 潜在{impact["direction"]} ' + "★" * impact["stars"]
        parts.append(item)
    if report.get("errors"):
        parts.append("部分来源暂不可用。")
    return "\n\n".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", action="store_true")
    args = parser.parse_args()
    now = datetime.now(BEIJING)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    secret = STATE / "pushplus-token"
    if args.bind:
        token = getpass("粘贴个人 pushplus token（输入隐藏），回车绑定并发送测试消息：").strip()
        if not re.fullmatch("[a-zA-Z0-9_-]{16,128}", token):
            raise SystemExit("令牌格式无效。")
        reply = post("https://www.pushplus.plus/send", dict(token=token,title="Sidera Agent 微信绑定测试",content="这是你的每日美股简报接收通道。",channel="wechat"))
        if reply.get("code") != 200:
            raise SystemExit("推送服务拒绝测试消息，请检查微信绑定和 token。")
        with os.fdopen(os.open(secret, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(token)
        print("服务已受理测试消息，请在微信内确认。")
        return
    if now.hour != 20 or not secret.exists():
        return
    with (STATE / "delivery.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = STATE / "last-accepted"
        day = now.date().isoformat()
        if marker.exists() and marker.read_text() == day:
            return
        report = post(SITE + "/api/research", {"question": "今日美股简报"})
        if not report.get("news"):
            raise SystemExit("未取得新闻，未投递。")
        reply = post("https://www.pushplus.plus/send", dict(token=secret.read_text().strip(), title=f"{day} 美股简报",content=message(report),template="markdown",channel="wechat"))
        if reply.get("code") != 200:
            raise SystemExit("微信推送未被受理，请检查 pushplus 消息记录。")
        marker.write_text(day)
        print("微信推送已受理。")


if __name__ == "__main__":
    main()
