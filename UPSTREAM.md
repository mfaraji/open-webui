# Upstream maintenance

`origin` is the Ashpazi fork (`mfaraji/open-webui`) and `upstream` is official Open WebUI. This fork is currently based on `v0.13.5` plus the Dana overlay (below) and these Ashpazi commits:

- `1cf40b72e` build: raise Node heap limit for frontend build
- `5e01fe603` feat: add PWA install prompt
- `0cbb77d8e` feat: add server-side Google Drive integration via workspace MCP gateway

## Updating to a release

Create `upgrade/open-webui-vX.Y.Z`, then fetch and merge the tag without rewriting published history:

```sh
git fetch upstream --tags
git switch -c upgrade/open-webui-vX.Y.Z main
git merge --no-ff vX.Y.Z
```

Never rebase published `main`. During a conflict, accept new upstream behavior first and then reapply the smallest Dana presentation or integration patch needed.

## Dana overlay (`src/dana`)

Frontend customisations live in `src/dana`; upstream files carry only short, marked hook lines. After any upstream merge, work through this list instead of resolving conflicts file by file.

| Part | Where | How it reaches the app |
|---|---|---|
| Component/module overrides | `src/dana/overrides/<path under src/lib>` | `vite/vite-plugin.ts` resolves any `src/lib/<path>` import to the override when one exists (works for `$lib/...` and relative imports). An override reaches the original with `import ... from '$lib/<path>?upstream'`. |
| Override ledger | `src/dana/overrides/manifest.json` | Records the upstream git blob each override was copied from. `npm run dana:check` lists overrides whose upstream file changed (review each against the upstream diff) or vanished (error). |
| Theme | `src/dana/theme/` (tokens, base, rtl, components, `theme.css` for Tailwind `@theme`) | `src/dana/theme/index.css` imported once in `src/routes/+layout.svelte`; `theme.css` imported once in `src/tailwind.css`. |
| Pre-paint boot | `static/dana/boot.js` | `<script src="/dana/boot.js">` in `src/app.html`, right after upstream's theme script: locale/direction, `data-theme`, browser theme colour, splash colours. |
| Our modules | `src/dana/{components,lib}`, alias `$dana` | Imported by overrides and hook lines. |
| Strings | `src/dana/i18n/{en-US,fa-IR}.json` | Merged over the bundled catalogue in the `i18n/index.ts` override; excluded from `i18n:parse`. |
| RTL class swaps | `scripts/dana/rtl-codemod.mjs` over `rtl-codemod.files.json` | Not hand-edited. After a merge: take upstream's version of each listed file, run `node scripts/dana/rtl-codemod.mjs`, commit separately. `--check` lists files not yet converted. |

`DANA_UI=0` (Docker build arg, default `1`) turns off overrides and the theme import for a plain-upstream UI. The hook lines, `boot.js` and the locale/Persian-digit behaviour they provide stay active; use it to compare layouts and to isolate regressions.

### Design tokens

`src/dana/design/tokens.json` is the Ashpazi AI design system's token file. `npm run dana:tokens` generates `src/dana/theme/ds-tokens.css` (`--ds-*`) from it, and `theme/tokens.css` maps the app's `--dana-*` roles and upstream's gray scale onto those. Update the palette by replacing `tokens.json` and regenerating; `node scripts/dana/tokens.mjs --check` fails when the CSS is stale. OLED is not part of the design system and is derived in `tokens.css`.

### Hook lines

Every edit in an upstream file is marked `dana-hook` (`npm run dana:check -- --hooks` lists them). Re-apply from the diff against the upstream tag after a merge. Files with hooks:

