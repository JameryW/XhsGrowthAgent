"""Channel credential SPI package."""

from backend.services.credentials.protocol import (
    CHANNEL_OUTREACH_SCOPE,
    CHANNEL_READ_SCOPE,
    CHANNEL_WRITE_SCOPE,
    ChannelCredential,
    ChannelCredentialResolver,
    resolve_channel_credential,
    resolve_xhs_channel_credential,
)

__all__ = [
    "CHANNEL_OUTREACH_SCOPE",
    "CHANNEL_READ_SCOPE",
    "CHANNEL_WRITE_SCOPE",
    "ChannelCredential",
    "ChannelCredentialResolver",
    "resolve_channel_credential",
    "resolve_xhs_channel_credential",
]
