from . import cls, jin10, tradingview, wallstreet, zaobao
from .common import rss


def requests_for(client, registry, since):
    adapters = {"zaobao": zaobao.fetch, "rss": rss, "wallstreet": rss, "jin10": jin10.fetch, "cls": cls.fetch}
    for name, cfg in registry.items():
        kind = cfg["adapter"]
        if kind == "tradingview":
            yield name, kind, tradingview.fetch(client, name, cfg, registry)
        else:
            yield name, "rss" if kind == "wallstreet" else kind, adapters[kind](client, name, cfg)
        if kind == "cls":
            for subject, url in cfg.get("subjects", {}).items():
                yield name, subject, cls.subject(client, name, cfg, url)
        if kind == "wallstreet":
            for channel in cfg["channels"]:
                yield name, channel, wallstreet.lives(client, name, cfg, channel, since)