- `src/routes/+layout.svelte` (theme CSS import, locale boot, reconnect on resume/online, PWA prompt, connection pill)
- `src/routes/auth/+page.svelte` (login page always English), `src/routes/(app)/admin/+layout.svelte` (upstream tab row hidden, `AdminShell` navigation)
- `src/lib/components/chat/Chat.svelte` (stream watchdog, stall detection, HTML message previews, suggestion fill-only, Generative UI toggle on by default)
- `src/lib/utils/index.ts` (Persian digits in relative times, `{{USER_LANGUAGE}}`), `src/lib/components/channel/MessageInput.svelte` (`{{USER_LANGUAGE}}`)
- `ChatList.svelte`, `ChatsModal.svelte` (Jalali history group labels), `SearchModal.svelte` (Persian result count)
- `Markdown/MarkdownTokens.svelte`, `Markdown/MarkdownInlineTokens.svelte` (bidi: `dir="auto"` cells, logical table alignment, `<bdi>` links)
- `common/ToolCallDisplay.svelte`, `chat/Messages/{structuredOutput.ts,Markdown/MarkdownTokens.svelte}`, `layout/{InboxPanel,InboxHost}.svelte`, `apis/notifications/inbox.ts`, `workspace/Models/BuiltinTools.svelte`, `utils/ui-visibility.ts` (approval cards, inbox labels, the `dana` builtin tool; see Patch inventory)
- `chat/Settings/Account.svelte` (renders `DanaIntegrations`: external MCP access and Telegram, which lost their tab when upstream removed personal Integrations in v0.13.5)
- `ModelSelector/Selector.svelte`, `ModelSelector/ModelItem.svelte` (search by shown label, exact ID in labels, `dir="auto"` trigger)
- `Messages/MCPApp.svelte` (tools the server flags as auto-approved skip the generic confirmation)
- `src/tailwind.css`, `src/app.html` (one line each)

### Overrides and why

Copied verbatim from upstream with Dana changes (Phase 3 of the redesign rewrites most of these): `layout/Sidebar.svelte`, `layout/Sidebar/{ChatItem,UserMenu}.svelte`, `chat/{MessageInput,Placeholder,Suggestions,ModelSelector,Artifacts}.svelte`, `chat/MessageInput/InputMenu.svelte`, `chat/Messages/{UserMessage,ResponseMessage}.svelte`, `chat/Messages/Markdown/MarkdownInlineTokens/TextToken.svelte`, `common/{Dropdown,MobileSwipePanel}.svelte`, `i18n/index.ts`. Thin override: `utils/localizedContent.ts` (re-exports upstream; adds Persian-first prompt suggestions and makes `resolveLocalizedModelName` return the picker name with aliases, so every caller, including workspace pages, shows the same name).

### Mobile-first UI (design mockup)

