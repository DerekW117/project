"""Manage one private llama.cpp process for the lifetime of the application."""

import atexit
import json
import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".local"


class LocalModel:
    def __init__(self):
        self.process = None
        self.lock = threading.Lock()
        self.key = secrets.token_urlsafe(32)
        self.http = requests.Session()
        self.http.trust_env = False
        atexit.register(self.close)

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def start(self):
        if self.process and self.process.poll() is None:
            return
        binary = LOCAL / "llama/llama-server"
        model = LOCAL / "models/qwen.gguf"
        if not (model.is_file() and binary.is_file()):
            raise RuntimeError("本地模型或运行程序缺失，请按 README 的安装步骤恢复。")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        with (LOCAL / "model.log").open("w") as log:
            self.process = subprocess.Popen(
                [
                    str(binary),
                    "-m",
                    str(model),
                    "-c",
                    "8192",
                    "-np",
                    "1",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--api-key",
                    self.key,
                    "--no-webui",
                    "--no-warmup",
                    "--offline",
                    "--reasoning",
                    "off",
                ],
                stdout=log,
                stderr=log,
            )
        for _ in range(180):
            if self.process.poll() is not None:
                break
            try:
                if self.http.get(self.url + "/health", timeout=1).ok:
                    return
            except requests.ConnectionError:
                pass
            time.sleep(0.5)
        self.close()
        raise RuntimeError("本地模型启动失败，详情见 .local/model.log。")

    def structured(self, system, payload, schema, limit):
        with self.lock:
            self.start()
            reply = self.http.post(
                self.url + "/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.key}"},
                json={
                    "messages": [
                        {
                            "role": "system",
                            "content": system
                            + " 输出紧凑 JSON，遵循此结构："
                            + json.dumps(schema, ensure_ascii=False),
                        },
                        {
                            "role": "user",
                            "content": json.dumps(payload, ensure_ascii=False),
                        },
                    ],
                    "temperature": 0,
                    "max_tokens": limit,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "research",
                            "strict": True,
                            "schema": schema,
                        },
                    },
                },
                timeout=(5, 240),
            )
            reply.raise_for_status()
            choice = reply.json()["choices"][0]
            if choice.get("finish_reason") == "length" and not choice["message"][
                "content"
            ].strip().endswith("}"):
                raise RuntimeError("本地模型回复超出长度，请缩小研究范围重试。")
            return json.loads(choice["message"]["content"])
