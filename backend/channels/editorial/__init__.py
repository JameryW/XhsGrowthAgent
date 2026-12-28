"""Native editorial bundles for Douyin, Bilibili, Zhihu and Weibo."""

from backend.channels.editorial.adapter import (
    BilibiliChannelAdapter,
    DouyinChannelAdapter,
    WeiboChannelAdapter,
    ZhihuChannelAdapter,
)

__all__ = [
    "BilibiliChannelAdapter",
    "DouyinChannelAdapter",
    "WeiboChannelAdapter",
    "ZhihuChannelAdapter",
]
