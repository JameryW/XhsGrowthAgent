# ADR-0018: Tier 2 Bidirectional Knowledge Capture and GitHub Archive Adapter

- Status: Accepted
- Date: 2026-12-27

## Context

M5 added one-way local export bundles for Notion, Obsidian, podcast and short-video channels. The roadmap's Tier 2 gradient also calls for GitHub knowledge archiving and for local knowledge bases to feed captures back into the cognition loop. All Tier 2 `read_signals` implementations still returned an empty list, so the "bidirectional" half was missing.

## Decision

1. **GitHub as a knowledge archive platform**: `ChannelPlatform` gains `"github"`; `KnowledgeVaultAdapter` accepts it and emits `github_knowledge_note` Markdown with YAML frontmatter, evidence lineage and a `docs/knowledge/` placement hint. The default registry now exposes 10 platforms.
2. **Bounded local Markdown scanning**: `backend/channels/knowledge/reader.py::scan_local_markdown` reads only an explicitly configured `source_dir`, never implicit user directories. It skips hidden entries and symlinks, accepts only `.md` / `.markdown`, visits at most 200 files, truncates each read at 256 KiB, and returns deterministic signals with title (first H1 or stem), optional frontmatter `tags`, relative source ref and SHA-256 content hash.
3. **Read path**: `KnowledgeVaultAdapter.read_signals` reads `query["source_dir"]` (or `vault_dir`); without configuration it returns an empty list. The import route builds the query solely from the owner-scoped channel binding's `config.source_dir`.
4. **Vault captures are untrusted external evidence**: `CaptureSourceKind.VAULT` is added to `EXTERNAL_SOURCE_KINDS`, so imported notes are stored as `external_document`, `verified=false` with the 7-day external TTL. They still require distillation and explicit human adoption before touching the PersonalModel.
5. **Idempotent, content-addressed import**: `import_channel_signals` supports only `notion`, `obsidian`, `github`; it derives `source_ref = knowledge://{platform}/{relative_path}#{sha256[:12]}` so repeated imports of unchanged files are skipped while changed files become new captures. `POST /api/channels/bindings/{channel_id}/import-knowledge` returns scanned/created/skipped counts; foreign bindings return 404, unsupported platforms or missing/invalid `source_dir` return 400.
6. **Cockpit wiring**: the Settings channel governance panel lists the new platforms, accepts an optional `source_dir` when binding a channel, and shows an "Import Knowledge" action with scanned/imported/skipped feedback for knowledge channels.

## Consequences

- A creator can point a bound Notion/Obsidian/GitHub channel at an explicit local Markdown directory and flow notes into the Capture Inbox, then distill and adopt them under the existing review boundary.
- Import is local-only (no network, no credentials), bounded, deterministic and idempotent; secret/credential files are never imported automatically because only Markdown under the configured directory is scanned and everything lands unverified.
