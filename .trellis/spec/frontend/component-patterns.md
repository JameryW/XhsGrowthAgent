# Frontend Component Patterns

> Conventions for building Vue 3 + TypeScript components in this project.

---

## Tech Stack

- **Vue 3** Composition API (`<script setup lang="ts">`)
- **Pinia** stores (in `src/stores/`)
- **vue-i18n** for localization (`src/locales/`)
- **Vue Router** for navigation (`src/router/`)
- **TypeScript** strict mode

---

## Component Structure

```
<template>
  <!-- HTML -->
</template>

<script setup lang="ts">
// 1. Imports
// 2. Composables (stores, i18n)
// 3. Props & Emits
// 4. Computed properties
// 5. Methods
// 6. Lifecycle hooks
</script>

<style scoped>
/* Component styles */
</style>
```

---

## Dashboard Decomposition Pattern

`Dashboard.vue` was split from 1 monolith into 6 focused components:

| Component | Responsibility |
|-----------|---------------|
| `WorkflowHeader.vue` | Phase badge, status text, elapsed timer |
| `WorkflowTimeline.vue` | Phase progress steps with icons |
| `ContentCards.vue` | Copywriting + visual plan display |
| `OptimizationPanel.vue` | Pre-publish optimization analysis |
| `ShootingPlanPanel.vue` | Brief-mode shooting plan display |
| `ActionButtons.vue` | Start/Pause/Resume/Cancel buttons |

`Dashboard.vue` orchestrates via computed properties (`showOptimization`, `showShootingPlan`) — no logic in child components beyond display.

Derived visibility for backend-driven controls must combine the explicit
capability/requirement flag with lifecycle status. A non-terminal state alone
is not sufficient to render an action or form; component tests should cover
both flag values and the terminal state.

---

## Shared Components

Historical imported-note detail follows the same decomposition rule: a
dedicated panel owns list selection, stale-response guards, and detail
rendering, while the route workspace only supplies the selected account. The
panel calls the typed API client for note detail and quality separately; it
never starts an import. Detail cards use min-w-0/break-words and responsive
grid stacks so long note content and audience labels do not create page-level
horizontal overflow.

| Component | Purpose |
|-----------|---------|
| `AppIcon.vue` | SVG icon wrapper (name prop) |
| `NeonButton.vue` | Styled action button (variant, loading, disabled props) |
| `ConfirmStartModal.vue` | Workflow start confirmation dialog |
| `WorkflowStartForm.vue` | Mode selector + brief text + start trigger |
| `RipplePanel.vue` | Ripple simulation results + progress display |

---

## Route Component Roots

Route components rendered through `PageTransition` must have a single element root. Vue cannot animate fragment roots inside `<Transition mode="out-in">`, and warnings during route changes can obscure real navigation failures. Keep modals/teleports inside the route's root wrapper.

## Evidence-First Public Workspaces

Public showcase and replay routes are evidence-led workspaces, not marketing
canvas pages. Keep the DOM reading order aligned with the user's decision
path: compact context/filters, real workflow or checkpoint result, then
decorative process explanation. Decorative animation must be secondary and
must not push the primary evidence below the first mobile viewport.

Do not apply a viewport-ratio IntersectionObserver reveal to a primary results
container whose height is larger than the mobile viewport. The visible slice
may never reach the observer threshold, leaving the entire evidence panel
transparent on first paint. Reveal secondary cards individually, or render the
primary result shell immediately.

Use semantic `RouterLink` elements for workflow entry actions so keyboard
users and browser new-tab behavior work without custom click handlers. When a
route is opened from a filtered list, pass a safe return path plus a short
session context; restore that context on return rather than relying on a
component-local scroll position.

For async cards and replay panels, render distinct loading, unavailable/empty,
and error states. Preserve the stable identity/status shell while a detail
request fails and expose a local retry action. A responsive layout must keep
touch targets at least 44px high and avoid page-level horizontal overflow at
320px and above.

Replay pages should start independent live-status and checkpoint-history reads
concurrently after the thread is known; a live-status failure must not hide
usable historical data. Result panels that are selected by checkpoint/agent
may be `defineAsyncComponent` chunks, but they must share a compact local
loading fallback with `aria-busy` so the detail shell remains stable while the
panel chunk arrives.

---

## Composables

- `useLoading.ts` — Loading state management for async operations
- Stores are accessed via `useWorkflowStore()`, `useToastStore()`, etc.

---

## Toast Notifications

All user-facing feedback uses `toastStore`:

```typescript
toastStore.success(t('workflow.started'))
toastStore.warning(t('workflow.staleDetected'), t('workflow.staleHint'))
toastStore.error(t('workflow.error'))
```

Never use `alert()` or `confirm()`.

Destructive actions in settings and other route-level management surfaces use
`ConfirmModal` with a localized title/message and explicit cancel/confirm
events. The trigger must remain keyboard reachable, expose an accessible name
for icon-only actions, and preserve the 44px minimum touch target.

---

## API Call Rules

> **Forbidden**: Raw `fetch()` for backend API calls. Always use `client.post()` / `client.get()` from `src/api/client.ts`.

Using raw `fetch()` bypasses:
- `ApiResponse` envelope unwrapping
- Automatic retry on network errors
- Consistent error handling and toast notifications

```typescript
// Wrong — silent failure, no retry, no unwrap
const res = await fetch(`/api/workflow/${threadId}/resume`, { method: 'POST', body: JSON.stringify({ resume_value }) })
toastStore.success(...)

// Correct — goes through axios client with retry + unwrap
await workflowApi.resumeWorkflow(threadId, resumeValue)
toastStore.success(...)
```

---

## Replay-Aware Data Access

Components displaying workflow data **must** check `workflowStore.isReplayMode` and read from `workflowStore.effectiveState` (replay-aware) instead of raw `workflowStore.workflowState` (live-only).

```typescript
// Wrong — shows live data during replay
const analytics = computed(() => workflowStore.workflowState?.analytics || {})

// Correct — shows checkpoint data during replay, live data otherwise
const es = computed(() => workflowStore.effectiveState as any)
const analytics = computed(() => es.value?.analytics || {})
```

`effectiveState` is the union of the replay checkpoint state (when in replay mode) or the live state. `progress_percent` in replay is derived from `phaseToPercent(cp.phase)`, never hardcoded.

---

## Mobile Overflow Pattern

For horizontal layouts that overflow on mobile (< 320px viewport):

1. Add `overflow-x-auto` on the scroll container
2. Use `shrink-0 md:shrink` on child nodes so they don't compress below `min-w-[56px]`
3. Add `scrollbar-thin` CSS class for thin scrollbar indicator (custom utility in `main.css`, no tailwindcss-scrollbar plugin)

```html
<!-- WorkflowTimeline, WorkflowReplay, etc. -->
<div class="overflow-x-auto scrollbar-thin">
  <div class="flex justify-between">
    <div v-for="..." class="shrink-0 md:shrink min-w-[56px]">...</div>
  </div>
</div>
```

---

## Tailwind Class Names Must Be Static (No Dynamic Interpolation)

> **Forbidden**: composing utility class names by interpolation, e.g.
> `` `shadow-${color}-500/20` `` or `` `border-${variant}-200/30` ``. Tailwind
> scans source files as plain text at build time; interpolated fragments are
> never seen, so the class is purged silently and the style simply never
> renders — no build error, no warning.

Use a static lookup map with every class name written out in full:

```vue
<script setup lang="ts">
// Correct — full class names visible to Tailwind's content scan
const variantStyles = {
  pink: { iconShadow: 'shadow-rose-500/20', border: 'border-rose-200/30' },
  cyan: { iconShadow: 'shadow-teal-500/20', border: 'border-teal-200/30' },
  purple: { iconShadow: 'shadow-violet-500/20', border: 'border-violet-200/30' },
} as const
</script>

<template>
  <!-- Wrong — purged at build time, shadow never renders -->
  <!-- <div :class="`shadow-${variantColor}-500/20`"> -->

  <div :class="variantStyles[props.variant].iconShadow">...</div>
</template>
```

Fixed under this rule: `MetricCard.vue`, `MiniProgress.vue`,
`skeletons/ContentCardSkeleton.vue`, `charts/TrendChart.vue`,
`charts/EngagementChart.vue`. When adding a variant-driven style, audit the
template for interpolated class fragments in the same commit.

---

## Dark Mode Convention: explicit `dark:` variants + `dark-explicit`

`src/styles/main.css` ends with a **legacy fallback layer** (~900 lines of
`html.dark` selectors) that remaps exact light utility tokens with `!important`
for older views and scoped styles that have no `dark:` variant of their own.

Rules for new code:

1. **New components must use their own explicit `dark:` variants.** Do not rely
   on the global remap layer to fix your colors.
