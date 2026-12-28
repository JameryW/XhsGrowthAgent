"""Generalized ChannelCredential SPI preserving zero-global-fallback semantics (M2-1)."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from backend.services.xhs_credentials import (
    XHS_OUTREACH_SCOPE,
    XHS_READ_SCOPE,
    XHS_WRITE_SCOPE,
    CredentialReader,
    ProfileReader,
    load_credential,
)
from backend.services.xhs_outreach_policy import OutreachReader

__all__ = [
    "CHANNEL_OUTREACH_SCOPE",
    "CHANNEL_READ_SCOPE",
    "CHANNEL_WRITE_SCOPE",
    "ChannelCredential",
    "ChannelCredentialResolver",
    "resolve_channel_credential",
    "resolve_xhs_channel_credential",
]

CHANNEL_READ_SCOPE = "channel:read"
CHANNEL_WRITE_SCOPE = "channel:write"
CHANNEL_OUTREACH_SCOPE = "channel:outreach"

_LOCAL_EXPORT_PLATFORMS = frozenset(
    {
        "own_site",
        "newsletter",
        "podcast",
        "video",
        "notion",
        "obsidian",
        "github",
        "hongguo",
        "douyin",
        "bilibili",
        "zhihu",
        "weibo",
    }
)
_X_TOKEN_ENV_DEFAULT = "X_OAUTH2_ACCESS_TOKEN"
_ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


@dataclass(frozen=True)
class ChannelCredential:
    """Normalized credential & scope grant for any bound channel."""

    platform: str
    binding_id: str
    account_ref: str
    source: str = ""
    usable: bool = False
    scopes: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


class ChannelCredentialResolver(Protocol):
    async def resolve(
        self,
        binding_id: str,
        account_ref: str,
        config: Mapping[str, Any] | None = None,
    ) -> ChannelCredential: ...


async def resolve_xhs_channel_credential(
    binding_id: str,
    account_ref: str,
    *,
    credential_reader: CredentialReader | None = None,
    profile_reader: ProfileReader | None = None,
    outreach_reader: OutreachReader | None = None,
) -> ChannelCredential:
    """Wrap ``xhs_credentials.load_credential`` without altering its isolation contract."""
    cred = await load_credential(
        account_ref,
        reader=credential_reader,
        profile_reader=profile_reader,
        outreach_reader=outreach_reader,
    )
    raw_scopes = list(cred.scopes)
    mapped: list[str] = list(raw_scopes)
    if XHS_READ_SCOPE in raw_scopes:
        mapped.append(CHANNEL_READ_SCOPE)
    if XHS_WRITE_SCOPE in raw_scopes:
        mapped.append(CHANNEL_WRITE_SCOPE)
    if XHS_OUTREACH_SCOPE in raw_scopes:
        mapped.append(CHANNEL_OUTREACH_SCOPE)
    return ChannelCredential(
        platform="xhs",
        binding_id=binding_id,
        account_ref=account_ref,
        source=cred.source,
        usable=cred.usable or cred.profile_bound,
        scopes=tuple(dict.fromkeys(mapped)),
        metadata={"profile_bound": cred.profile_bound, "cookie_usable": cred.usable},
    )


async def resolve_channel_credential(
    platform: str,
    binding_id: str,
    account_ref: str,
    config: Mapping[str, Any] | None = None,
    *,
    xhs_credential_reader: CredentialReader | None = None,
    xhs_profile_reader: ProfileReader | None = None,
    xhs_outreach_reader: OutreachReader | None = None,
) -> ChannelCredential:
    """Resolve credential grants fail-closed per platform (never cross-fallback)."""
    plat = (platform or "").strip().lower()
    cfg = dict(config or {})

    if plat == "xhs":
        return await resolve_xhs_channel_credential(
            binding_id,
            account_ref,
            credential_reader=xhs_credential_reader,
            profile_reader=xhs_profile_reader,
            outreach_reader=xhs_outreach_reader,
        )

    if plat in _LOCAL_EXPORT_PLATFORMS:
        export_dir = str(cfg.get("export_dir") or "").strip()
        if export_dir:
            valid = bool(Path(export_dir).name)
            return ChannelCredential(
                platform=plat,
                binding_id=binding_id,
                account_ref=account_ref,
                source="binding_config",
                usable=valid,
                scopes=(CHANNEL_READ_SCOPE, CHANNEL_WRITE_SCOPE) if valid else (),
                metadata={"mode": "local_export", "export_dir": export_dir},
            )
        if cfg.get("dry_run_only") is True:
            return ChannelCredential(
                platform=plat,
                binding_id=binding_id,
                account_ref=account_ref,
                source="dry_run_policy",
                usable=True,
                scopes=(CHANNEL_READ_SCOPE,),
                metadata={"mode": "dry_run", "dry_run_only": True},
            )
        return ChannelCredential(
            platform=plat,
            binding_id=binding_id,
            account_ref=account_ref,
            source="missing",
            usable=False,
            scopes=(),
            metadata={"reason": "export_dir not configured", "mode": "local_export"},
        )

    if plat == "x":
        direct = str(cfg.get("oauth2_access_token") or cfg.get("access_token") or "").strip()
        env_name = str(cfg.get("access_token_env") or _X_TOKEN_ENV_DEFAULT).strip()
        token = direct
        if not token and _ENV_NAME_RE.match(env_name):
            if env_name == _X_TOKEN_ENV_DEFAULT:
                token = os.environ.get("X_OAUTH2_ACCESS_TOKEN", "").strip()
            else:
                token = os.environ.get(env_name, "").strip()
        export_dir = str(cfg.get("export_dir") or "").strip()
        if token:
            return ChannelCredential(
                platform=plat,
                binding_id=binding_id,
                account_ref=account_ref,
                source="binding_config" if direct else f"env:{env_name}",
                usable=True,
                scopes=(CHANNEL_READ_SCOPE, CHANNEL_WRITE_SCOPE),
                metadata={"mode": "x_api_v2_user_context", "auth": "oauth2_bearer"},
            )
        if export_dir:
            valid = bool(Path(export_dir).name)
            return ChannelCredential(
                platform=plat,
                binding_id=binding_id,
                account_ref=account_ref,
                source="binding_config",
                usable=valid,
                scopes=(CHANNEL_READ_SCOPE, CHANNEL_WRITE_SCOPE) if valid else (),
                metadata={"mode": "local_export", "export_dir": export_dir},
            )
        if cfg.get("dry_run_only") is True:
            return ChannelCredential(
                platform=plat,
                binding_id=binding_id,
                account_ref=account_ref,
                source="dry_run_policy",
                usable=True,
                scopes=(CHANNEL_READ_SCOPE,),
                metadata={"mode": "dry_run", "dry_run_only": True},
            )
        return ChannelCredential(
            platform=plat,
            binding_id=binding_id,
            account_ref=account_ref,
            source="missing",
            usable=False,
            scopes=(),
            metadata={
                "reason": "x OAuth 2.0 user access token or export_dir not configured",
                "mode": "x_api_v2_user_context",
            },
        )

    if plat in {"wechat_mp", "jike"}:
        has_token = bool(str(cfg.get("api_token") or cfg.get("app_id") or "").strip())
        if has_token:
            return ChannelCredential(
                platform=plat,
                binding_id=binding_id,
                account_ref=account_ref,
                source="binding_config",
                usable=True,
                scopes=(CHANNEL_READ_SCOPE, CHANNEL_WRITE_SCOPE),
                metadata={"mode": "configured"},
            )
        return ChannelCredential(
            platform=plat,
            binding_id=binding_id,
            account_ref=account_ref,
            source="missing",
            usable=False,
            scopes=(),
            metadata={"reason": f"channel credential not configured for {plat}"},
        )

    return ChannelCredential(
        platform=plat,
        binding_id=binding_id,
        account_ref=account_ref,
        source="unsupported",
        usable=False,
        scopes=(),
        metadata={"reason": f"unsupported platform {plat!r}"},
    )
