import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import app
from research import BEIJING, history, horizon, simulate


class ResearchTests(unittest.TestCase):
    def test_signal_cannot_capture_its_own_price_jump(self):
        bars = list(enumerate([100] * 20 + [110, 121, 108.9]))
        out = simulate(bars)
        self.assertAlmostEqual(out["strategy_pct"], -10.0)
        self.assertAlmostEqual(out["hold_pct"], -1.0)
        self.assertEqual(out["max_drawdown_pct"], -10.0)

    def test_explicit_month_beats_model_guess(self):
        self.assertEqual(horizon("比较英伟达和AMD最近一个月的表现", 63), 21)
        self.assertEqual(horizon("它们近一周呢？", 21), 5)

    def test_partial_trading_day_excluded(self):
        day = 1796221800  # 2026-12-02 09:30 New York
        data = {
            "timestamp": [day - 86400, day],
            "indicators": {"adjclose": [{"adjclose": [100, 105]}]},
            "meta": {
                "instrumentType": "ETF",
                "exchangeTimezoneName": "America/New_York",
                "currentTradingPeriod": {"regular": {"start": day, "end": day + 23400}},
            },
        }
        with patch("research.chart", return_value=data):
            self.assertEqual(
                len(history("SPY", datetime.fromtimestamp(day + 300, BEIJING))), 1
            )
            self.assertEqual(
                len(history("SPY", datetime.fromtimestamp(day + 23400, BEIJING))), 2
            )

    def test_saved_template_and_watchlist_round_trip(self):
        with (
            tempfile.TemporaryDirectory() as scratch,
            patch.object(app, "LOCAL", Path(scratch)),
        ):
            app.note("watch", "nvda")
            app.note("watch", "NVDA")
            app.note("play", "比较我的自选股")
            self.assertEqual(app.state()["watch"], ["NVDA"])
            self.assertEqual(app.state()["play"], ["比较我的自选股"])
            app.note("watch", "NVDA", True)
            self.assertFalse(app.state()["watch"])


if __name__ == "__main__":
    unittest.main()
