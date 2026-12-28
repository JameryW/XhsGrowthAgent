# ADR-0030: Multi-Platform Channel Expansion — X API v2, Hongguo Short Drama and Editorial Bundles

- Status: Accepted
- Date: 2026-12-28

## Context

The M2–M9 channel SPI had eleven registered plugins, but the coverage was uneven:

- `x` was only a short-thread draft generator whose generic adapter returned `failed` for every real publish and counted characters with Python `len()` instead of X's weighted length model.
- There was no adapter for 红果短剧 (Hongguo Short Drama), nor for Douyin, Bilibili, Zhihu or Weibo, even though these are natural distribution channels for Chinese creators.
- The public Showcase and README listed eleven channels but kept Xiaohongshu as the implicit center; the channel governance UI showed raw internal platform IDs and had no guidance on live versus local-export delivery.

The user asked to adapt platforms beyond Xiaohongshu — explicitly naming Hongguo and X — and to make multi-platform / multi-channel prominent in project descriptions and the product showcase.

## Decision

1. **Expand to 16 native channels.** Add `hongguo`, `douyin`, `bilibili`, `zhihu` and `weibo` to `ChannelPlatform` and register dedicated adapters. `GET /api/channels/adapters` now returns all 16 platforms.
2. **Hongguo Short Drama gets a native 9:16 production bundle.** `HongguoChannelAdapter` builds a deterministic short-drama package with:
   - vertical 9:16 framing (1080×1920 recommendation) and a 90-second-per-episode target;
   - a 3-episode outline with opening hook, beat and cliffhanger for each episode;
   - a 100+ character synopsis, title, category, tags, upload checklist and evidence index;
   - AI-disclosure status (`ai_generated` true / false / unconfirmed) with warnings for unconfirmed or required AI labels;
   - native compliance checks for 9:16 framing, episode outline, title length and shared lexicon scanning.
   Delivery is an explicit **local export bundle** (`Markdown` + JSON sidecar with digest, metadata, sections and tags). Hongguo has no public write API in this repository, so live upload remains manual and is never faked.
3. **Editorial bundles for Douyin, Bilibili, Zhihu and Weibo.** Each adapter produces its native grammar:
   - Douyin: 9:16 scene script with timings, caption, cover text, hashtags and AI-disclosure check.
   - Bilibili: ≤80-character title, chapters with timestamps, description, script and tags.
   - Zhihu: question derivation, conclusion-first long-form answer, argument outline, boundaries and topics.
   - Weibo: microblog body with native `#topic#` markers and ≤2000-character sections.
   All are local export bundles with digest reconciliation, honest empty metrics, and manual-upload checklists.
4. **X becomes a real publisher via X API v2.**
   - Replace the generic X registration with `XChannelAdapter` (`backend/channels/x/adapter.py`).
   - Measure posts with a conservative X weighted length (`x_weighted_length`: CJK/fullwidth/emoji = 2, URLs = 23, other characters = 1) and enforce 280 weighted characters per post; threads chain replies with `reply.in_reply_to_tweet_id`.
   - Publish through `POST {api_base}/tweets` with `Authorization: Bearer <OAuth 2.0 user-context token>`.
   - Token resolution: binding config `oauth2_access_token` / `access_token`, or `access_token_env` (default `X_OAUTH2_ACCESS_TOKEN`). An app-only bearer token is not accepted as sufficient by the credential SPI.
   - Optional `X_API_BASE_URL` overrides the default `https://api.x.com/2`.
   - Failure semantics: a rejected first post is `failed`; a partial thread, transport error or 5xx ambiguity returns `unknown` with already-created `external_ids` so the EffectLedger does not blindly retry a side effect. Confirmed threads return all tweet ids plus `external_url`.
   - Without a token, X falls back to its local export bundle when `export_dir` is set; dry-run remains valid without either. Reconcile supports `GET /2/tweets/{tweet_id}` when the binding config supplies `tweet_id`.
5. **Secret-safe binding configs.** `ChannelPublishResult` gains additive `external_ids` and `delivery_mode` fields. Channel-binding API/archive serialization redacts secret-like config keys (`access_token`, `oauth2_access_token`, `api_token`, `*_secret`, `*_password`) while preserving non-secret keys such as `export_dir` and `access_token_env`.
6. **Credential SPI alignment.** All local bundle platforms (new and existing) resolve as usable only with `export_dir` (or explicit dry-run policy). X resolves via OAuth 2.0 user token, local export, or dry-run policy; `app_id` alone no longer grants X write scope.
7. **Product and documentation sync.**
   - The public Showcase adds a dedicated `#channels` section with all 16 channels grouped into live/workflow-gated, native production bundles, and knowledge vaults; hero, SEO, platform-copy and READMEs now lead with 16-channel coverage.
   - The governance and multi-channel studio UI show localized platform labels, format kinds and X/local-export hints.
   - `.env.example`, `scripts/deploy.sh`, README, configuration docs and the GitHub repository description expose the new capabilities without changing existing bindings.

## Consequences

- Users can adapt one canonical thought into X, Hongguo Short Drama, Douyin, Bilibili, Zhihu, Weibo and the existing channels; X can genuinely publish threads with a configured OAuth 2.0 user token.
- Platforms without public write APIs produce honest local export bundles rather than fake live posts. Their metrics remain `has_data=false` until a real connector is added.
- Existing channel registrations, API routes, data formats and tests for `xhs`, `own_site`, `wechat_mp`, `podcast`, `video`, `notion`, `obsidian` and `github` keep working; the X adapter remains behind the same approval/EffectLedger boundary.
- Secret material in binding configs is no longer echoed through API responses or portable archives.
- A future live connector for Hongguo/Douyin/Bilibili/Zhihu/Weibo can replace only its adapter's delivery method while preserving the native draft contract, compliance rules and approval flow.

## Alternatives considered

- **Claim live publishing for every platform.** Rejected: it would fabricate capabilities and mislead users; no official write credentials/APIs are available in this repository.
- **Store X tokens in plaintext binding config exposed to the client.** Rejected: tokens resolve from server environment or an environment-variable reference; direct secret fields are redacted on serialization.
- **Use Python `len()` for X.** Rejected: CJK and URLs would be underestimated, causing rejected posts. The deterministic weighted model is tested explicitly.
- **Treat any app-only bearer token as publish-capable.** Rejected: X API v2 `POST /2/tweets` requires user-context auth; the credential SPI now fails closed.

## Verification

- `tests/unit/channels/test_x_channel_adapter.py`: weighted length, truncation, compliance, local fallback, live thread publish, partial-thread `UNKNOWN`, rejected first post, transport ambiguity, reconcile and invalid env name.
- `tests/unit/channels/test_platform_expansion_adapters.py`: 16-platform registry, Hongguo native bundle/compliance/AI disclosure, Douyin/Bilibili/Zhihu/Weibo native formats and compliance, local export digest reconciliation for all five new platforms.
- `tests/unit/services/test_credentials_spi.py`: X user token/local export/dry-run policy and local export platforms.
- `tests/unit/api/test_personal_routes.py`: channel config secret redaction in API responses.
- Frontend Showcase and MultiChannel Studio tests assert the 16-channel matrix and localized platform labels; i18n keys remain symmetric.
