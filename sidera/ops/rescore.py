"""Score recent unlabelled stories again with every current label. Run from sidera/ while the backend is up.

.venv/bin/python ops/rescore.py --hours 24
"""
import argparse
import asyncio
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.connection import database_path, engine_for  # noqa: E402
from app.markets import VIEWS  # noqa: E402
from app.providers.llm.gateway import Gateway  # noqa: E402
from app.training.scoring import rescore  # noqa: E402


async def main(hours, views, workers):
    from app.providers.llm.meter import peak
    while peak(datetime.now(UTC)):
        await asyncio.sleep(60)
    engine = engine_for(database_path())
    gateway = Gateway(engine)
    since = datetime.now(UTC) - timedelta(hours=hours)
    try:
        for view in views:
            print(await rescore(engine, gateway, since, view, workers=workers, defer_peak=True), flush=True)
    finally:
        await gateway.local.close()
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--view", choices=list(VIEWS), action="append")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    asyncio.run(main(args.hours, args.view or list(VIEWS), args.workers))
