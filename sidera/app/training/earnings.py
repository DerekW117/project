"""Compact earnings facts for training, with per-row source checks."""
import re
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class Fact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=14)
    actual: str = Field(pattern=r"^-?\d+(?:\.\d+)?$")
    expected: str | None = Field(default=None, pattern=r"^-?\d+(?:\.\d+)?$")
    unit: str = Field(min_length=1, max_length=6)
    ref: int


class Point(BaseModel):
    name: str = Field(min_length=1, max_length=12)
    text: str = Field(min_length=1, max_length=46)
    ref: int


class Earnings(BaseModel):
    metrics: list[Fact] = Field(min_length=1, max_length=7)
    outlook: list[Point] = Field(max_length=4)
    call: list[Point] = Field(max_length=4)


def checked_earnings(raw, rows):
    card = Earnings.model_validate(raw)
    sources = {r["id"]:r["title"] + " " + (r["summary"] or "") for r in rows}
    def digits(text):
        return {Decimal(x) for x in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}
    for item in [*card.metrics, *card.outlook, *card.call]:
        source = sources[item.ref]
        if not digits(" ".join(str(v) for v in item.model_dump(exclude={"ref"}).values())) <= digits(source):
            raise ValueError("财报数字与引用原稿不符")
        if isinstance(item, Fact) and item.actual.startswith("-") and not re.search(r"负|亏损|[-−]", source):
            raise ValueError("负值缺少依据")
    if any("电话会" in r["title"] for r in rows) and not card.call:
        raise ValueError("遗漏电话会")
    card.metrics = [m for m in card.metrics if not re.search(r"云业务|云基建|云基础设施|云营收|云收入|cloud revenue", m.name, re.I)]
    if not card.metrics:
        raise ValueError("缺少财报核心指标")
    return card.model_dump()


RULE = """若本组为公司财报，标题可放宽到48字，写明公司、财季、业绩亮点和电话会重点或风险。
summary只写两句短结论，impact不超过48字。另返回earnings对象，格式如下：
{"metrics":[{"name":"营收","actual":"数字","expected":null,"unit":"亿美元","ref":原稿ID}],
"outlook":[{"name":"下季营收","text":"短指引","ref":原稿ID}],
"call":[{"name":"CFO","text":"电话会要点","ref":原稿ID}]}。
优先营收、净利润、营业利润、调整后EPS、自由现金流、资本开支，最多7行。净利润、营业利润各自只在有明确本季金额时列出，缺失不推算，不能用利润率或EPS代替。
不要列云业务营收和云基建营收。优先提炼多个独立快讯中的实际交付、提前周数、项目完工和现金流预计转正时间，区分已交付和管理层预测，不照抄媒体综述。actual和expected仅数字字符串，负数用负号，单位一致，预期缺失用null。
逐行引用能对应数字的同一原稿。指引与实绩分开，各留最多4条。高管电话会优先有数字的订单、交付和现金流，注明职务，不推测、不重复。
没有该项用空数组。非财报不返回earnings。原稿格式为[ID,来源,标题,正文]。"""


def available_fragments(rows, cutoff):
    """Only use short reports that were both released and collected by cutoff."""
    from datetime import datetime
    if cutoff.utcoffset() is None:
        raise ValueError("需要带时区的截止时间")
    def available(row):
        for key in ("published_at", "fetched_at"):
            if not row.get(key):
                return False
            at = datetime.fromisoformat(row[key])
            if at.utcoffset() is None or at > cutoff:
                return False
        return (len(row.get("summary") or "") <= 220
                and not re.search(r"汇总|综述|解读|一图读懂|key facts:|/articles/", row["title"]+" "+row["url"], re.I))
    return [row for row in rows if available(row)]