2. **Exemption mechanism**: the remap layer carries `!important`, so it beats a
   component-level `dark:` variant for the same property. If an element has both
   a remapped base class and its own `dark:` intent, add the `dark-explicit`
   marker class to that element — every generic utility-token remap rule ends in
   `:not(.dark-explicit)`, so the marker opts the element out and lets the
   component's own `dark:` variants win. (Migrated examples: Navbar,
   MobileTabBar, Toast, ConnectionStatus, PageHeader.) The exemption only covers
   the generic utility-token remaps; component-specific dark overrides in
   `main.css` (`.card`, `.liquid-glass`, showcase/replay, etc.) are unaffected.
3. **Do not add rules to the remap layer** unless the change comments explain
   which legacy pages without `dark:` variants it serves. The layer is a
   fallback to shrink, not to grow.
4. Elements without `dark-explicit` render exactly as before the exemption
   existed, so marking is always opt-in and safe.

### Gotcha: `:global(html.dark) .x` in scoped styles never matches

In this toolchain, a scoped-style selector written as
`:global(html.dark) .x` compiles to bare `html.dark` — the trailing class is
dropped, so the rule matches nothing and silently never applies. All known
instances were repaired (2026-08-02): `Navbar.vue` and `EvaluationView.vue`
now use plain `html.dark .x` scoped selectors; `WorkflowTabBar.vue`'s
duplicates of the main.css remap rules were removed.

For dark overrides either write the component's own `dark:` utility variants
(preferred), or use a plain `html.dark .x` selector inside the scoped block
(which Vue scopes correctly), or rely on the `dark-explicit` mechanism above.

---

## z-index: semantic tokens only

All z-index values must come from the semantic scale in `tailwind.config.js`
(`theme.extend.zIndex`). **Forbidden**: `z-[...]` arbitrary values and bare
numeric utilities (`z-50`, `z-40`, ...).

| Token | Value | Use case |
|-------|-------|----------|
| `z-base` | 0 | Default document flow |
| `z-sticky` | 10 | In-flow surfaces above page background: main content layer, sticky action bars (Review), showcase/replay nav & footer |
| `z-overlay` | 20 | In-page overlay on a single surface (e.g. Analytics chart loading veil) |
| `z-dropdown` | 40 | Dropdown/overflow menus, tooltips, popovers (WorkflowTabBar overflow, MobileTabBar menu, HelpCenter, TooltipHelper, OfflineIndicator) |
| `z-modal` | 50 | Modals, drawers, dialogs and the toast stack (ConfirmModal, LoadingOverlay, EvaluationView drawer, Toast) |
| `z-toast` | 60 | Reserved for notifications above modals — currently unused; promoting notification components to this tier is a pending product decision |
| `z-chrome` | 80 | Floating app chrome above content (fixed ThemeToggle) |
| `z-max` | 100 | Topmost accessibility utilities (skip-to-content link) |

When a new surface needs a layer, pick the token whose semantics match; if none
fits, extend the config with a named token instead of inventing a number.

---

## AgentTUI tool_result Display (Terminal TUI)

`AgentTUI.vue` renders tool results into an xterm.js terminal (not the Vue template), so it uses ANSI colors + `term.writeln` — **not** `t()` i18n keys or `<template>` strings. The terminal domain is exempt from the i18n rule above.

Tool results are formatted by `formatResultLines(result, isError)` and rendered under a `↳ ✓ toolName` header:

- **Short results** (primitives, single-key objects like `{draft_id}`): one line, 160-char cap with a dim `…` suffix — stays scannable.
- **Multi-line / structured results** (text with newlines, or JSON object/array with >1 member): pretty-printed across lines, each subsequent line indented 4 spaces under the `↳`. This is what makes `xhs_free_evaluate` (6-dimension scores + decision + revision_hints) and `xhs_free_guide` (orchestration steps) readable instead of flattened+truncated.
- **Line budget**: multi-line output capped at `MAX_RESULT_LINES` (12); overflow appends a dim `… (N more lines)` footer. **Errors bypass the cap** — full diagnostics must stay visible.
- **Detection is content-based**, never tool-name-based: any tool returning multi-line/structured JSON benefits; no per-tool formatters.
- **omp ToolResult envelope**: backend/extension tools return `{content:[{type:"text",text}], details?}`. The human-readable multi-line output (6-dim scores, guide steps) lives in `content[].text` — `formatResultLines` extracts it first via `_extractToolText()` (shape check, not tool name), so it renders as readable lines rather than a JSON dump that buries the text as an escaped single-line string. Values without that envelope (plain dicts, primitives, raw strings) fall through to the string/JSON path.

```ts
// tool_result render (AgentTUI.vue)
const lines = formatResultLines(event.result, isError)
const header = `  ${ANSI.DIM}↳${ANSI.RESET} ${mark} ${ANSI.DIM}${toolName}${ANSI.RESET}`
writeLine(`${header} ${lines[0]}`)
const indent = '    '
for (const ln of lines.slice(1)) writeLine(`${indent}${ln}`)  // 4-space indent aligns under ↳
```

Never collapse structured results to one line — that destroys the 6-dimension breakdown and guide steps the user needs.

---

## i18n Rules

1. All user-visible strings must use `t('key')`
2. Keys go in both `en.json` and `zh-CN.json`
3. Nested keys: `workflow.started`, `ripple.progressTitle`
4. New features require both locale files updated in the same PR
5. **Forbidden**: Hardcoded English or Chinese string literals in `<template>` or `<script>` — even for section headers, labels, or badges

```vue
<!-- Wrong -->
<span>Topic</span>
<span>商单解析步骤</span>

<!-- Correct -->
<span>{{ t('contentCards.topicLabel') }}</span>
<span>{{ t('dashboard.timeline.substepSections.briefParse') }}</span>
```

---

## Type Safety

Workflow types in `src/types/workflow.ts` mirror backend `XHSGrowthState`:

```typescript
export interface WorkflowState {
  phase: WorkflowPhase
  status: WorkflowStatus
  workflow_mode?: WorkflowMode
  brief_content?: BriefContent
  shooting_plan?: ShootingPlan
  ripple_prediction?: RipplePrediction
  ripple_pmf?: RipplePMFResult
  // ...
}
```

Keep frontend types in sync with backend `substates.py`.

## Navigation & workflow UX

- Protected workflow surfaces support optional `threadId` route params for deep
  links (`/dashboard/:threadId?`, `/review/:threadId?`). History actions must
  preserve the selected thread in the route instead of relying only on a
  mutable store value.
- The help center is a real protected route (`/help`); shortcut visibility is
  owned by `useShortcutsStore`, not by onboarding state. Never bind a help
  action to `startTour()` or an unconfigured `mailto:` URL.
- Mobile navigation must expose every primary destination. Lower-frequency
  growth destinations can be grouped in the “More” menu, but they still need an
  active state and a route entry.
- Review cards keep the primary decision actions in a sticky action row while
  the card is expanded. Creation forms should keep advanced options collapsed
  by default and expose the current account context near the action surface.

### Scenario: Free Creation History action deep links

#### 1. Scope / Trigger

- Trigger: a Free Creation History card opens a draft and may suggest the next
  safe TUI command after the detail renders.

#### 2. Signatures

- `GET /api/free/drafts/{account_id}` returns compact `FreeDraftSummary` rows;
  it does **not** promise a top-level `post_id`.
- `GET /api/free/draft/{draft_id}?account_id={account_id}` returns the full
  `FreeDraftRecord`, including `published` and `post_id` when present.
- The TUI deep link preserves `mode=free`, `account_id`, and `draft_id`, with an
  optional whitelisted `action=publish|analytics` query value.

#### 3. Contracts

- `action=publish` opens the existing `/publish <id>` preview without
  `confirm`; route construction must never publish automatically.
- `action=analytics` requires `published=true` and a non-empty, non-`mock_*`
  `post_id`. A list row may prove this through `last_analytics.post_id`;
  otherwise the click handler must read detail before adding the action.
- AgentTUI renders `/draft <id>` first and only then runs the safe follow-up
  command. Missing or unknown actions retain ordinary draft-detail behavior.

#### 4. Validation & Error Matrix

- Missing/unknown `action` -> detail only.
- Approved or failed unpublished draft -> publish preview only; no publish POST.
- Published row with real detail `post_id` -> analytics follow-up.
- `mock_*`, empty, or missing detail `post_id` -> detail only.
- Detail lookup failure or account switch during lookup -> detail-only fallback
  for the original account, or cancel navigation when the account changed.

#### 5. Good / Base / Bad Cases

- Good: a published summary without a snapshot is resolved through detail and
  receives `action=analytics` only after a real post identity is verified.
- Base: an ordinary draft keeps the original three query values and opens only
  its detail.
- Bad: treating `last_publish.status === 'published'` as proof of a real post,
  because the compact list contract omits `post_id`.

#### 6. Tests Required

- History component tests cover approved, failed, real published, mock,
  snapshot-backed, detail-without-id, lookup-failure, and account-switch cases.
