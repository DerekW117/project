"""Content-based market tags. Worldwide items can be reviewed from either desk."""
import re
from typing import Literal

View = Literal["美股", "中国市场"]
VIEWS = ("美股", "中国市场")
PATTERNS = {
    "A股": r"A\s*股|沪深|沪指|上交所|深交所|科创板|创业板|中国人民银行|中国央行|证监会|国务院|央行公开市场|中央经济工作会议|人民币|茅台|宁德时代|中芯国际|\b\d{6}\.(SH|SZ|SS|BJ)\b|Shanghai Stock Exchange|PBOC|CSRC|China.s central bank",
    "港股": r"港股|港交所|港元|恒生|恒指|港资|香港联交所|腾讯|小米集团|阿里健康|中芯国际|\b\d{4,5}\.HK\b|Hang Seng|Hong Kong (stock|market|exchange)|HKEX",
    "美股": r"美股|美联储|美国|纳斯达克|纽交所|标普|道琼斯|英伟达|特斯拉|苹果公司|特朗普|黄仁勋|\b(Fed|FOMC|U\.?S\.?|Wall Street|NASDAQ|NYSE|OpenAI|Anthropic|Nvidia|Tesla|AMD|Microsoft|Apple|Amazon)\b",
}
RULES = {name: re.compile(pattern, re.I) for name, pattern in PATTERNS.items()}


def classify(title, summary="", channel=""):
    found = [name for name, pattern in RULES.items() if pattern.search(title + " " + summary)]
    if channel in {"A股公告速递", "速读公告"} and "A股" not in found:
        found.append("A股")
    if not found:
        hint = {"a-stock-channel":"A股", "us-stock-channel":"美股", "hk-stock-channel":"港股"}.get(channel)
        return [hint or "全球"]
    return found


def preferred(markets):
    return "中国市场" if "A股" in markets or "港股" in markets else "美股"
