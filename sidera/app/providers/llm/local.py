"""Run the already installed llama.cpp and Qwen GGUF in a private local process."""
import asyncio
import os
import secrets
import socket
from pathlib import Path

import httpx

from app.db.connection import ROOT


def files():
    legacy = Path.home() / "Documents/ChatGPT/AI投研助手/.local"
    for root in [Path(os.environ["SIDERA_QWEN_HOME"])] if "SIDERA_QWEN_HOME" in os.environ else [ROOT / "data/qwen", ROOT.parent / "sidera-agent/.local", legacy]:
        binary, model = root / "llama/llama-server", root / "models/qwen.gguf"
        if os.access(binary, os.X_OK) and model.is_file():
            return binary, model
    return None


class LocalServer:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.process = None
        self.ready = False

    async def endpoint(self):
        async with self.lock:
            if self.ready and self.process.returncode is None:
                return self.url, self.token
            paths = files()
            if paths is None:
                raise RuntimeError("找不到已安装的本地模型")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            self.url = f"http://127.0.0.1:{port}/v1"
            self.token = secrets.token_urlsafe(32)
            self.process = await asyncio.create_subprocess_exec(
                str(paths[0]), "-m", str(paths[1]), "--alias", "qwen-local", "-c", "8192", "-np", "1",
                "--host", "127.0.0.1", "--port", str(port), "--offline", "--no-webui", "--no-warmup",
                "--reasoning", "off", "--api-key", self.token,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            self.ready = False
            async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
                for _ in range(180):
                    if self.process.returncode is not None:
                        break
                    try:
                        if (await client.get(f"http://127.0.0.1:{port}/health")).is_success:
                            self.ready = True
                            return self.url, self.token
                    except httpx.HTTPError:
                        pass
                    await asyncio.sleep(0.5)
            await self.close()
            raise RuntimeError("本地模型启动失败")

    async def close(self):
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), 5)
            except TimeoutError:
                self.process.kill()
                await self.process.wait()
        self.ready = False