- Phones (`$mobile`, under 768px) get the mockup layout; desktop keeps upstream's structure with the same palette. Shared pieces live in `src/dana/components/ui/` (`Sheet`, `Icon`) and `src/dana/components/ModelSheet.svelte`; `src/dana/lib/stores/chatChrome.ts` bridges the top bar and the composer's model selection.
- `chat/Navbar.svelte` (override): menu | model pill | new chat | actions. The pill opens the model sheet. Desktop uses upstream's tab bar (`tabbed`), which has no pill, so `chat/ModelSelector.svelte` keeps upstream's `Selector` dropdown there (compare and pin stay desktop-only) and renders the sheet on phones.
- `common/Dropdown.svelte` gained a `sheet` prop: on phones the content is a bottom sheet with scrim and grabber (used by the composer's `+` menu, `InputMenu`). Other menus can opt in with `sheet`.
- The composer is one row on phones, done in `theme/components.css` by turning the footer into `display: contents`. If upstream restructures the `MessageInput` footer, check those selectors first.
- Answers show no avatar or name (kept as screen-reader text); the user bubble is start-aligned. `common/FileItem.svelte` isolates file names with `<bdi>`.
- Action menus (`Dropdown` with `closeOnSelect`: chat ⋯, sidebar chat menu) are bottom sheets on phones; delete rows are matched by their translated label and coloured as danger. Long-press on a chat row opens its sheet (`longPress` action in `ChatItem`).
- Messages and the composer use a 768px column (CSS override of `max-w-[58rem]`); a disclaimer line shows under the desktop composer.
- Desktop top bar stays upstream's tab strip (no model pill, Share and ⋯ as upstream); the model is chosen in the composer.
- Not done on phones: message actions beyond the usual row scroll sideways instead of moving into a menu; the chat actions sheet and long-press on chat rows reuse upstream's menus.

### Merging an upstream release

1. `git merge --no-ff vX.Y.Z` on `upgrade/open-webui-vX.Y.Z`.
2. For files listed in `rtl-codemod.files.json`: take upstream's version, rerun the codemod. Files with hook lines: take upstream's version, re-apply the hooks above.
3. `npm run dana:check`: for each drifted override run `node scripts/dana/check-overrides.mjs --rebase <src/lib path>`. It three-way merges upstream's change since the recorded blob into the override (conflict markers where both sides touched the same lines; fix them by hand) and records the new blob. If upstream rewrote the file, `--adopt <path>` it afresh and re-apply the Dana changes from `git diff <old tag> main -- <override>`.
   An override whose upstream file is gone is dead: move its Dana parts to a hook or component, delete it and its manifest entry.
4. Run the regression checks below.

## Patch inventory and hotspots

- Build-memory configuration can conflict with package scripts and Docker build setup.
- PWA install prompt and asset mounting can conflict with manifests, static assets, service workers, and app layout startup.
- Google Drive gateway changes can conflict with server config, integration settings, user-forwarding headers, and backend APIs.
- Persian-first work (locale, theme tokens, RTL shell, digits/dates, bidi, HTML preview, assistant naming) is the overlay above; backend pieces are `utils/search_text.py` with `routers/search.py` and `models/chats.py` matching (Persian/Arabic variants, half-spaces; tests in `backend/tests`).
- ChatGPT share links (`#https://chatgpt.com/share/...` and the fetch-URL tool): `retrieval/web/chatgpt_share.py` plus a hook right after `validate_url()` in `_get_content_from_url_sync` (`retrieval/utils.py`). The generic loader gets an empty bot-shell from chatgpt.com, so this fetches the share page with a browser User-Agent through the SSRF-safe session and decodes the React Router turbo-stream data embedded in it. It depends on ChatGPT's page format (`loaderData[...].serverResponse.data`); drift shows up as "Could not read the conversation from this ChatGPT link". Tests: `backend/tests/test_chatgpt_share.py`.
- Generative UI (branch `feat/generative-ui`; docs in `docs/generative-ui/`): new code lives in `src/lib/genui/`, `backend/open_webui/genui/` (shared contract `catalog_v1.json`), `src/routes/genui-playground/` (dev-only), `tests/genui-e2e/`. Core touch points, all marked "Generative UI": `MarkdownTokens.svelte` (2 imports + 3-line `genui` dispatch before the `code` branch), `ContentRenderer.svelte` (`setContext('genui-message', …)`), `ResponseMessage.svelte` (Copy → text projection, TTS skips views), `fa-IR`/`en-US` translation keys, `SettingsModal.svelte` / `routes/(app)/admin/+layout.svelte` / `AdminTabIcon.svelte` (admin tab), `vite.config.ts` (`server.fs.allow` for the catalog), `backend/open_webui/main.py` (router mount), `utils/middleware.py` `background_tasks_handler` (strip genui fences). Hotspots: marked token shape and the `done` prop in `MarkdownTokens`, `ContentRenderer` props (`output`, `allowEmbeds`, `compactPreview`), function/filter APIs (`Functions`, `load_function_module_by_id`, `defaultFilterIds`), `add_or_update_system_message`, outlet persistence. Reapply the hunks after taking upstream; `docs/generative-ui/README.md` lists them with purposes.
- Automation browser tabs: Open Terminal's browser tools only act on a Chrome-mode tab opened for the chat, which a person opens from the + menu, so scheduled runs could use the terminal but not the browser. `open_machine_browser_tab` / `close_machine_browser_tab` in `utils/machines/__init__.py` open one through the machine's internal `/browser/sessions` API (create, then PATCH `mode: chrome`) and close it after the run; the two `CHAT_COMPLETION_HANDLER` calls in `utils/automations.py` are wrapped. A chat that already has a tab, or a machine without a browser, is left alone. Hotspots: Open Terminal's `/browser/sessions` and `/browser/tabs` contract (`include_in_schema=False`, so it can change silently) and the `X-Session-Id` = chat id convention. Tests: `backend/tests/test_automation_browser_tab.py` (needs the app image).
- Phone reminders (Web Push). New, self-contained: `utils/webpush.py` (VAPID + RFC 8291 encryption on `cryptography`/`pyjwt`, no new dependency), `models/push.py` + migration `8b3f0c6d2e17` (`push_subscription`, `push_delivery`), `utils/push_notify.py` (send to a user's devices, log the outcome), `utils/reminders.py` (per-occurrence delivery, including repeats, deduplicated by a unique `push_delivery.dedupe_key`), `routers/push.py` (`/api/v1/push`, owner-only). Touch points: `main.py` (import + `include_router`, marked "Dana"), the scheduler loop in `utils/automations.py` (one marked call after `_check_calendar_alerts`), and in `tools/builtin.py` the calendar create/update tools gained `repeat` and `confirmation_token` (a summary is returned and nothing is saved until the token from that summary comes back; helpers `_reminder_preview`, `_reminder_token`, `_check_repeat` after `_event_to_dict`). Upstream's own in-app alert still alerts a repeating event only for its first start; the push path does not depend on it. Config: `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`. Tests: `backend/tests/test_webpush.py` (RFC 8291 vector, runs anywhere), `backend/tests/test_reminders.py` (needs the app image and a throwaway `DATABASE_URL`). Frontend: `static/push-sw.js` (push-only service worker, no fetch/caching; must keep being served from `/` as JavaScript), `src/dana/lib/push.ts`, `src/dana/lib/apis/push.ts`, `src/dana/lib/pushFormat.ts`, `src/dana/components/PushSync.svelte`, `src/dana/components/chat/Settings/DanaPushSettings.svelte`. Hook lines: `src/routes/+layout.svelte` (two imports; `unregisterServiceWorkers` filters out the push worker, because unregistering it deletes every phone's subscription; `<PushSync />` next to `<PWAInstallPrompt />`) and `src/lib/components/chat/Settings/Notifications.svelte` (import + `<DanaPushSettings />` at the end). After an upstream merge, check that no new code unregisters all service workers.
- Approval cards and Tasks (assistant proposals). New, self-contained frontend: `src/dana/components/chat/ProposalCard.svelte` (the approval card for the `propose_actions` builtin tool; tick items, approve or reject, follows `dana:proposal:changed` on the `events` socket so another device's approval shows up), `src/dana/components/tasks/{TasksPage,TaskRow}.svelte` with the route `src/routes/(app)/tasks/+page.svelte` (thin wrapper; refreshes on `dana:tasks:changed`), `src/dana/components/icons/TasksIcon.svelte`, `src/dana/lib/apis/dana.ts` (`/api/v1/dana`), `src/dana/lib/{proposalFormat,tasksFormat,inboxLabels,danaEvents}.ts` (pure helpers; tests next to them) and strings in `src/dana/i18n`. Backend: `routers/dana.py`, `utils/dana_actions.py`, `models/dana.py` (see the backend notes). Hook lines, all marked `dana-hook`: `common/ToolCallDisplay.svelte` (2 imports, `danaProposalId`, `<ProposalCard>` after the collapsible block; only for a finished `propose_actions` call whose result is not an error, otherwise upstream's display stays), `chat/Messages/structuredOutput.ts` and `chat/Messages/Markdown/MarkdownTokens.svelte` (import + the `propose_actions` call is never folded into a collapsed tool-call group, or the approval card would be hidden; MarkdownTokens is the legacy path, structuredOutput the current one), `layout/InboxPanel.svelte` (label key and placeholders come from `danaInboxKey`/`danaInboxParams`), `layout/InboxHost.svelte` (a `dana_proposal` item opens its chat at `/c/{id}`), `apis/notifications/inbox.ts` (`...DANA_INBOX_LABELS` in `inboxLabels`, the extra `data` fields), `workspace/Models/BuiltinTools.svelte` (a `dana` category, off unless a model turns it on; `OPT_IN_TOOLS` generalises upstream's `visualizations` special case and must match the backend's `is_builtin_tool_enabled('dana', False)`), `utils/ui-visibility.ts` (`model_editor.tools.dana`, so the admin visibility list and `$visibleControls` know the control). Override edits (no manifest change, nothing copied): `layout/Sidebar.svelte` and `layout/Sidebar/UserMenu.svelte` gained a Tasks entry (pinned by default via `DEFAULT_PINNED_ITEMS`; `/tasks` is not a page tab, so it navigates with `goto`), `dana/components/ui/Icon.svelte` gained `calendar`, `tasks`, `alert`. Hotspots: the tool call's `attributes.name` and `result` in `ToolCallDisplay`, the grouping code in `structuredOutput.ts`/`MarkdownTokens`, the `data` shape of inbox items, the `builtinTools` default rules in `BuiltinTools.svelte`. Tests: `src/dana/lib/{proposalFormat,tasksFormat,inboxLabels}.test.ts`.
- Assistant proposals and Tasks, backend. New, self-contained: `models/dana.py` + migration `9c4d1e7f3a28` (`dana_task`, with a unique `(user_id, origin_key)` so a retried approval never creates a task twice; `dana_proposal`, whose items each keep their own status, so a retry re-runs only failed items, and an atomic `claim` so two devices approving at once apply once), `utils/dana_actions.py` (checks every proposed item before anything is stored, applies only approved items, free-slot search over expanded repeats, inbox items and socket events), `routers/dana.py` (`/api/v1/dana`, owner-only; another user's id is a 404). Builtin tools in `tools/builtin.py` (appended at the end): `list_my_tasks`, `update_my_task`, `find_free_slots`, `propose_actions`. Touch points, all marked "Dana": `main.py` (import + `include_router`), `utils/tools.py` `get_builtin_tools` (imports; a `dana` category, off by default; when a model turns it on, the direct calendar writers are withheld so calendar writes only go through approval), `models/notifications.py` (`dana.approval_needed`, `dana.actions_done` in `DATA_TYPES`), `utils/inbox.py` (`dana_proposal` in `source_models`, `validate_source` and `visible_clause`, restricted to the proposal's owner). Dana acts for one person: unlike the generic calendar tools, there is no admin bypass on event ids. Hotspots: `get_builtin_tools` category gates, `insert_notifications`/`visible_clause` shape, `CalendarEvents.get_events_by_range` and `expand_recurring_event`. Tests: `backend/tests/test_dana_actions.py` (needs the app image and a throwaway `DATABASE_URL`).
- Do not statically alias or change Telegram, scheduling, automation or gateway code for presentation work; none of the above touches them (the automation browser-tab and phone-reminder patches above are functional, not presentation).

When a patch changes upstream behavior, document the new baseline in this file and preserve a focused commit per concern where practical.

## Required regression checks

Run `pytest backend/tests/test_chatgpt_share.py backend/tests/test_search_text.py`, `npm run check`, `npm run test:frontend`, `npx eslint . --no-fix`, and `npm run build`. Smoke-test Persian and English at mobile and desktop widths in light, dark, and OLED modes: authentication, chat/composer, mixed-language Markdown/code, sidebar, settings, workspace/admin, dialogs/menus, Drive attachment, and PWA installation.

After deployment, verify through TLS that `/manifest.json`, `/static/web-app-manifest-512x512.png`, and `/.well-known/assetlinks.json` return the expected Ashpazi assets. Do not statically alias Open WebUI-owned manifest or icon routes from the private deployment directory.

For Generative UI also run `npx vitest run src/lib/genui`, the backend genui tests in the app image (`docs/generative-ui/operations.md#testing`) and the Playwright suite in `tests/genui-e2e` (desktop and mobile).
