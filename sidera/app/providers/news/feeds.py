from . import cls, jin10, tradingview, wallstreet
from .common import rss


def requests_for(client, registry, since):
    adapters = {"rss": rss, "wallstreet": rss, "jin10": jin10.fetch, "cls": cls.fetch}
    for name, cfg in registry.items():
        kind = cfg["adapter"]
        if kind == "tradingview":
            yield name, kind, tradingview.fetch(client, name, cfg, registry)
        else:
            yield name, "rss" if kind == "wallstreet" else kind, adapters[kind](client, name, cfg)
        if kind == "wallstreet":
            for channel in ("us-stock-channel", "global-channel"):
                yield name, channel, wallstreet.lives(client, name, cfg, channel, since)
