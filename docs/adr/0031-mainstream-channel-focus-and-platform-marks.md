# ADR-0031: Focus Public Channels on 8 Mainstream Platforms with Platform Marks

- Status: Accepted
- Date: 2026-12-28

## Context

M21 expanded the registry to 16 adapters so that niche/technical channels (`own_site`, `newsletter`, `jike`, `podcast`, `video`, `notion`, `obsidian`, `github`) and five new mainstream platforms shared one SPI. The public Showcase then presented all 16 as equivalent cards and the channel governance select listed all 16 raw IDs. User feedback was that this felt bloated with niche channels and lacked clear identities for the major platforms: *"去掉一些小众，不同渠道用平台特有标识展示"*.

## Decision

1. **Eight mainstream platforms become the public focus**: `xhs`, `x`, `hongguo`, `douyin`, `bilibili`, `zhihu`, `weibo`, `wechat_mp`. The Showcase `#channels` matrix, hero/SEO copy, README matrix, GitHub description and the primary bind-channel picker show only these eight.
2. **Dedicated platform marks**: add `frontend/src/components/PlatformMark.vue`, an inline-SVG brand-tile component with distinct marks and colors for X, Xiaohongshu, Hongguo Short Drama, Douyin, Bilibili, Zhihu, Weibo and WeChat Official Account. It is used in the Showcase channel matrix, the six sample-case cards, bound-channel rows in channel governance, and Multi-Channel Studio run cards. Legacy/unknown adapters fall back to a neutral two-letter tile.
3. **No backend contract break**: all 16 adapters remain registered in `ChannelRegistry` and `GET /api/channels/adapters` still returns them. Existing bindings, archives, API routes, database schema, `ChannelPlatform` values and tests stay valid. The eight compatibility adapters remain usable through the API and continue to work for existing bindings; the knowledge-import button remains available on already-bound knowledge-vault channels.
4. **Primary bind picker trimmed**: the UI add-channel select now offers only the eight mainstream platforms; the obsolete "knowledge source dir" field is removed from the primary bind form (knowledge import remains available for existing bindings via the channel-specific button/API).
5. **Documentation explains the split**: README and configuration docs list the eight mainstream platforms and note separately that the eight compatibility adapters are retained for advanced local exports/knowledge workflows. Six existing Showcase samples remain unchanged in content but now carry platform marks.

## Consequences

- The public product story is clearer and more mainstream-focused, and each major channel is recognizable at a glance.
- Existing niche bindings are not deleted or hidden from their runtime; they are simply not promoted in the public matrix or primary picker. No data migration is required.
- `GET /api/channels/adapters` remains a 16-adapter registry for integration compatibility; docs explicitly distinguish eight primary from eight compatibility adapters.
- Adding another mainstream platform later only requires registering its adapter, adding it to the primary list and providing its platform mark.

## Alternatives considered

- **Delete the eight compatibility adapters entirely.** Rejected: it would break existing bindings, archives, knowledge import and the M2–M21 compatibility contract, and was not necessary to satisfy the presentation request.
- **Keep all 16 channels visible but group them.** Rejected after user feedback that niche channels should be removed from the public presentation and major platforms should carry their own identities.
- **Use external logo image URLs.** Rejected: third-party hotlinks create availability and privacy dependencies; inline SVG marks keep the public page self-contained and consistent with the Atelier token system.
