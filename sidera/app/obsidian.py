"""Runtime Markdown lives under the opted-in vault's Sidera directory."""
import os
import tempfile
from pathlib import Path

import yaml
from sqlmodel import Session
from app.providers.llm.storage import value


def preferences(db: Session):
    return {"path": value(db, "obsidian.path", ""), "enabled": value(db, "obsidian.enabled", "0") == "1"}


def vault(path):
    root = Path(path).expanduser()
    if not root.is_absolute() or not (root / ".obsidian").is_dir():
        raise ValueError("请选择已有 Obsidian 仓库的绝对路径")
    return root.resolve()


def publish(path, relative, body):
    target = Path(relative)
    if target.is_absolute() or ".." in target.parts or target.suffix != ".md":
        raise ValueError("无效的 Markdown 路径")
    parent = vault(path)
    for part in ("Sidera", *target.parent.parts):
        parent /= part
        if parent.is_symlink():
            raise ValueError("输出目录含符号链接")
        parent.mkdir(exist_ok=True)
    file = parent / target.name
    if file.is_symlink():
        raise ValueError("输出文件是符号链接")
    if file.exists():
        lines = file.read_text().splitlines()
        end = lines.index("---", 1) if lines[:1] == ["---"] and "---" in lines[1:] else 0
        header = yaml.safe_load("\n".join(lines[1:end])) if end else None
        if not isinstance(header, dict) or header.get("generator") != "sidera":
            raise ValueError("已有个人笔记，保留原文件")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=parent, delete=False) as temp:
        name = temp.name
        try:
            temp.write("---\ngenerator: sidera\n---\n\n" + body)
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(name, file)
        finally:
            Path(name).unlink(missing_ok=True)