- AgentTUI tests assert detail-first sequencing, publish preview without
  confirmation, real analytics, mock rejection, and unsafe action rejection.
- Run focused tests, type-check, i18n parity check, and production build.

#### 7. Wrong vs Correct

```ts
// Wrong: publish status is not durable proof that analytics can run.
const action = draft.last_publish?.status === 'published' ? 'analytics' : null

// Correct: use snapshot identity or verify the full detail record first.
const postId = draft.last_analytics?.post_id || detail.post_id
const action = detail.published && postId && !postId.startsWith('mock_')
  ? 'analytics'
  : null
```

### Scenario: Account-scoped Free Draft detail drawers

#### 1. Scope / Trigger

- Trigger: a Free Creation History card opens its read-only detail preview and
  may continue to the existing TUI flow after the detail has loaded.

#### 2. Signatures

- The History panel owns the selected summary/draft ID; the dedicated drawer
  receives `isOpen`, `accountId`, and `draftId` and emits `close` or
  `continue(FreeDraftRecord)`.
- The drawer reads only through `getFreeDraft(accountId, draftId, { signal,
  suppressToast: true })`; it must not call update, evaluate, publish,
  analytics, or delete endpoints.

#### 3. Contracts

- Keep loading, unavailable, error/retry, content, and footer states inside one
  stable dialog shell. Use the shared `useFocusTrap`, semantic `z-modal`, Esc
  and backdrop closing, focus restoration, and 44px controls.
- Treat account and draft IDs as one request identity. Abort on either change,
  increment a request generation, and commit only when generation, account,
  draft, and open state still match. An account switch closes the old drawer.
- Long body text, audience values, anchor IDs, and URLs use `min-w-0` plus
  wrapping; mobile is full-width/full-height and desktop uses a bounded right
  drawer so 320px viewports never gain page-level horizontal overflow.
- A loaded `FreeDraftRecord` is authoritative for the drawer's next-step click.
  Pass that record back to History and build the TUI query from it directly;
  do not issue a second detail read. Publish remains preview-only, and
  analytics still requires `published=true` plus a non-empty, non-`mock_*`
  post ID.

#### 4. Validation & Error Matrix

- Missing account/draft or an empty/mismatched detail response -> localized
  unavailable state; no navigation.
- Read failure -> local error with retry; closing does not navigate.
- Late response after account/draft/close -> discard without repainting.
- Degraded evaluation -> show the degraded state and diagnostic summary, but
  never present its fallback score/decision as a real RQGM verdict.
- Missing performance fields remain unavailable; never synthesize zero counts.

#### 5. Good / Base / Bad Cases

- Good: a loaded real published detail emits one `continue(detail)` event and
  History builds `action=analytics` from that current `post_id` without a
  second read.
- Base: an unpublished draft with partial metadata still shows its body and
  unavailable labels while keeping the ordinary detail-only TUI route.
- Bad: trusting a stale `last_analytics.post_id` after loaded detail says the
  current `post_id` is empty or `mock_*`, or accepting a response whose inner
  `draft_id` differs from the requested draft.

#### 6. Tests Required

- Drawer tests cover loading, complete and missing fields, error/retry,
  draft/account switches, stale responses, Esc/backdrop/close, focus restore,
  and the loaded-detail `continue` event.
- History integration asserts preview preserves list filters/context and the
  returned detail generates one safe TUI deep link without another API read.

#### 7. Wrong vs Correct

```ts
// Wrong: a stale snapshot can override the current loaded record.
const postId = detail.last_analytics?.post_id || detail.post_id

// Correct: once detail is loaded, its current identity is authoritative.
const postId = detail.post_id?.trim() || ''
const action = detail.published && postId && !postId.startsWith('mock_')
  ? 'analytics'
  : null
```

### Scenario: Filter-owned Free Draft review queues

#### 1. Scope / Trigger

- Trigger: an open Free Draft detail drawer moves to the previous or next row
  without leaving the current History account, search, or status filter.

#### 2. Signatures

- `FreeDraftHistoryPanel` owns the queue as its current `filteredDrafts` and
  passes `queuePosition`, `queueTotal`, `canGoPrevious`, and `canGoNext` to the
  drawer.
- `FreeDraftDetailDrawer` emits navigation intent only through `previous` and
  `next`; it does not own, copy, prefetch, or mutate the queue.

#### 3. Contracts

- Derive the selected position on every recomputation by finding
  `previewTarget.draft_id` in `filteredDrafts`. Never persist an array index:
  filter or refresh changes could make it identify a different draft.
- Navigation replaces the selected summary with the adjacent filtered row and
  never wraps at the first or last item. A single-row queue reports `1 / 1`
  semantics with both controls disabled.
- If refresh/filter changes remove the selected ID, close the drawer. If the
  same ID merely moves, keep the drawer open and recompute its position without
  another detail read. Account changes still close and abort immediately.
- Drawer navigation keeps its stable shell and delegates draft changes to the
  existing abort/generation/account/draft guards. Controls remain 44px, wrap at
  320px, use explicit dark variants, and support guarded
  `Alt+ArrowLeft/ArrowRight`; input, textarea, select, and contenteditable
  events are never intercepted.
- Accept `continue(detail)` only when `detail.draft_id` still equals the
  current filtered selection. Generate the action from that current loaded
  detail without a second read; navigation itself remains read-only.

#### 4. Validation & Error Matrix

- Previous at index 0 / next at final index -> disabled and no emit; no wrap.
- Target removed by search, filter, refresh, or account switch -> close; no
  navigation, mutation, or TUI route.
- Rapid A -> B with late A response -> B remains selected and rendered.
- Stale A `continue` after selecting B -> ignore; only loaded B may route.
- Alt+Arrow from an editable target or with extra modifiers -> preserve the
  editing/browser shortcut and do nothing.

#### 5. Good / Base / Bad Cases

- Good: refreshing `[A, B, C]` into `[B, A, C]` while B is open changes its
  position from `2 / 3` to `1 / 3`, keeps the loaded B detail, and performs no
  extra detail read.
- Base: a single visible draft renders `1 / 1`; both controls are disabled and
  guarded Alt+Arrow prevents browser-history escape without emitting.
- Bad: storing `previewIndex = 1`, then treating the second row after filtering
  or refresh as the same draft, or accepting `continue(A)` after B is selected.

#### 6. Tests Required

- Drawer tests assert localized count, single-item boundaries, click and
  Alt+Arrow navigation, editable-target guards, and zero adjacent API reads.
- History integration asserts filtered ordering, forward/back boundaries,
  stale-detail discard, refresh reorder/removal, account close/abort, current
  detail routing, and no mutation calls.

#### 7. Wrong vs Correct

```ts
// Wrong: the saved index drifts when the visible queue changes.
const previewIndex = ref(1)

// Correct: the filtered parent owns the queue and position follows identity.
const previewIndex = computed(() => filteredDrafts.value.findIndex(
  draft => draft.draft_id === previewTarget.value?.draft_id,
))
```

### Scenario: Safe route-backed Free Draft review returns

#### 1. Scope / Trigger

- Trigger: History sends a user from an account-scoped Free Draft filter or
  preview into the Free Creation TUI, then offers a way back to the same review
  context.

#### 2. Signatures

- One pure route-context module owns the accepted filter values, namespaced
  query keys, normalization limits, History/TUI parsing, fixed History return
  location, and History-internal mirror location.
- History and TUI consume that small interface; neither hand-builds return
  fields or accepts a caller-provided route/path/URL.

#### 3. Contracts

- Persist only the local-view account, status filter, capped search text, and
  optional draft ID. Repeated/array values are rejected; overlong identity
  fields are rejected rather than truncated so they cannot alias a resource.
- TUI shows a return control only in free mode when the source account equals
  the runtime account after owned-account resolution. Never remap a source
  draft ID onto a fallback active account.
- The TUI return builder always produces `name=history`, `tab=free-drafts`, and
  the resolved owned account. It accepts no arbitrary destination or base
  query, and clicking it performs navigation only: no command, prompt, API
  call, publish, or workspace-account mutation.
- History may mirror review-owned fields with `router.replace` while
  preserving parent-owned query state. The mirror module hides controlled key
  names and removes redirect/return/callback/route/path/URL-like fields.
- Restore a pending draft only after the current account's list commits and
  only when that ID remains in the current filtered queue. Missing or filtered
  targets are removed from the mirrored context without a detail read.
- On a normal account transition, synchronously clear old summaries, counts,
  preview/delete targets, and request ownership before loading the new list.
  A late response or visible old card must never be actionable with the new
  account prop.

#### 4. Validation & Error Matrix

- Missing/array/blank source account -> no return control.
- Source account differs from the resolved owned account -> reject the source;
  do not rewrite its draft identity.
- Pending draft absent from the loaded filtered list -> close/keep closed,
  clear the pending ID, and issue no detail or mutation request.
