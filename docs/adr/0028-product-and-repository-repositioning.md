# ADR-0028: Product and Repository Repositioning — Personal Growth OS

- Status: Accepted
- Date: 2026-12-27

> **Update (2026-12-28):** [ADR-0029](./0029-public-domain-migration.md) supersedes the domain portion of this decision: the primary public domain is now `https://pgos.jameryw.dev/`, and `xhs.jameryw.dev` redirects to it. References to the old URL below describe the state at the time of the original rebrand.

## Context

The M0–M18 architecture work turned the original single-platform Xiaohongshu content agent into a cross-channel personal growth system: sovereign identity and capture, an append-only `PersonalModel`, evidence proposals with human adoption, canonical assets fanned out through a channel plugin SPI, relationship memory and a grounded Digital Twin, a deterministic scheduler with a shared `EffectLedger`, a four-dimensional Growth Scorecard, and a portable archive. The repository name, product name, package metadata, README, and public introduction page still described only the original Xiaohongshu use case.

That mismatch made the product's actual position hard to understand: the system is not a note generator for one feed, it is an operating system for personal cognition, multi-channel expression, audience relationships, and compounding growth, with data sovereignty and human approval as first-class boundaries.

## Decision

1. **Repository and product name**
   - Rename the GitHub repository from `JameryW/XhsGrowthAgent` to `JameryW/PersonalGrowthOS` and update the local `origin` remote.
   - Adopt the product name **Personal Growth OS** (Chinese: **个人增长操作系统** / **个人增长 OS**).
   - Positioning: *the AI-era personal growth operating system* — capture, distill, adapt across channels, and compound growth with a deterministic, human-approved, data-sovereign kernel.
   - Update GitHub description and homepage metadata to match the new position, keeping the existing live URL `https://xhs.jameryw.dev/`.

2. **Metadata and entry points**
   - Python distribution name: `personal-growth-os`; frontend package name: `personal-growth-os-frontend`; lockfile roots follow.
   - FastAPI application title: `Personal Growth OS`; CLI application name and primary console script: `pgos`.
   - Keep `xhs-growth` as a fully compatible CLI alias and keep `backend.cli.main:app` as the entry point.

3. **Public product introduction and interface**
   - Rewrite the public Showcase narrative around the new position and add a bilingual **six growth planes** section: Sovereign Personal Core, Multi-Channel Studio, Audience & Digital Twin, Trusted Execution Kernel, Compounding Learning, and Data Sovereignty & MCP.
   - Update global branding, login/navigation/footer/help/onboarding text, page titles and SEO metadata in both `en` and `zh-CN`, and add a `#platform` navigation target.
   - Update frontend README branding while keeping the visual design system and existing routes unchanged.

4. **README and documentation**
   - Rewrite `README.md` and `README.zh-CN.md` from the new product position: six planes, 4D scorecard, kernel guarantees, surfaces, architecture, quick start, environment variables, and compatibility notes.
   - Add a branded product banner and ADR-0028; mark the prior name as historical in the roadmap and update repository URLs and product names across owned documentation.

5. **Compatibility commitments**
   - No database schema, API route, response envelope, archive format, environment variable prefix (`XHS_*`), public case ID derivation fallback, or `xhs_*` MCP / omp tool name changes.
   - The omp extension directory remains `backend/omp/extensions/xhsagent-ext`.
   - Existing local data and archives require no migration. Old GitHub URLs redirect to the renamed repository.
   - `xhs-growth` remains a working alias for every CLI command.

## Consequences

- The product, repository, package metadata, documentation, and public introduction now describe the same cross-channel operating system rather than a single-platform tool.
- Existing installs must reinstall the editable package (`pip install -e .`) to register the new `pgos` console script; imports and the `xhs-growth` alias keep working.
- The compatibility surface is intentionally large: renaming internal API/data contracts would break durable data and integrations without helping users. This decision changes presentation and entry-point naming, not kernel semantics.
- The public domain remains `xhs.jameryw.dev`; changing it is a separate deployment decision.

## Alternatives considered

- **Keep the old name and only add a new tagline.** Rejected: the repository name, package names, and public landing page would continue to anchor the product to a single platform.
- **Create a clean-break new repository and package namespace.** Rejected: it would discard history, break links, and force unnecessary data/API migrations during a positioning upgrade.
- **Rename all internal `xhs_*` tools and `XHS_*` env vars too.** Rejected: these are stable integration contracts for MCP/omp callers and deployments; a future major-version migration should handle them separately.
