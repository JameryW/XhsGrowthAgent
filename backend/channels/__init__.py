"""Channel Adapter SPI and CanonicalAsset package (M2)."""

from backend.channels.protocol import (
    CanonicalAsset,
    ChannelAdapter,
    ChannelComplianceResult,
    ChannelDraft,
    ChannelMetrics,
    ChannelPlatform,
    ChannelPublishResult,
    ReconcileOutcome,
    compute_draft_digest,
)
from backend.channels.registry import ChannelRegistry, get_default_channel_registry

__all__ = [
    "CanonicalAsset",
    "ChannelAdapter",
    "ChannelComplianceResult",
    "ChannelDraft",
    "ChannelMetrics",
    "ChannelPlatform",
    "ChannelPublishResult",
    "ChannelRegistry",
    "ReconcileOutcome",
    "compute_draft_digest",
    "get_default_channel_registry",
]