- Browser route update for the same account -> reapply normalized filter and
  preview context without reloading the list.
- Search debounce has not flushed before leaving -> build the TUI source from
  current reactive values so the final input is not lost.
- Component unmount -> clear debounce timers and ignore queued microtasks.

#### 5. Tests Required

- Pure module tests cover legal round trips, strict single-string parsing,
  filter fallback, identity rejection, search cap, field collision isolation,
  fixed History destination, safe parent-query mirroring, and redirect-key
  variants.
- History tests cover return restoration, missing/filtered targets, external
  route updates, debounce, account switches with the next response still
  pending, old mutation-target cleanup, and no extra writes.
- TUI tests cover hidden/visible states, source/runtime identity equality,
  fixed navigation, 44px keyboard-reachable control, and zero command/API/
  WebSocket/workspace-account side effects.

#### 6. Wrong vs Correct

```ts
// Wrong: an untrusted URL controls the destination and source identity is
// silently moved to whichever account the TUI falls back to.
router.push(route.query.return_to as string)
buildHistoryLocation(source, resolvedAccountId)

// Correct: require identity continuity and let one deep module fix the target.
if (source.accountId === resolvedOwnedAccountId) {
  router.push(buildFreeDraftHistoryLocation(source, resolvedOwnedAccountId))
}
```

---

## AgentTUI tool_result Display

The web TUI (`AgentTUI.vue`) renders omp tool results via `formatResultLines`, which pretty-prints structured JSON across lines (capped at 12 lines) and extracts human-readable text from the omp `{content:[{type:"text",text}]}` envelope first. Conventions governing tool result rendering:

### Multi-line rendering (content-based detection)

Detection of whether to render multi-line is **content-based, not tool-name-based**: explicit newlines in the extracted text, or a structured object/array with >1 member, triggers multi-line pretty-print. Single-key objects (`{draft_id: "x"}`) stay single-line and dim.

### Envelope text shape

The omp envelope `text` field (from `backend/services/omp_bridge.py` `_make_text_result` and `xhsagent-ext` `textResult`) is **human-readable pre-formatted text**, not a JSON string — e.g. `xhs_free_evaluate` emits `"Free Draft Evaluation — <id>\n  Overall: <n>  Decision: <verdict>\n  - <dim>: <score>…"` . `formatResultLines` still attempts `JSON.parse` on strings that trim to `{`/`[` (try/catch fallback to raw string) as a robustness path for any genuinely-JSON envelope text; free text and parse failures render as raw dim text unchanged.

### Semantic color convention

Result lines are colored by **content pattern** (content-based, never by tool name), so any tool result emitting these patterns benefits. The `colorizeResultLine` helper matches two line families:

**JSON-key form** (from `JSON.stringify(obj, null, 2)`: `<indent>"<key>": <value>,?`):

| Key pattern | Value | Color |
|-------------|-------|-------|
| `"decision"` | `"approved"` | `BRIGHT_GREEN` (success) |
| `"decision"` | `"needs_revision"` | `BRIGHT_YELLOW` (warning) |
| `"decision"` | `"rejected"` | `RED` (error) |
| `overall_score` / any key ending in `_score` | numeric | `BRIGHT_CYAN` |
| `bias_warning` | truthy (`true` / non-empty string) | `BRIGHT_MAGENTA` |
| `bias_warning` | falsy (`false` / `""` / `null`) | `DIM` (no alarm) |

**Human-readable form** (the omp bridge / xhsagent-ext evaluate output actually emits this):

| Line pattern | Colored element | Color |
|--------------|-----------------|-------|
| `  Overall: <num>  Decision: <verdict>` | `<num>` | `BRIGHT_CYAN` |
| `  Overall: <num>  Decision: <verdict>` | `<verdict>` approved/needs_revision/rejected | `BRIGHT_GREEN` / `BRIGHT_YELLOW` / `RED` |
| `  - <dimension>: <score>[…]` | `<score>` | `BRIGHT_CYAN` |
| `  ⚠ Bias: <text>` (only present when truthy) | `<text>` | `BRIGHT_MAGENTA` |
| (all other lines) | — | `DIM` (baseline) |

Indentation and surrounding punctuation/labels stay `DIM` so structure stays scannable while the verdict jumps out. Non-matching free-text lines (e.g. `xhs_free_guide` steps) get `DIM` per-line unchanged.

## Scenario: Canonical historical notes and explicit score semantics

### 1. Scope / Trigger
- Trigger: Analytics, Evaluation, settings previews, or a note drawer renders
  imported history or an RQGM result.

### 2. Signatures
- `analyticsApi.getCreatorNotes(accountId, query, options)` is the canonical
  reader; compatibility fallback may call `getCreatorStats` only when the new
  route is unavailable.
- `CreatorNoteQualityPanel` consumes `evaluateNote` / `getLatestNoteEvaluation`;
  `EvaluationView` keeps historical and workflow source tabs separate.

### 3. Contracts
- Canonical note rows are scoped by account and carry `total`, cursor,
  `data_as_of`, `note_synced_at`, `assessment_type` and fraction engagement rate.
- Analytics report/performance/dashboard payloads declare
  `engagement_rate_unit`; use that explicit unit for store/table/CSV formatting,
  and keep the numeric fraction untouched outside presentation adapters.
- Label published performance as “发布后表现分” and RQGM as “RQGM 内容评审分”;
  never render an unqualified “综合质量分”.
- RQGM decision badges are advisory (`建议通过` / `建议修订` / `建议不发` + `仅供参考`);
  fail-closed pause CTAs use human-decision wording (`批准继续发布` / `要求修订`), never
  「质量门 / Override」 gate language. AI scores alone must not be framed as unlocking publish.
- Null/degraded/failed scores render `—` and an unavailable/retry state; they
  do not map to zero or a green/approved badge. Threshold colors use response
  thresholds, falling back to one shared default constant only when absent.
- All user-visible additions require both locale files; async panels retain a
  stable shell, loading, empty/unavailable and retry states.

### 4. Validation & Error Matrix
- Missing account → clear empty/account-management state; never request a
  `default` pseudo-account.
- Malformed/late note response → local error/retry; stale response must not
  overwrite a newly selected account/note.
- Cursor exhaustion → show loaded/total counts and hide load-more; compact views
  may show a bounded preview only when the total is visible.

### 5. Good/Base/Bad Cases
- Good: switching account resets cursor and rows, then renders only the new account.
- Base: old backend fixture falls back to a bounded preview with an explicit count.
- Bad: showing the first imported note in a drawer for an unmatched workflow row,
  or mixing workflow updated time with note publish time in one unlabeled stream.

### 6. Tests Required
- View/component tests cover account switch, source tabs, cursor load-more,
  loaded/total, data-as-of, stale response and degraded null score.
- Assert both score labels and i18n key parity; run type-check/build/test/i18n check.

### 7. Wrong vs Correct
```vue
<!-- Wrong: a null score is coerced into a passing visual tier. -->
<span :class="scoreTierClass(score || 0)">{{ score || 0 }}</span>

<!-- Correct: preserve null semantics and explicit RQGM naming. -->
<span :class="scoreTierClass(score, thresholds)">
  {{ score == null || degraded ? '—' : score.toFixed(1) }}
</span>
```

## Atelier Design System (2026-12)

The workspace and public pages share the warm-paper "Atelier" language defined in
`frontend/src/styles/atelier.css`. New UI should compose its primitives instead
of introducing new pastel gradients, neon glows or stacked glass surfaces.

- **Tokens**: use `--studio-canvas`, `--studio-surface`, `--studio-surface-soft`,
  `--studio-ink`, `--studio-muted`, `--studio-line`, `--studio-accent`
  (cinnabar), `--studio-pine` and `--studio-gold`. They flip under `html.dark`;
  avoid hard-coded light/dark hex values in new components.
