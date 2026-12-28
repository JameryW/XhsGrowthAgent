"""Deterministic ChannelAdapter registry (M2-2)."""

from __future__ import annotations

from backend.channels.editorial.adapter import (
    BilibiliChannelAdapter,
    DouyinChannelAdapter,
    WeiboChannelAdapter,
    ZhihuChannelAdapter,
)
from backend.channels.hongguo.adapter import HongguoChannelAdapter
from backend.channels.knowledge.adapter import KnowledgeVaultAdapter
from backend.channels.own_site.adapter import OwnSiteChannelAdapter
from backend.channels.podcast.adapter import PodcastChannelAdapter
from backend.channels.protocol import ChannelAdapter, ChannelPlatform
from backend.channels.short_insight.adapter import ShortInsightChannelAdapter
from backend.channels.video.adapter import VideoChannelAdapter
from backend.channels.wechat_mp.adapter import WechatMpChannelAdapter
from backend.channels.x.adapter import XChannelAdapter
from backend.channels.xhs.adapter import XhsChannelAdapter

__all__ = ["ChannelRegistry", "get_default_channel_registry"]


class ChannelRegistry:
    """In-process registry mapping platform ids to ChannelAdapter instances."""

    def __init__(self) -> None:
        self._adapters: dict[str, ChannelAdapter] = {}

    def register(self, adapter: ChannelAdapter) -> None:
        self._adapters[adapter.platform] = adapter

    def get(self, platform: str) -> ChannelAdapter | None:
        return self._adapters.get((platform or "").strip().lower())

    def require(self, platform: ChannelPlatform | str) -> ChannelAdapter:
        adapter = self.get(platform)
        if adapter is None:
            raise KeyError(f"no channel adapter registered for platform {platform!r}")
        return adapter

    def list_adapters(self) -> list[dict[str, object]]:
        return [
            {
                "platform": adapter.platform,
                "capabilities": sorted(adapter.capabilities),
            }
            for adapter in sorted(self._adapters.values(), key=lambda a: a.platform)
        ]


_DEFAULT_REGISTRY: ChannelRegistry | None = None


def get_default_channel_registry() -> ChannelRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        reg = ChannelRegistry()
        reg.register(XhsChannelAdapter())
        reg.register(OwnSiteChannelAdapter("own_site"))
        reg.register(OwnSiteChannelAdapter("newsletter"))
        reg.register(WechatMpChannelAdapter())
        reg.register(ShortInsightChannelAdapter("jike"))
        reg.register(XChannelAdapter("x"))
        reg.register(PodcastChannelAdapter())
        reg.register(VideoChannelAdapter())
        reg.register(KnowledgeVaultAdapter("notion"))
        reg.register(KnowledgeVaultAdapter("obsidian"))
        reg.register(KnowledgeVaultAdapter("github"))
        reg.register(HongguoChannelAdapter("hongguo"))
        reg.register(DouyinChannelAdapter("douyin"))
        reg.register(BilibiliChannelAdapter("bilibili"))
        reg.register(ZhihuChannelAdapter("zhihu"))
        reg.register(WeiboChannelAdapter("weibo"))
        _DEFAULT_REGISTRY = reg
    return _DEFAULT_REGISTRY
