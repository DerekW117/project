"""Read-only Beijing-day score costs and 24h coverage, including incomplete days."""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "sidera.sqlite3"
REPORT = """
WITH calls AS (
 SELECT date(called_at,'+8 hours') d, called_at, cost, billing_state, success,
        sum(cost) OVER (PARTITION BY date(called_at,'+8 hours') ORDER BY called_at,id) running
 FROM llm_call WHERE task='news_score' AND called_at>=datetime('now','+8 hours','start of day','-7 days','-8 hours')
), fees AS (
 SELECT d,count(*) attempts,sum(success) successes,round(avg(cost),7) average,
        round(sum(cost),7) booked,round(sum(CASE WHEN billing_state='estimated' THEN cost ELSE 0 END),7) estimated,
        min(CASE WHEN running>=? THEN time(called_at,'+8 hours') END) first_crossing
 FROM calls GROUP BY d
), items AS (
 SELECT date(n.fetched_at,'+8 hours') d,count(*) added,
        round(100.0*avg(u.scored_at IS NULL OR julianday(u.scored_at)>julianday(n.published_at)+1),1) us_missing_pct,
        round(100.0*avg(c.scored_at IS NULL OR julianday(c.scored_at)>julianday(n.published_at)+1),1) cn_missing_pct
 FROM news_item n
 LEFT JOIN training_score u ON u.news_item_id=n.id AND u.perspective='美股'
 LEFT JOIN training_score c ON c.news_item_id=n.id AND c.perspective='中国市场'
 WHERE n.fetched_at>=datetime('now','+8 hours','start of day','-7 days','-8 hours')
 GROUP BY 1
)
SELECT * FROM (SELECT d FROM items UNION SELECT d FROM fees)
LEFT JOIN fees USING(d) LEFT JOIN items USING(d) ORDER BY d
"""

if __name__ == "__main__":
    with sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True) as db:
        limit = float(db.execute("SELECT coalesce((SELECT value FROM setting WHERE name='daily_limit'),'1')").fetchone()[0])
        print("Daily USD limit", limit, "first_crossing uses today's 50% cap")
        result = db.execute(REPORT, (limit / 2,))
        print(*(field[0] for field in result.description))
        for row in result:
            print(*row)