- **Current palette (2026-12-27 neutral-surface refinement, supersedes older
  Harbor & Honey hex lists in this file): Alabaster & Obsidian Harbor.**
  Clean neutral surfaces + refined, disciplined accents across all four
  presets (`harbor | cedar | camellia | nocturne`), eliminating saturated
  blue-green / forest / maroon tint washes across page backgrounds.
  Default `harbor` Light: canvas `#f7f8fa`, deep `#eef1f5`, surface `#ffffff`,
  raised `#ffffff`, soft `#f2f5f8`, strong `#e5ebf1`, ink `#111822`, ink-soft
  `#344254`, muted `#556477`, faint `#657487`, line `rgba(17,24,34,.09)`,
  strong `.17`; stage `#11161f` / soft `#1b2330`; sidebar `#f3f5f8`
  (`#ffffff` raised, ink `#111822`, muted `#4a596c`, faint `#637386`).
  Default `harbor` Dark: canvas `#0f1318`, deep `#0a0d11`, surface `#161b22`,
  raised `#1d242e`, soft `#13181f`, strong `#252e3a`, ink `#f2f5f8`, ink-soft
  `#cbd5e1`, muted `#94a3b8`, faint `#8090a4`, line `rgba(226,235,245,.11)` /
  strong `.21`; stage `#12161d` / soft `#1c222d`; sidebar `#0b0f14`
  (`#18202a` raised); shadows via `--studio-shadow-rgb` (`15, 23, 36` light /
  `2, 6, 12` dark).
  Accent light/dark: harbor blue `#14668a` / `#58c4e8`, pine `#16796b` /
  `#4fd1b5`, honey gold `#a66510` / `#f0be64`, warm clay `#b44c43` / `#eb8a7e`
  (legacy `--studio-plum*` names retained for alerts/errors), ocean `#19647e` /
  `#6ac4e5`. Solid fills always use the `-fill` / `-fill-hover` pair
  (`--studio-accent-fill`, `--studio-pine-fill`, `--studio-gold-fill`,
  `--studio-plum-fill`) with `--studio-on-fill` (`#ffffff`); dark `.studio-btn-ink`
  uses gold fill with `--studio-on-gold` (`#16120b`). Surface/ink RGB tokens
  (`--studio-ink-rgb`, `--studio-surface-rgb`, `--studio-surface-soft-rgb`,
  `--studio-shadow-rgb`) power translucent overlays, borders, and shadows so
  switching palettes never leaks Harbor RGBs. `theme-color` meta values are
  synced across `atelier.css`, `stores/theme.ts`, and `index.html` (`harbor`
  `#f7f8fa`/`#0f1318`, `cedar` `#f7f8f6`/`#0f1412`, `camellia`
  `#faf7f6`/`#141114`, `nocturne` `#f6f7f8`/`#0c0e11`). All 8 palette/theme
  blocks fix `--theme-*` and `--tw-ring-offset-color` names (no
  `--studio-theme-*` or `--studio-tw-ring-*` typos).
  Tailwind `neon.*` tokens use comma-safe
  `rgba(var(--studio-*-rgb), <alpha-value>)` syntax (never `rgb(... / ...)`
  with comma-separated triplets). Programmatic focus on `#main-content`
  suppresses the global `:focus-visible` outline (`outline: none; box-shadow: none;`),
  and global `:focus-visible` uses `outline: 2px solid var(--studio-accent); outline-offset: 2px;`.
  Never use `:global(html.dark) .x` inside Vue `<style scoped>` — use plain
  `html.dark .x`. Never pass raw `'var(--studio-*)'` strings to Canvas2D
  contexts; resolve them via `cssColor()` / `cssRgba()` from `useChartTheme.ts`.
  When changing tokens, audit literal hex/RGB colours across all component
  CSS, not only `atelier.css`; sync `main.css`, Tailwind config, `theme-color`
  and `PageHeader` / chart JS palettes.
- **Harbor Glyphs icon language (2026-12-27)**: do not drop stock Lucide
  glyphs into primary chrome. `AppIcon.vue` first checks
  `components/icons/harborGlyphs.ts::HARBOR_GLYPHS` (54 bespoke shapes, 24px
  viewBox, fill none + currentColor, 1.7px rounded strokes, subtle
  fill-opacity duotone). Add new core icons there on the 24 grid with a
  soft silhouette fill and geometric open corners; rarer utilities may fall
  back to Lucide at stroke-width 1.7. Keep size/variant/animate/ariaLabel
  API and decorative aria-hidden default. Brand logo is `BrandMark.vue` (twin
  sails + tide + honey sun) on accent tiles in Navbar, Showcase, Login,
  Home panel and ConfirmStartModal; don't substitute Rocket/BookOpen there
  (Rocket remains an action glyph only). `public/favicon.svg` mirrors the mark
  on the harbor gradient, never text glyphs or old red/yellow gradients.
  The icon overview asset is docs/assets/readme/harbor-icons.png; tests in
  tests/components/HarborIcons.spec.ts.

- **Runtime palette schemes (2026-12-27)**: `stores/theme.ts` owns
  `PaletteId = harbor|cedar|camellia|nocturne`, `PALETTE_PRESETS` (label/desc
  i18n keys, four swatch hexes, light/dark meta colors), persisted
  `xhs-palette`, `palette` ref and `setPalette()`. `applyTheme()` always sets
  `document.documentElement.dataset.palette` and picks `theme-color` from the
  preset + isDark. `index.html` validates/apply the same key before first
  paint. `atelier.css` keeps harbor as `:root` defaults and ends with
  `html[data-palette="…"]` light + `html.dark[data-palette="…"]` dark blocks;
  each overrides the full semantic token set and `--studio-*-rgb` values.
  Components must consume tokens or `rgba(var(--studio-accent-rgb), α)` —
  never hardcode a single palette hex in new CSS. Charts cannot parse CSS
  vars on canvas: use `cssColor()` / `cssRgba()` from `useChartTheme.ts`
  (getComputedStyle) inside a computed that reads `theme.value` so
  `themeStore.palette` invalidates it. `PalettePicker.vue` is the shared
  trigger/menu: Teleport, fixed viewport placement, role menu /
  menuitemradio, aria-expanded/checked, arrows/Home/End, Escape returns focus,
  outside pointer closes; tone default|sidebar|onDark. It is mounted in App
  guest group, Showcase/Replay headers, Navbar desktop/tablet, MobileTabBar
  more menu and TUI status bar. Avoid multiple root nodes if passing classes
  (Teleport fragments ignore fallthrough class). Add tests for palette
  persistence and picker keyboard behavior; verify all eight palette/theme
  combinations plus mobile headers.

- **Final palette (2026-12-27 earlier, superseded by Harbor & Honey above):
  pearl-blush paper + aubergine ink, colour from
  jewel accents/atmosphere — never brown or near-black surfaces.** User
  feedback history: first "整体太偏暗", then "棕色浓度太高，看着很奇怪；配色有点
  单调，加点动画", then continuing colour polish. Keep surfaces low-chroma; never
  restore sofa-brown (`#211c17` / `#2c2620` / walnut `#302922`) or near-black
  `#10110f` / `#0a0b09`. Light tokens: canvas `#faf6f4`, deep `#f1e9e6`,
  surface `#fffdfc`, raised `#ffffff`, soft `#fcf8f6`, strong `#f1e8e5`,
  ink `#282127`, ink-soft `#584d54`, muted `#776b72`, faint `#95878f`, line
  `rgba(64,44,55,.11)`; base stage `#302a35` (soft `#423a49`) is reserved
  for dark-stage primitives and small inverse controls in light mode; light
  Home / Showcase / Login heroes and Showcase `.featured-side` / Dashboard
  `.dash-next` override it with pearl pastel gradients (see light-mode budget
  below). Light sidebar tokens are pearl `#fbf5f4` (raised `#fffdfc`, line
  `rgba(64,44,55,.11)`, ink `#282127`, muted `#5f535b`, faint `#74666e`). Dark tokens (midnight indigo, final 2026-12-27): canvas `#1c1930`, deep
  `#131122`, surface `#29243f`, raised `#373050`, soft `#2e2948`, strong
  `#453d64`, ink `#faf4ff`, ink-soft `#e3d9f4`, muted `#c8bde0`, faint
  `#a498c0`, line `rgba(231,218,255,.18)` / strong `.32`; stage `#2d2848`
  (soft `#40385d`), sidebar `#151327` (raised `#2d2749`), ink `#fcf6ff`,
  muted `#d5c9e8`, faint `#ac9fc7`; shadows indigo-black rgba(7,4,20,…).
  Accents light/dark: cinnabar `#cf3931` / `#ff8f83`, pine `#157d70` /
  `#83e3d1`, gold `#b17a23` / `#f6cc7e`, plum `#7f5b98` / `#d7b1f3`, plus
  ocean `#1f758c` / `#84dff7` (`--studio-ocean{,-soft,-ink}`; WorkflowTheatre
  also uses ember/ocean local tones). Filled primary buttons keep
  `--studio-accent-fill` `#cb4339` light / `#cf3d34` dark with hover
  `#b3372e` / `#b8322a`; white text passes AA. `.studio-btn-gold` uses
  `#94651f` / hover `#7f561a`. `tailwind.config.js` warmStone (50 `#FDFBFF`, 100 `#FAF6FC`, 200 `#F0E9F5`,
  300 `#E0D5E8`, 400 `#C1B3CF`, 500 `#9C8EB0`, 600 `#7D6F8E`, 700 `#645775`,
  800 `#4A4062`, 900 `#322B48`, 950 `#211C33`) and the legacy dark remap in
  `main.css` (rgba triples in lockstep: 41/36/63 surfaces, 55/48/80 raised,
  69/61/100 accents, 231/218/255 lines, 8/5/22 shadows) must stay in sync with
  `atelier.css`; `<meta name="theme-color">` / store meta are `#faf6f4` light
  and `#1c1930` dark. Measured contrast: light ink/canvas 14.62:1, muted/canvas
  4.73:1, accent/canvas 4.57:1; dark ink/canvas 15.80:1, muted/canvas 9.59:1,
  muted/surface 8.33:1, faint/raised 4.60:1; dark coral/gold/pine/plum/ocean
  on canvas 7.72/11.26/11.27/9.32/11.27:1. Default dark + binary home theme
  remain unchanged.
