"""Eligibility for automatic training questions, independent of the scoring provider."""
import re
from datetime import timedelta

from sqlmodel import select

from app.db.models import Feedback, NewsItem, Watchlist

LEADERS = re.compile(
    r"英伟达|黄仁勋|台积电|三星电子|海力士|美光|闪迪|铠侠|博通|阿斯麦|英特尔|"
    r"特斯拉|马斯克|微软|谷歌|亚马逊|苹果公司|苹果发布|甲骨文|华为|腾讯|阿里巴巴|"
    r"阿里云|小米集团|中芯国际|宁德时代|比亚迪|寒武纪|海光信息|中际旭创|新易盛|"
    r"工业富联|北方华创|中微公司|长江存储|长鑫存储|百度|字节跳动|智谱|通义千问|"
    r"OpenAI|Anthropic|DeepSeek|MiniMax|NVIDIA|SpaceX|ASML|Meta\b|AMD\b|TSMC", re.I)
POLICY = re.compile(
    r"美联储|特朗普.{0,30}(利率|降息|加息|关税|伊朗|协议|出口|制裁|签署)|FOMC|美国.{0,10}(非农|ADP|CPI|PCE|PPI|初请|失业率|通胀)|"
    r"中国人民银行|中国央行|央行降[准息]|证监会|国务院|中央经济工作会议|"
    r"上交所|深交所|港交所|香港联交所|出口管制|芯片法案|霍尔木兹|伊朗.{0,20}(协议|谈判|石油|原油|制裁|停火)")
INDUSTRY = re.compile(
    r"半导体|小鹏|无问芯穹|国产算力|昇腾|千问|豆包|Kimi|月之暗面|HBM|DRAM|NAND|内存|存储芯片|光模块|光通信|光刻机|晶圆|AI芯片|AI算力|"
    r"大模型|数据中心|后量子|加密迁移|加密技术|网络安全|人工智能", re.I)
NOISE = re.compile(
    r"涨停|跌停|涨跌不一|股价.{0,8}[涨跌]|(?:盘中|夜盘|盘前|盘后|股指|股市|概念股|科技股).{0,14}[涨跌]|"
    r"美债收益率.{0,12}[涨跌]|美债.{0,6}走[高低]|盯盘神器|要闻速览|市场综述|盘前综述|收盘综述|要闻速递|要闻汇总|一周回顾|抛售潮|行情回顾|市场情绪|"
    r"油价.{0,6}[涨跌]|原油期货.{0,6}[涨跌]|金价.{0,6}[涨跌]|早盘走强|集体走[强弱]")
ROUTINE = re.compile(
    r"回购|增持|减持|持股计划|股权激励|股权质押|解除质押|限售股|解禁上市|"
    r"注册证书|药品注册证|不涉及|异动公告|异常波动|龙虎榜|股东大会通知")
FOREIGN = re.compile(
    r"新西兰联储|澳洲联储|澳大利亚央行|英国央行|欧洲央行|欧央行|日本央行|瑞士央行|"
    r"加拿大央行|英国.{0,12}(GDP|就业|通胀)|PMI|采购经理指数", re.I)
ISSUER = re.compile(r"^(?:【)?([\u4e00-\u9fffA-Za-z0-9]{2,12})[：:]")
WIRE = re.compile(r"^(?:财联社|金十数据)\d+月\d+日[讯电][，：]?")


def normalized(title):
    title = re.sub(r"(?:财联社|金十数据)\d+月\d+日(?:电|讯)[，：]?", "", title)
    return re.sub(r"[^\w]", "", title.casefold())


# Limit recurring stories to one question per release, including paraphrased headlines.
TOPICS = [
    (r"OpenAI|Anthropic", r"营收|收入", r"不及|低于|低近|落后|未达"),
    (r"台积电|博通|美光|英伟达", r"营收|收入", r"同比|环比|增长|分析师预期"),
    (r"黄仁勋", r"听证", r"国会|参议院|众议院"),
    (r"美联储理事[一-龥]{2,4}(?=：)", r"通胀", r"预期"),
    (r"霍尔木兹", r"油轮", r"爆炸|遇袭|起火|触雷"),
    (r"港交所|香港联交所", r"主板", r"创业板|GEM|两板"),
]


def topic(title):
    for index, (subject, fact, detail) in enumerate(TOPICS):
        match = re.search(subject, title, re.I)
        if match and re.search(fact, title) and re.search(detail, title):
            return index, match[0].casefold().replace("香港联交所", "港交所")
    return None


class Preferences:
    def __init__(self, db):
        self.names = set()
        self.symbols = set()
        for watch in db.exec(select(Watchlist)):
            if watch.name.strip():
                self.names.add(watch.name.strip().casefold())
            if watch.symbol:
                self.symbols.add(watch.symbol.upper())
        self.rejected = set()
        self.reviewed_clusters = set()
        self.reviewed_titles = set()
        self.dates = {}
        self.has_feedback = False
        rows = db.exec(select(NewsItem.title, NewsItem.cluster_id, NewsItem.published_at, Feedback.label)
                       .join(Feedback, Feedback.news_item_id == NewsItem.id)
                       .order_by(Feedback.id))
        for title, cluster, date, label in rows:
            self.remember(title, date)
            if cluster:
                self.reviewed_clusters.add(cluster)
            self.reviewed_titles.add(normalized(title))
            self.has_feedback = True
            match = ISSUER.match(WIRE.sub("", title))
            if match:
                issuer = match[1]
                if label == "没用":
                    self.rejected.add(issuer)
                else:
                    self.rejected.discard(issuer)

    def remember(self, title, date):
        key = topic(title)
        if key:
            self.dates.setdefault(key, []).append(date)

    def accepts(self, item):
        if any(abs(item.published_at - date) < timedelta(days=3)
               for date in self.dates.get(topic(item.title), ())):
            return False
        title = WIRE.sub("", item.title)
        if title.startswith("【") and title.find("】") > 10:
            title = title.split("】", 1)[0][1:]
        if item.cluster_id in self.reviewed_clusters or normalized(title) in self.reviewed_titles:
            return False
        if NOISE.search(title):
            return False
        watched = self.symbols.intersection(s.upper() for s in item.symbols) or any(
            name in title.casefold() for name in self.names)
        if watched:
            return True
        if FOREIGN.search(title) and not POLICY.search(title):
            return False
        issuer = ISSUER.match(title)
        if issuer and issuer[1] in self.rejected and not LEADERS.search(issuer[1]) and not POLICY.search(issuer[1]):
            return False
        if issuer and LEADERS.search(issuer[1]):
            return True
        if ROUTINE.search(title):
            return bool(LEADERS.search(title) and not issuer)
        if POLICY.search(title) or LEADERS.search(title):
            return True
        if "A股" in item.markets or "港股" in item.markets:
            if issuer or re.search(r"股份|公司公告|控股股东|子公司|拟以|中标|董事会", title):
                return False
        return not self.has_feedback or bool(INDUSTRY.search(title))
