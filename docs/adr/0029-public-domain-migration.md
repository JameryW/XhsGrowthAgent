# ADR-0029: Public Domain Migration to pgos.jameryw.dev

- Status: Accepted
- Date: 2026-12-28

## Context

ADR-0028 renamed the repository and product to Personal Growth OS / 个人增长操作系统 while temporarily keeping the existing public domain `https://xhs.jameryw.dev/` and GitHub repository homepage. That left the public entry point, OG/SEO links, README links, and production homepage on the old single-platform identity even though the application and positioning had been upgraded.

The production topology is:

- `jameryw.dev` DNS is managed in Alibaba Cloud DNS (Alidns).
- `xhs.jameryw.dev` resolves to the edge VPS, whose Nginx terminates a `*.jameryw.dev` wildcard ECC certificate and proxies to the origin with SNI disabled (the origin is behind a China cloud edge that filters by SNI).
- The origin host serves the app from `/test/xhs` through Nginx and rootless Podman; the backend is exposed on `127.0.0.1:8889`, and `frontend/dist` is served directly.
- The frontend uses relative API paths and derives `og:url` from `window.location`, so no application code hard-codes the public domain.

## Decision

1. **Primary domain**: move the public product homepage and Showcase to **`https://pgos.jameryw.dev/`**.
2. **DNS**: add a `pgos` A record for `jameryw.dev` pointing at the edge VPS (TTL 600), backed up on the edge host before the change.
3. **TLS at the origin**: issue a dedicated Let's Encrypt ECC certificate for `pgos.jameryw.dev` on the origin and add an origin Nginx vhost mirroring the existing app vhost (static `/assets/`, login rate limit, proxy to `127.0.0.1:8889`).
4. **Edge reverse proxy**: reuse the wildcard `*.jameryw.dev` certificate and add an edge Nginx vhost for `pgos.jameryw.dev` that proxies to the origin using the proven no-SNI mode.
5. **Legacy compatibility**: keep the `xhs.jameryw.dev` edge vhost TLS and make it a permanent 301 redirect to `https://pgos.jameryw.dev/`, preserving path and query string. Existing public case/replay URLs and inbound links therefore keep working.
6. **Documentation and homepage sync**: update both READMEs, deployment documentation, the roadmap, GitHub repository homepage, and all public-facing links to the new primary domain. ADR-0028 remains historical and is marked as partially superseded by this ADR.
7. **Production sync**: pull `main` on `/test/xhs` and run `scripts/deploy.sh deploy` so the live homepage and project introduction match the repository (Personal Growth OS branding, six growth planes, new SEO metadata).

## Consequences

- The public brand is now consistent across DNS, HTTPS URL, live homepage, README, GitHub homepage, and project introduction.
- Existing `xhs.jameryw.dev` links (including public case replays) continue to work via 301 redirect; users may need to log in again on the new origin because browser storage is origin-scoped.
- No API/data/archive migration is needed. The backend, public case IDs, and relative frontend routes are unchanged.
- Certificate renewal for the new origin host is managed by acme.sh; the legacy domain certificate and edge wildcard remain valid during the transition.
- Rollback is independent per layer: restore the edge `xhs` vhost / DNS record, point GitHub homepage and READMEs back to the old URL, and remove the origin `pgos` vhost only after verifying no traffic remains.

## Alternatives considered

- **Keep `xhs.jameryw.dev` as the primary domain.** Rejected: it anchors the public entry point to the old single-platform identity.
- **Use `personal-growth-os.jameryw.dev`.** Rejected in favor of the shorter, CLI-aligned `pgos.jameryw.dev`, which matches the primary command and package prefix.
- **Hard-redirect or delete the old domain without preserving paths.** Rejected: public replay links and external references must remain valid; a 301 preserving path/query is the compatible choice.
- **Change `stats.jameryw.dev` analytics.** Out of scope: it is a separate analytics host, not the product homepage domain.

## Verification

- `pgos.jameryw.dev` resolves to the edge VPS over A/HTTPS.
- `https://pgos.jameryw.dev/` returns HTTP 200 with the new `Personal Growth OS` title/meta and current built assets.
- `https://xhs.jameryw.dev/` returns 301 to `https://pgos.jameryw.dev/` with path/query intact.
- `/api/system/health` and `/docs` respond normally on the new domain; the OpenAPI title is `Personal Growth OS`.
- GitHub repository homepage is `https://pgos.jameryw.dev/`; both READMEs and docs use the new URL.
