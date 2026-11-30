# Operations

## Infrastructure overhead

| Resource | Cost |
|---|---|
| Services and processes | None added. The router, settings and filter run inside the existing Open WebUI process. |
| Server CPU per request | When the filter is on: one settings read (cached 10 s per process), plus a regex pass over the replayed assistant messages to compact earlier views (well under 1 ms for typical chats). The instruction text is cached per settings hash (`lru_cache(16)`). |
| Server memory | Negligible: the catalog (15 KB JSON) and up to 16 cached instruction strings of about 6 KB each. |
| Storage | One config row (`genui.settings`), one function row (`generative_ui`), and view specs inside assistant messages (typically 1–6 KB each). |
| Browser: initial bundle | About 1 KB (`GenUIFence.svelte` + `fence.ts`) is added to the chat chunk. |
| Browser: lazy chunk | Measured with a production `vite build` (v0.13.3 base): the renderer chunk is **72 KB minified / 24.7 KB gzipped** plus 4.8 KB CSS (1.4 KB gzipped), loaded on the first view only. Chart.js is an existing dependency, loaded lazily only for charts. To re-measure: `npm run build`, then find the chunk importing `GenUIBlock` CSS under `build/_app/immutable/chunks`. |
| Browser: per view | Native DOM with no iframe: roughly 1 MB or less per typical view, versus 5–15 MB for an iframe embed. |
| Latency | No extra round trips. The only added time is generating the spec's output tokens. The optional presentation model adds one call per affected response. |

### Tokens

- **Instructions:** measured with `build_instructions` in the app image (o200k tokenizer).

  | Configuration | Characters | Tokens |
  |---|---|---|
  | All 33 components (default) | 7,670 | 1,955 |
  | 7 components (card, grid, metric, chart, table, text, button) | 6,212 | 1,561 |

  The text grew from about 1,450 tokens when the presentation principles, data-fidelity rules
  and interaction guidance (calculations, tool requests) were added. The real per-request
  overhead measured against a no-instructions baseline is in [compatibility.md](compatibility.md).
  They are appended at the end of the system prompt and are identical across turns, so provider
  prompt caching applies where available. Disabling components or actions shrinks them.
- **Output:** a view typically costs 150–1,500 tokens. `$tool` and `$data` bindings avoid
  re-emitting large tool arrays.
- **History:** each earlier view is replayed as a summary of at most about 150 tokens instead of
  its full JSON.

## Configuration reference (Admin Settings → Generative UI)

| Setting | Default | Effect |
|---|---|---|
| `enabled` | true | Off: no instructions are injected and stored views render as text. Saving while off deactivates the filter function. |
| `mode` | `auto` | `auto`: the model decides. `on_request`: views only when the user asks for one. |
| `default_models` | [] | Models whose `filterIds` and `defaultFilterIds` include `generative_ui`, so it is on by default with a composer toggle. Only models with an existing record can be updated. |
| `components` | null (all) | The allowed component list. It affects both the instructions and the renderer; disallowed components degrade. |
| `limits` | protocol ceilings | Any of maxBytes, maxNodes, maxDepth, maxRows, maxPoints, etc. Can only be lowered. |
| `actions.prompt` | `fill` | `off` \| `fill` (composer only) \| `fill_or_send` (send after confirmation) |
| `actions.link` | `confirm` | `off` \| `allowlist` \| `confirm` (ask for hosts outside the allowlist) \| `allow` |
| `actions.forms` / `actions.copy` | true / true | Enable forms and clipboard copy |
| `resources.images` | `https` | `off` \| `allowlist` \| `https` |
| `resources.domains` | [] | The allowlist for links and images; subdomains are included |
| `compact_history` | true | Replace earlier views with summaries in the replayed history |
| `app_servers` | from `MCP_APP_TRUSTED_SERVERS` | MCP connection IDs whose apps already show UI; the model will not duplicate them |
| `presentation.enabled` | false | Enable the secondary presentation model |
| `presentation.model_id` / `mode` / `delegate_models` / `timeout` | '' / `repair` / [] / 20 s | `repair`: one call to fix an invalid block. `delegate`: one call to add a view for the listed models, which then receive no instructions. |

Endpoints (prefix `/api/v1/genui`):

- `GET /config`: any user; the renderer policy.
- `GET /settings` and `POST /settings`: admin; returns `{settings, status}`.
- `GET /instructions`: admin; returns `{text, approx_tokens}`.

## Runbook

1. Deploy the image that contains this branch: `scripts/build-and-run-openwebui-source.sh` in the
   deployment repo.
2. Enable the feature. Use Admin Settings → Generative UI: turn it on, select the default models,
   then save. Or run `python3 scripts/configure-generative-ui.py` (use `--dry-run` first).
3. Verify:
   - The panel reports "filter is installed and active" and lists the attached models.
   - In a new chat with an attached model, the composer integrations menu shows Generative UI
     switched on.
   - "Give me a dashboard of today's weather in Tehran" (with a weather tool) renders a card with
     metrics and a chart inline.
   - Reloading shows the same view.
   - On a follow-up, the request body sent to LiteLLM shows the earlier view as
     `[Interactive view shown to the user: …]`.
4. Disable or roll back. Untick the feature and save: the filter is deactivated and stored views
   render as text. A full rollback of the code also works because specs are plain Markdown fences:
   without the renderer they show as JSON code blocks.

## Testing

| Suite | Command |
|---|---|
| Unit (protocol, runtime, registry) | `npx vitest run src/lib/genui` |
| Backend (validator, projection, prompt, hooks, settings) | `docker run --rm --entrypoint sh -e WEBUI_SECRET_KEY=test -e DATA_DIR=/tmp/data -v $PWD/backend/open_webui:/app/backend/open_webui:ro -v $PWD/backend/tests:/app/backend/tests:ro -w /app/backend ashpazi/open-webui:source -c "mkdir -p /tmp/data; pip install -q pytest; python -m pytest -q tests/test_genui.py"` |
| Browser end-to-end (desktop and mobile, Playwright) | `npx vite dev --host 127.0.0.1 --port 5180`, then `docker build -t genui-e2e tests/genui-e2e && docker run --rm --network host -v "$PWD/tests/genui-e2e:/e2e/specs:ro" genui-e2e --config specs/playwright.config.ts` (see `tests/genui-e2e/README.md`) |
| Types | `npx svelte-check --threshold error`. The repo has existing errors; filter the output to `src/lib/genui`, which should report none. |

The browser tests drive the dev-only `/genui-playground` route. It renders fixture messages
(`src/lib/genui/__tests__/fixtures/*.md`) through the real chat Markdown pipeline, optionally
with simulated streaming, and mocks `/api/config` and `/api/v1/genui/config`.

## Known gaps

- Message Copy converts views to their text projection and TTS skips them (patched in
  `ResponseMessage.svelte`). Surfaces that read raw message text elsewhere (chat export, the
  API, other clients) still contain the JSON block; the lead sentence keeps them readable.
- `svelte:boundary` is isolated in `components/Boundary.svelte` because the repo's eslint Svelte
  parser (0.43) cannot parse it; that one file reports a parse error under `npx eslint .`.
- `@playwright/test` lives only in the runner image, so `tests/genui-e2e/*.e2e.ts` carry
  `// @ts-nocheck` to keep the app's `svelte-check` free of missing-module noise.
- The calendar grid is Gregorian; month and weekday names are localised.
- UI strings use Open WebUI i18n keys (`en-US` and `fa-IR` entries in `src/lib/i18n/locales`); any
  key that is missing falls back to English.
- Model defaults are applied only to models that have a record.