- **Light-mode dark-area budget (2026-12-27 final)**: user feedback was
  "亮色模式下，暗部太多了". Light mode must never show a full dark sidebar,
  dark hero, dark login brand stage or dark next-action banner. Root
  `--studio-sidebar*` is pearl in `:root`; dark values live only under
  `html.dark`. `Navbar.vue` carries a complete `html:not(.dark)` block for the
  old hard-coded white alpha fills/icons/language hover. Home `.home-hero`,
  Showcase `.hero-stage` + `.featured-side`, Login `.login-stage` and
  Dashboard `.dash-next` override their backgrounds with pearl/pastel washes
  and local stage ink vars (`--studio-stage-ink/-muted/-line` → ink/muted/line),
  plus accent-ink labels, light borders, soft shadows and readable icons
  (white-variant AppIcons inside pale tiles need a scoped color override).
  Light `.studio-btn-ink` is plum `#7f5b98` / hover plum-ink with white text;
  account active pills are accent-soft, status filters pine-soft, Replay
  `button.bg-slate-900` accent-soft; Showcase active filter chips accent-soft.
  Every change is gated with `html:not(.dark)`; verify dark screenshots still
  show the aubergine stage/sidebar. Never fix a light-mode contrast bug by
  darkening the whole surface; choose a tinted light semantic surface first.
- **Dark-mode anti-haze rule (2026-12-27 final)**: user feedback was
  "暗色模式下有点灰蒙蒙的感觉". The dark theme is midnight indigo, not grey
  aubergine: keep canvas/surface chroma high enough (`#1c1930` / `#29243f` /
  `#373050` / `#453d64`), use lavender-tinted lines/shadows and vivid jewel
  accents; never reintroduce the old warm-grey `#211e26` / `#2d2932` /
  `#332e39` / `#443d49` values or raw warm-alpha shadows. Dark aura/glow overlays may be
  more chromatic than light ones (≥16–23% primary alpha, tinted secondary),
  and `.studio-card` gets a stronger coral/plum glaze plus lavender top
  highlight. `tailwind.config.js` warmStone 800–950 is indigo-shifted so
  `dark-explicit` legacy inputs avoid warm-gray boxes; the 137 `html.dark`
  remap blocks in `main.css` are converted with a dark-block-scoped script —
  never global-replace triples there because `:root` light tokens/comments
  share some literal colors. When touching dark tokens, audit `git diff` for
  unintended light-theme lines, validate contrast, screenshot dark and light
  side by side. Never carry dark-only modifications into `html:not(.dark)`
  overrides or the TUI fixed Tokyo-night palette.
  - **Dark selected/action materials (2026-12-27 carry-on)**: do not leave active
    account/status pills or primary ink buttons as stark white (`--studio-ink` /
    `dark:bg-white`) in dark mode. AccountScopeBar dark active uses coral-soft
    with `--studio-accent-ink` and `rgba(255,143,131,.56)` border; its count
    sits on `rgba(10,6,24,.28)` and the workspace badge uses pine-soft/ink.
    Amber chips stay gold and use pine-soft/ink badges. StatusFilterBar dark
    active is pine-soft with pine-ink and count opacity .82; Showcase active
    filter chip is accent-soft; Replay `button.bg-slate-900` is overridden under
    `html.dark` to accent-soft with accent-ink and inset accent ring. Dark
    `.studio-btn-ink` is solid plum `#7952a3` / hover `#8560b0` with `#fffaff`
    text (5.74:1); light stays `#7f5b98`. Keep these overrides scoped by
    `html.dark` or `html:not(.dark)` and check both screenshots.
- **Palette-wide compatibility**: `tailwind.config.js` remaps Tailwind's stock
  scales (`slate/gray`, `rose/red/pink`, `violet/purple/fuchsia/indigo`,
  `teal/cyan/emerald/green/sky/blue`, `amber/orange/yellow`) and `white/black`
  onto the warm Atelier scales. Legacy components using those utility names
  inherit the studio palette automatically; do not reintroduce old cool hex
  values or import stock Tailwind palettes into new code.
- **Atelier Lumen ambient/light pass (2026-12-27 final)**: `App.vue` mounts
  `.workspace-atmosphere` inside `.liquid-mesh-bg` for every non-home/non-TUI
  route with four low-opacity `.workspace-aura-{rose,gold,pine,plum}` fields
  (30/34/37/40 s transform/opacity drift; mobile ≤639 and reduced motion stop
  at opacity .62 with `will-change:auto`). Keep these decorative spans inside
  the fixed backdrop; never place them in document flow or add filters/blur.
  `.studio-card` carries a faint double-diagonal coral->clear and
  teal-or-plum->clear glaze; scoped `background:` overrides (e.g. `.dash-hero`)
  intentionally replace it. `PageHeader` owns the `::before` 2 px colored
  index line and the icon tile owns a subtle diagonal highlight; do not
  reclaim those pseudos. `WorkflowStartForm` mode buttons use `v-spotlight`
  (their `::after` remains elevation; `::before` belongs to spotlight).
  `Dashboard` `.dash-hero` uses `v-pointer-glow` plus a `.pointer-glow-layer`
  child with slightly lower opacity than Home; placeholder spans in
  `.liquid-mesh-bg` remain hidden by the global `> div {display:none}` rule.
  Sync explicit accent constants in charts/PageHeader/MetricCard/showcase
  tone classes when token values change; they do not inherit CSS variables.
- **Primitives**: `.studio-card`, `.studio-card-soft`, `.studio-card-stage`,
  `.studio-card-hover`, `.studio-chip` (+ `-accent`, `-pine`, `-gold`),
  `.studio-btn` (+ `-primary`, `-pine`, `-ink`, `-line`, `-quiet`, `-stage`,
  `-stage-line`), `.studio-field`, `.studio-eyebrow`, `.studio-display`,
  `.studio-section-title`, `.studio-label`, `.studio-prose`.
- **Page headers**: route views use `PageHeader` (`.studio-page-header`); new
  pages must not hand-roll another gradient hero header.
- **Every route is bilingual and switchable (2026-12-27)**: `LanguageSwitcher`
  is the only language control; `compact` is the single accessible toggle for
  tight public headers / TUI status bar, `tone="sidebar"|"onDark"` re-skins it
  for dark chrome. It lives in Showcase/Replay headers, App's floating group
  for guest Login/NotFound, workspace Navbar/MobileTabBar and AgentTUI. New
  copy must exist in both locale JSONs. `stores/language.ts` ignores stale
  async loads and syncs `<html lang>`; `index.html` applies the persisted
  language/title before boot; App watches `ROUTE_TITLE_KEYS` for titles of
  every non-public-meta route. Showcase/Replay watch translated
  `seoTitle`/`seoDescription` computed values (not locale alone) and English
  SEO titles use `·`, not `|` (vue-i18n plural separator). Predefined niche
  values stay canonical Chinese for APIs but display via
  `utils/niche.ts::localizeNiche`; known values hide CreatorStats' duplicate
  raw input. Built-in governance prose uses `utils/localizedBuiltins.ts`, with
  unknown backend text passed through; safety gate descriptions live under
  `settings.safetyGates.descriptions` with a label fallback for unknown
  Chinese descriptions in English. Never translate user-generated titles,
  account names, hashtags or generated copy.
