"""Seal the two workbench exports. Never write plaintext outside ignored data/."""
import argparse
import gzip
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

import httpx
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
KEY = DATA / "training-backup.key"
SNAPSHOT = ROOT / "training" / "feedback.json.gz.fernet"
VIEWS = ("美股", "中国市场")


def export():
    rows = []
    with httpx.Client(trust_env=False, timeout=60) as client:
        for view in VIEWS:
            response = client.get("http://127.0.0.1:8765/api/train/export",
                                  params={"perspective": view})
            rows.extend(response.raise_for_status().json())
    fields = ("id", "news_item_id", "perspective", "label", "rating",
              "impact_correct", "transcript", "voice_reason", "event_id")
    with sqlite3.connect((DATA / "sidera.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
        expected = db.execute("SELECT " + ",".join(fields) + " FROM feedback ORDER BY id").fetchall()
    actual = [tuple(row[k] for k in fields) for row in rows]
    if not expected or sorted(actual) != expected:
        raise ValueError("Export differs from database, refusing to replace the snapshot")
    return rows


def run(action):
    DATA.mkdir(exist_ok=True)
    if action == "seal" and not KEY.exists():
        if SNAPSHOT.exists():
            raise FileNotFoundError("Restore your original training-backup.key first")
        with os.fdopen(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(Fernet.generate_key())
    box = Fernet(KEY.read_bytes())
    if action == "seal":
        rows = export()
        raw = json.dumps(rows, ensure_ascii=False).encode()
        encrypted = box.encrypt(gzip.compress(raw))
        if gzip.decompress(box.decrypt(encrypted)) != raw:
            raise ValueError("Snapshot round trip failed")
        with NamedTemporaryFile(dir=SNAPSHOT.parent, delete=False) as f:
            f.write(encrypted)
        Path(f.name).replace(SNAPSHOT)
    raw = gzip.decompress(box.decrypt(SNAPSHOT.read_bytes()))
    rows = json.loads(raw)
    if action == "extract":
        with os.fdopen(os.open(DATA / "feedback-restored.json",
                              os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(raw)
    print({view: sum(row["perspective"] == view for row in rows) for view in VIEWS})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("seal", "verify", "extract"))
    run(parser.parse_args().action)
