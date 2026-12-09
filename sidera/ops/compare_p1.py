"""Compare both live, unranked candidate pools at a shared cutoff. Run from sidera/."""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "sidera-agent/sites/market-desk"

NODE_CHECK = """
const end = Date.parse(process.argv[2]), start = reportStart(end, false);
const jobs = [
  ...mediaJobs(start, end),
  ...DISCOVERY.map(([topic,q])=>['news','google/'+topic,()=>feedNews([topic,searchFeed(q)],start,end)]),
  ...FEEDS.map(f => ['news', f[0], () => feedNews(f, start, end)]),
  ...['us-stock-channel', 'global-channel'].map(c =>
    ['news', c, () => chineseNews(start, end, c, end-start>DAY ? 30 : 12)])
];
const results = await Promise.all(jobs.map(async ([_, name, run]) => {
  try { return {name, urls:(await run()).filter(selectedPublisher).map(n => n.url)}; }
  catch(error) { return {name, error:error.message, urls:[]}; }
}));
console.log(JSON.stringify(results));
"""


async def compare(directory):
    db = directory / "check.sqlite3"
    env = dict(os.environ, SIDERA_DB=str(db))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    node = directory / "baseline.mjs"
    node.write_text("\n".join((OLD / f).read_text() for f in ("market.mjs","media.mjs","digest.mjs")) + NODE_CHECK)
    cutoff = datetime.now(UTC).isoformat(timespec="seconds")
    legacy = await asyncio.create_subprocess_exec("node", str(node), cutoff, stdout=asyncio.subprocess.PIPE)
    current = await asyncio.create_subprocess_exec(sys.executable, "-m", "app.providers.news.collect",
                                                  "--end", cutoff, cwd=ROOT, env=env)
    (stdout, _), status = await asyncio.gather(legacy.communicate(), current.wait())
    if legacy.returncode or status:
        raise RuntimeError("采集器未正常退出")
    reports = json.loads(stdout)
    old = {url for r in reports for url in r["urls"]}
    with sqlite3.connect(db) as conn:
        new = {url for url, in conn.execute("SELECT DISTINCT url FROM news_item")}
    print({"end":cutoff, "legacy":len(old), "backend":len(new), "missing":len(old-new),
           "legacy_topic_urls":sum(len(r["urls"]) for r in reports if r["name"].startswith("google/")),
           "legacy_errors":{r["name"]:r["error"] for r in reports if "error" in r}})
    return bool(old) and len(new) >= len(old)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        sys.exit(0 if asyncio.run(compare(Path(temp))) else 1)