- **Public Showcase feature modules (2026-12-27)**: `Showcase.vue` composes
  `WorkflowTheatre.vue` (six-stage interactive tab panel, tone classes
  `coral|gold|plum|pine|ember|ocean`, roving `tabindex`, Arrow/Home/End
  keyboard wrap, `stage-swap` opacity/translate transition only) and
  `FeatureGallery.vue` (three `.feature-card` entries for trend/brief/free,
  CSS-only trend/Brief/agent miniatures, `v-reveal` + `v-spotlight` +
  `.studio-card-hover`, root `v-motion-pause`; trend bars 4.6s and agent cursor
  1.45s animations stop on mobile/reduced motion). End the page with four native
  `<details class="guide-item">` Q&As (first open), no extra JS state. Desktop
  nav links `特色展示` (#studio-tour) and `精选案例` (#cases) appear at ≥820px.
  Section indices: tour 01, featured 02, cases 03, feature gallery 04, guide 05.
  CTA `goCreate('features')` tracks position `features`. Keep all new copy in
  both `zh-CN.json` and `en.json` and keep the section headings visually
  consistent with `.section-title` / `.section-index` (each component owns its
  scoped copy because it renders below scoped pages). Tests in
  `Showcase.spec.ts`: tab click/ArrowRight selection and panel id swap, three
  mode cards, four guide details, desktop nav labels, gallery CTA routing.
- **Dark-mode exception**: elements whose background is intentionally fixed
  light (for example the public featured-case dossier) must pin their own
  light token values on that scope. Otherwise inherited `--studio-*` values
  flip with the page theme and break contrast.
- **Legacy glass**: `.liquid-glass*` and `.card` are mapped to the Atelier
  surface tokens. Do not add rules to the legacy remap block in `main.css` for
  new components; theme them with tokens or explicit `dark:` classes. The
  legacy dark remap's hard-coded cool slate/teal/violet/rose literals were
  converted to the warm Atelier equivalents (matching the Tailwind palette
  remap) so old child nodes without `dark-explicit` no longer turn navy/indigo
  in dark mode; use `--studio-*` variables for any new rule.
- **Settings tabs**: the mobile tab list is a horizontal scroller. `Settings.vue`
  centres the active tab on mount and when `activeTab` changes so deep links
  such as `?tab=acceptance` or telemetry never open with the selected tab
  hidden offscreen. Keep `tabsNavRef` on the `<nav>` and `.settings-tab-active`
  on the selected button when adding tabs.
- **Settings data tables**: acceptance signoff uses
  `table.min-w-[640px]` inside a keyboard-focusable (`tabindex="0"`,
  `role="region"`) overflow-x container so the 5 columns stay readable on
  mobile; telemetry uses the same focusable region pattern for its 579px-wide
  breakdown table. Gate statuses are normalized (`trim().toLowerCase()`) and
  include `pending` / `in_progress` / `signed_pass`, and canonical publish
  refusal reasons (`human_refusal`, `interlock_incomplete`,
  `completion_incomplete`, etc.) must have zh/en copy rather than raw keys.
- **Expanded Review panels**: read-only helper surfaces either opt out of the
  legacy remap via `dark-explicit` on coloured nodes or use Atelier token
  primitives (`ReviewContentPlan` → `.review-plan-card`, `ReviewIntentBranch`
  → `.review-intent-chip`, revision hints → saffron callout). When adding data
  to the pending-review fixture, keep this dark-mode check: no navy/indigo
  blocks should remain in the expanded panel.
- **Mobile chrome**: authenticated mobile pages must not show the floating
  `ThemeToggle` over route content. Theme switching lives in the sidebar
  footer (tablet/desktop) and inside the MobileTabBar "More" menu (mobile).
  The More menu moves focus to its first navigation item only when opened by
  keyboard (Enter/Space); pointer-opened menus leave focus on the trigger so a
  clipped focus ring does not flash across the pointer UI. Escape must restore
  focus to the trigger.
- **Public replay mobile header**: below `sm` the subtitle/status row under the
  case title is hidden and the CTA uses the compact text size, so the title,
  CTA and theme toggle fit on one 390px row without wrapping badges. Evidence
  state chips inside step detail must be `w-fit self-start` (otherwise a flex
  column stretches them into full-width bars).
- **Mobile list headers**: `FreeDraftHistoryPanel` overview stats use a
  three-column compact grid on mobile so the draft list remains near the first
  viewport; account rows in Settings wrap their actions onto a second line
  instead of truncating the account name.
- **Buttons**: `NeonButton` keeps its legacy `transition-all duration-200`
  compatibility classes because the Theme 3 acceptance test asserts them; the
  visual transition itself is defined by `.studio-btn`.
- **Visual QA**: `frontend/scripts/visual-qa.mjs` captures fixture-backed
  screenshots (`--themes light,dark --viewport desktop|mobile|all`). Run it
  against the Vite dev server after layout changes and check
  `page overflow === 0` and zero console errors.

### Performance guardrails (2026-12)

The 0.19 CLS on authenticated routes came from the async Navbar arriving after
first paint and pushing `#main-content` right by 272px. `App.vue` now renders a
fixed-width `.app-sidebar-slot` before the async sidebar resolves. Never replace
that slot with a bare `v-if="!isMobile"` Navbar.

- **No large blur effects**: avoid `filter: blur(...)` on multi-rem decorative
  glows and avoid `backdrop-filter` on scrolling/sticky chrome. Use layered
  radial gradients and opaque paper surfaces instead. Legacy `backdrop-blur-*`
  utilities are neutralised globally in `atelier.css`.
- **Motion system (restored 2026-12)**: animation is part of the Atelier identity —
  editorial entrances, a living hero, tactile buttons/cards — but every
  continuous or hover effect must stay on the compositor (`transform` /
  `opacity`). Do not remove motion purely to save paint; instead apply the
  patterns below and verify with `perf-audit.mjs`.
  - **Ambient loops**: only Showcase hero glow/backplate/tag ring + capability
    marquee, the fixed Showcase paper atmosphere (below), Home hero glow/ready
    ring, Dashboard hero aura/status ring/progress
    sheen, the shared PageHeader tone halo (below), and a WorkflowNode running ring. Each page wraps its animated owner
    with `v-motion-pause` (toggles `.motion-paused`, CSS sets
    `animation-play-state: paused` when offscreen). The marquee pauses on hover;
    desktop uses two identical `.rail-copy` tracks with a `translate3d(-50%)`
    keyframe, mobile/reduced-motion removes the duplicate and uses native
    horizontal scroll. No `filter`/`backdrop-filter` on these layers.
  - **Paper atmosphere (final 2026-12-26): four gentle color fields +
    moving grain, no spinning sunbursts.** `.showcase-atmosphere` is a
    `position: fixed` layer behind the isolated `.showcase-studio`
    (`z-index:-2`) on a neutral ivory/graphite base. Warm/cool radial washes
    (rose/coral, saffron, teal, plum; tint alphas ≈0.10–0.22 light, 0.05–0.16
    dark) carry the color, so the base stays low-chroma. Four
    `.showcase-aura-{warm,gold,pine,plum}` fields animate over 22 / 25 / 28 /
    31 s with translate up to ≈2.4rem, scale ≤1.04, opacity ≈0.5–0.94
    (`showcase-aura-*-drift`); animation is visible but calm. The dot `::after`
    layer covers `inset:-24px`, repeats every 22px and translates 22px over
    28 s (`showcase-grain-drift`) for subtle moving paper grain.
    `.showcase-engraving-*` and `.showcase-studio::after` remain **static
    faint concentric contours** (alpha ≈0.04–0.055, radial-gradient only, no
    conic rays, no rotation, no `will-change`). Do not restore spinning
    ornaments, sunburst rays, huge scale pulses, filter/blur/backdrop-filter
    or animated background gradients; the user rejected both "浮夸" motion and
    a flat monotonous palette. **Hero aurora (continuation polish)**: the dark
    Showcase `.hero-stage` carries the base coral `.hero-stage-glow` (20 s) plus
    three absolutely positioned inner aurora spans `.hero-stage-glow-{gold,pine,
    plum}` (24 / 27 / 30 s; radial gradients alpha ≈0.18–0.22 at the core, no
    blur/filter). Home `.home-hero` mirrors it with `.home-hero-glow-{gold,pine,
    plum}` (24 / 26 / 29 s) beside the base coral 20 s glow. All use only
    translate ≤1.5rem / opacity / scale ≤1.04, sit behind `.hero-copy`/body
    text and are disabled by the existing `v-motion-pause` parent and reduced
    motion list. At `max-width:640px`/`639px` hero glows also stop
    (`animation:none`, `will-change:auto`, opacity .78) while retaining static
    colour. `.studio-card` gets `inset 0 1px 0 rgba(255,255,255,.62)` top
    highlight and `.studio-card-stage` gets `inset 0 1px 0 rgba(255,249,238,.12)`
    for tactile depth. Dashboard base aura 18 s (≤0.65rem, scale 1.035); tiny
    state/tag/ready rings stay local. Below `640px` the aura/grain animations
    stop (opacity .68 static colour remains) and secondary engravings dim/hide;
    `prefers-reduced-motion` stops them too and clears `will-change`.
  - **Authenticated canvas**: keep `#app` transparent (both themes) so the fixed
    `z-index:-1` `.liquid-mesh-bg` paints above `html/body`'s canvas and below
    content; an opaque `#app` silently hides the whole atmosphere. Do **not**
    add `isolation:isolate` to `.app-shell`: that traps fixed `z-modal=50`
    MobileTabBar beneath a Teleport-to-body `z-dropdown=40` scrim, blocking
    pointer clicks inside the More menu (ThemeToggle/language/nav). This was
    caught by Playwright after the backdrop fix and resolved by restoring root
    stacking plus transparent `#app`. `.app-shell-home` (route name `home`)
    extends `.liquid-mesh-bg` with a static low-alpha four-hue wash, faint
    static concentric contours and the `.home-atmosphere` child containing four
    `.home-aura-{rose,gold,pine,plum}` fields animated 22 / 26 / 29 / 32 s
    (translate ≈1.4–1.8rem, scale ≤1.045, opacity ≈0.5–0.9) using only
    transform/opacity. App renders these spans only when `route.name==='home'`;
    `.liquid-mesh-bg > span` deliberately bypasses the `> div {display:none}`
    reset. Mobile (`max-width:639px`) and reduced motion stop the home auras
    and keep opacity .68 static colour. Other routes keep the quieter static
    paper wash with lower tint and dot alpha.
  - **Homepage theme**: Showcase (`/`, route `showcase`) and signed-in Start
    (`/start`, route `home`) pass `binary` to `ThemeToggle`, which only chooses
    explicit `dark`/`light` via `themeStore.setMode`; it never enters `system`.
    `themeStore.ensureHomeTheme()` resolves `system` to persisted `dark` on those
    routes (explicit light/dark are preserved), is invoked from App mount/route
    watch, and `index.html`'s pre-paint script defaults `/`, `/start`,
    `/index.html` to dark unless a stored explicit light/dark exists. Replay,
    workspace data pages and auth/not-found keep the tri-state `toggle()`.
  - **Hover elevation**: `.studio-card-hover::after` is a transparent overlay
    containing only the larger shadow; its `opacity` fades in on hover/focus.
    `.studio-btn::after` is a clipped light sweep moved by `translate3d` +
    `skewX`. Never transition `box-shadow` or `background-position` on large
    cards; `.mode-card::after` follows the same opacity-shadow pattern.
  - **Reveal / spotlight**: `v-reveal` is for below-fold marketing cards and
    method steps only (never the primary result container); after the entrance
    it removes `reveal-base`/`will-change` so later hover transitions do not
    inherit the stagger delay. `v-spotlight::before` is a fixed radial-gradient
    sprite translated by `--sx/--sy` offsets written by the directive relative
    to the card centre; pointermove must not repaint a background gradient.
  - **Pointer-reactive hero glow**: `v-pointer-glow` (`directives/pointerGlow.ts`)
    is attached to Showcase `.hero-stage` and Home `.home-hero`; its
    `.pointer-glow-layer` span is a pre-painted 34rem radial-gradient pearl
    behind hero text (`z-index:-1` Showcase; `z-index:0` Home below the relative
    body). On fine-pointer non-reduced-motion environments it writes centre-
    relative `--pgx/--pgy` from a rAF-throttled `pointermove` and toggles
    `.pointer-glow-active` on enter/leave (CSS changes only `opacity` on
    leave and `translate3d` + `will-change:transform` while active). No
    reactive Vue state per move; no gradient/background-position repaint.
    Coarse pointers, touch and `prefers-reduced-motion` return before adding
    any listener; cleanup cancels pending rAF and removes listeners/classes.
    Do not attach `v-spotlight` directly to `.hero-stage` (its `::before`
    already paints the grid); use the dedicated layer. Unit coverage in
    `MotionPrimitives.spec.ts` asserts relative offsets, leave state and
    coarse/reduced skip.
  - **Workspace tone halo**: `PageHeader.vue` attaches `v-motion-pause` and
    inline `--page-tone` / `--page-tone-soft` (from `toneColors` /
    `toneSoftColors` keyed by the existing `pink|cyan|purple|peach|slate`
    tone prop) to its `<header class="studio-page-header">`. The shared
    `.studio-page-header::after` pseudo is a 36rem×17rem pre-painted radial
    halo in that tone plus a faint teal secondary, drifting 26 s via
    translate ≤1.4rem / opacity .62–.95 / scale ≤1.035. Parent has
    `isolation:isolate`, pseudo `z-index:-1`, `pointer-events:none`.
    `.studio-page-header.motion-paused::after { animation-play-state:paused }`;
    mobile `max-width:639px` and reduced motion stop it and clear
    `will-change`. No blur/filter/backdrop-filter. Dashboard `.dash-hero`
    sets `isolation:isolate`, `--dash-tone-soft` (accent/pine/gold soft by
    state tone), uses it for `::before`, and adds a complementary teal+plum
    `::after` aura (`dash-aura-cool-drift`, 24 s, left/bottom, z-index:-1);
    both are listed in `.dash-hero.motion-paused` pause rules and in mobile /
    reduced-motion stop rules.
  - **Reduced motion**: every new keyframe needs a
    `prefers-reduced-motion: reduce` escape that disables the animation and
    restores the visible state; `vReveal` skips its hidden state and
    `vSpotlight` stays inert for coarse pointers/reduced motion.
  - **Immersive route fade and fixed-backdrop CLS**: `PageTransition.vue`
    chooses `:name="route.name === 'showcase' || route.name === 'replay' ?
    'page-fade' : 'fade-slide'"`. Do **not** use the transform-based
    `fade-slide` on those two routes: while its class is active, any transform
    on the route wrapper makes it the containing block for the descendant
    `position:fixed` `.showcase-atmosphere`; when Vue removes the animation
    class the backdrop jumps from wrapper-relative to viewport-fixed and Chrome
    records a first-load CLS of ≈0.354 (sources: `showcase-aura-*` and
    `showcase-engraving-bottom`). `page-fade` animates only opacity (leave is
    out of flow like the workspace leave), preserving route motion without
    changing containing blocks. Workspace routes keep `fade-slide`. Verified
    from a warmed-cache fresh document: CLS 0.354 → 0 after the change.
  - **Reference numbers with final neutral palette + inner/outer hero aurora
    (production preview, 1440×1000, latest repeat)**: Showcase 165.0 fps
    scroll / 6.4 ms scroll max gap / 18.2 ms max hover gap / CLS 0; Home 165.0
    fps / 36.3 ms hover max / theme 40.7 ms light→dark, 23.8 ms dark→light /
    CLS 0; Dashboard 165.0 fps / 6.2 ms hover max / theme 18.5 ms light→dark,
    12.1 ms dark→light / CLS 0; no long tasks. History 165.1 fps, Analytics
    166.1 fps, full expanded Review 121.0 fps from the same day's stable
    samples. Values fluctuate with host load; take repeated samples before
    calling a regression. A runtime Playwright probe confirmed all four
    Showcase and Home background auras plus all four inner hero glows change
    transforms/opacity over time, and the pointer glow follows the mouse
    (`--pgx/--pgy`, opacity 1 on enter; `--pgx/--pgy` change; opacity 0 and
    class removed on leave; touch reports no activation/variables), mobile reports
    `animation-name:none` / `will-change:auto`, and the public grain pseudo
    animates on desktop.
    Workspace-halo follow-up samples under varying host load: Home 165.1 fps,
    Dashboard/History/Analytics 165.0 fps, Showcase 157.9–165.0 fps, expanded
    Review 122.7 fps; CLS 0 (Analytics .002), no long tasks. Runtime probe:
    Analytics header halo transform/opacity changing, `motion-paused` true after
    scrolling 1161 px, reduced-motion Hero glows/auras/grain all `none`.
    Expanded Showcase feature-module follow-up (2026-12-27): 621 DOM nodes
    (was 327), stable-load sample 165 fps scroll / 6.3 ms max scroll gap /
    307 ms load / CLS 0 after `page-fade` fix; hover sample had two >20 ms gaps
    under host load, so re-sample before treating hover as regressed. Runtime
    probe: all 6 tabs update `aria-selected` and panel content/id, ArrowLeft
    wraps from first to last, Home returns first; gallery cards reveal opacity1
    on scroll, bar/cursor animations run when visible and pause offscreen;
    FAQ details toggles [true,false,false,false] → [true,true,false,false];
    mobile 390px and 1248px sections have scrollWidth === clientWidth; English
    and Chinese desktop screenshots reviewed.
- **Intent-driven prefetch only**: `scheduleIdleStartPrefetch` may warm only the
  lightweight Home chunk. Do not eagerly import `AgentTUI.vue` (~425 KB + xterm
  deps) or Dashboard from `Home`/`WorkflowStartForm` mount. TUI warms when the
  user selects Free Creation; other destinations warm on hover/focus/pointerdown.
- **CSS containment caveat**: `content-visibility: auto` is fine on below-fold
  cards/charts (`case-card`, `history-row`, charts, analytics insights), but do
  **not** put `contain: paint/layout` on the fixed `.liquid-mesh-bg` canvas — it
  measurably regressed scrolling on Dashboard/Analytics in headless Chromium.
- **Hover/paint cost**: cards transition `transform`/`border-color` and animate
  the shadow overlay's `opacity`; avoid animating `box-shadow` itself across
  large lists. Button sheen/swing layers are hover-only, not persistent layers.
- **Performance QA**: `frontend/scripts/perf-audit.mjs --base <preview-url> --tag <name>`
  records CLS, load long tasks, scroll FPS, hover frame gaps, click-to-paint
  latency, CDP task/style/layout time and theme-toggle cost against deterministic
  fixtures. Compare production previews (`vite preview`) rather than only dev.
