"""Read-only cost report. UTC timestamps, [start, end)."""
import argparse
import re
import sqlite3
from datetime import datetime, UTC, timedelta
from app.db.connection import database_path


def observe(start, hours):
    path = database_path()
    end = start + timedelta(hours=hours)
    now = datetime.now(UTC).replace(tzinfo=None)
    print(start, min(now,end), "完整" if now >= end else "观察中")
    with sqlite3.connect(f"file:{path}?mode=ro",uri=True) as db:
        for row in db.execute("""
            SELECT task,coalesce(origin,'历史未区分'),model,count(*),sum(success),
                   round(sum(cost),9),sum(cache_hit),sum(cache_miss)
            FROM llm_call WHERE called_at>=? AND called_at<?
            GROUP BY 1,2,3 ORDER BY 6 DESC""", (str(start),str(min(now,end)))):
            print(*row)
    latest = {}
    for line in (path.parent/"launchd/backend.log").open(errors="replace"):
        m = re.search(r"training coverage (\S+) (\S+) pending24h=(\d+)/(\d+)",line)
        if m and start <= datetime.fromisoformat(m[1]).replace(tzinfo=None) < end:
            latest[m[2]] = m[0]
    print(*latest.values(),sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("start",type=datetime.fromisoformat)
    parser.add_argument("hours",type=int)
    args = parser.parse_args()
    observe(args.start,args.hours)
