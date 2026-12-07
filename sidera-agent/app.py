"""Local investing agent, desktop entry point and daily-report CLI."""

import argparse
import json
import os
import signal
import sqlite3
import sys
import threading
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import requests

from local_model import LOCAL, ROOT
from research import BRIEF, SYMBOL, research

PORT = 8764
ADDRESS = f"127.0.0.1:{PORT}"
URL = "http://" + ADDRESS
BUSY = threading.Lock()


@contextmanager
def db():
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    conn = sqlite3.connect(LOCAL / "research.sqlite", timeout=10)
    try:
        with conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS notes(kind TEXT, value TEXT, PRIMARY KEY(kind,value))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, question TEXT, time TEXT, body TEXT)"
            )
            yield conn
    finally:
        conn.close()


def notes(conn, kind):
    return [
        r[0]
        for r in conn.execute(
            "SELECT value FROM notes WHERE kind=? ORDER BY rowid", (kind,)
        )
    ]


def state():
    with db() as c:
        history = c.execute(
            "SELECT id,question,time FROM reports ORDER BY id DESC LIMIT 50"
        )
        return {k: notes(c, k) for k in ("watch", "thesis", "play")} | {
            "history": [{"id": i, "question": q, "time": t} for i, q, t in history]
        }


def note(kind, value, remove=False):
    if kind not in ("watch", "thesis", "play") or not isinstance(value, str):
        raise ValueError("无效的研究设置")
    value = value.strip()
    if not 1 <= len(value) <= 300:
        raise ValueError("请输入 1 至 300 字")
    if kind == "watch":
        value = value.upper()
        if not SYMBOL.fullmatch(value):
            raise ValueError("请输入单个行情代码，例如 NVDA 或 BRK-B")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if remove:
            c.execute("DELETE FROM notes WHERE kind=? AND value=?", (kind, value))
        elif value not in notes(c, kind):
            if len(notes(c, kind)) >= {"watch": 10, "thesis": 8, "play": 20}[kind]:
                raise ValueError("已达到数量上限，请先移除一项")
            c.execute("INSERT INTO notes VALUES (?,?)", (kind, value))


def report(report_id):
    with db() as c:
        row = c.execute("SELECT body FROM reports WHERE id=?", (report_id,)).fetchone()
    if not row:
        raise ValueError("研究记录不存在")
    return json.loads(row[0]) | {"id": int(report_id)}


def run(question, parent=None, daily=False):
    with db() as c:
        watch, theses = notes(c, "watch"), notes(c, "thesis")
    previous = None
    if parent:
        prior = report(int(parent))
        previous = {k: prior[k] for k in ("question", "symbols", "points", "time")}
    result = research(question, watch, theses, previous, daily)
    with db() as c:
        cursor = c.execute(
            "INSERT INTO reports(question,time,body) VALUES(?,?,?)",
            (question, result["time"], json.dumps(result, ensure_ascii=False)),
        )
        return result | {"id": cursor.lastrowid}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, content_type="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def local(self):
        return self.headers.get("Host") == ADDRESS

    def do_GET(self):
        if not self.local():
            return self.reply(403, {"error": "限本机访问"})
        path = urlsplit(self.path).path
        if path in ("/", "/ui.js"):
            name, mime = (
                ("index.html", "text/html")
                if path == "/"
                else ("ui.js", "application/javascript")
            )
            return self.reply(200, (ROOT / name).read_bytes(), mime + "; charset=utf-8")
        if path == "/api/state":
            return self.reply(200, state())
        if path == "/api/health":
            return self.reply(200, {"app": "local-market-agent"})
        if path.startswith("/api/report/") and path.split("/")[-1].isdigit():
            try:
                return self.reply(200, report(int(path.split("/")[-1])))
            except ValueError as exc:
                return self.reply(404, {"error": str(exc)})
        self.reply(404, {"error": "找不到页面"})

    def do_POST(self):
        if (
            not self.local()
            or self.headers.get("Origin") != URL
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, {"error": "请在本机投研界面操作"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16000:
                raise ValueError("请求长度无效")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise TypeError("无效请求")
            if self.path == "/api/notes":
                note(data["kind"], data["value"], data.get("remove", False))
                return self.reply(200, state())
            if self.path == "/api/research":
                if not BUSY.acquire(blocking=False):
                    return self.reply(
                        409, {"error": "另一项研究正在生成，请稍后再试。"}
                    )
                try:
                    question = data["question"]
                    if not isinstance(question, str):
                        raise TypeError("请输入问题")
                    return self.reply(
                        200, run(question, data.get("parent"), question == BRIEF)
                    )
                finally:
                    BUSY.release()
            self.reply(404, {"error": "找不到操作"})
        except (KeyError, ValueError, TypeError) as exc:
            self.reply(400, {"error": str(exc)})
        except (OSError, RuntimeError, sqlite3.Error, requests.RequestException) as exc:
            self.reply(503, {"error": "研究未完成：" + str(exc)})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["serve", "daily", "ask"], nargs="?", default="serve"
    )
    parser.add_argument("question", nargs="?")
    parser.add_argument("--open", action="store_true")
    a = parser.parse_args()
    if a.command != "serve":
        if a.command == "ask" and not a.question:
            parser.error("ask 需要一个问题")
        result = run(
            BRIEF if a.command == "daily" else a.question, daily=a.command == "daily"
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        try:
            existing = requests.get(URL + "/api/health", timeout=2).json()
        except (requests.RequestException, ValueError):
            existing = {}
        if existing.get("app") != "local-market-agent":
            raise
        if a.open:
            webbrowser.open(URL)
        return
    print("本地投研助手 " + URL, flush=True)
    if a.open:
        webbrowser.open(URL)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with server:
        server.serve_forever()


if __name__ == "__main__":
    os.umask(0o077)
    main()
