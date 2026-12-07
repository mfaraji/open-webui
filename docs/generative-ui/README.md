# Generative UI

Generative UI lets the chat model answer with interactive views (dashboards, charts, tables,
forms, calendars) built from a fixed set of safe, themed components. The model writes a
declarative JSON spec in a fenced ` ```genui ` block during its normal reply. The browser
validates the spec and renders it with native Svelte components. No model-written HTML or
JavaScript runs, MCP servers stay unchanged, and no extra LLM call is made by default.

| Document | Contents |
|---|---|
| [protocol-v1.md](protocol-v1.md) | The UI contract: envelope, components, bindings, actions, limits, versioning |
| [security.md](security.md) | Threat model, mitigations, residual risks |
| [streaming-persistence.md](streaming-persistence.md) | Streaming, storage, reload, history replay |
| [operations.md](operations.md) | Overhead, configuration reference, runbook, tests |
| [model-instructions.md](model-instructions.md) | The generated model instructions: structure, principles, settings, size |
| [evaluation.md](evaluation.md) | Evaluation scenarios, metrics, how to run, regression tests |
| [compatibility.md](compatibility.md) | Latest cross-model evaluation results |
| [adr/](adr/) | Architecture decision records 0001–0012 |

## Enabling and operating

1. Go to **Admin Settings → Generative UI**. The tab is in the Tools group, and the admin sidebar
   links to it at `/admin/settings/genui`.
2. Turn **Enable Generative UI** on, select the models for which it is **on by default**, then
   save. Saving does three things:
   - stores the settings under the config key `genui.settings`;
   - installs or refreshes the managed filter function `generative_ui`;
   - adds that filter to `meta.filterIds` and `meta.defaultFilterIds` of the selected models.
3. Users see a **Generative UI** toggle in the composer's integrations menu. It is on by default
   for those models and can be switched off per chat.
4. To set this up from the command line, the deployment repo has
   `scripts/configure-generative-ui.py` (`--dry-run`, `--status`). It enables the feature for the
   assistant presets and their Gemini base models.

A base model is only updated if it already has a model record. If it doesn't, save it once in
**Admin → Models**, then save the Generative UI settings again; the panel reports skipped models.

## Current architecture assessment (Open WebUI v0.13.3 + Ashpazi fork)

Line numbers refer to this tree before the Generative UI patches; the patched files shift by a
few lines.

| Area | How it works today |
|---|---|
| Rendering chain | `Chat.svelte` → `Messages.svelte` → `Message.svelte` → `ResponseMessage.svelte:925` (`ContentRenderer`). `ContentRenderer` renders `StructuredOutputRenderer`, one `<Markdown>` per `message` output item, when `output` exists, otherwise `<Markdown>`. Then `Markdown.svelte` → `Markdown/MarkdownTokens.svelte` → leaf components. |
| Markdown | `marked` is used as a lexer only (`Markdown.svelte:87`); tokens are rendered by Svelte components and never by `{@html}`. Extensions (katex, details, citation, footnote, colonFence, mention, strikethrough) are registered once in `Markdown.svelte:16-30`. Every fenced block goes to `CodeBlock.svelte`, which special-cases mermaid and vega/vega-lite (`render()` :386). |
| Streaming | The backend emits `response:completion` deltas and `chat:completion` snapshots; the handler is `Chat.svelte:3664`. The whole message is re-lexed at most once per animation frame (`Markdown.svelte:104`). The token loop is keyed by index (`MarkdownTokens.svelte:211`), so block components stay mounted while text streams. A closed fence is detected from the token's raw text (`CodeBlock.svelte:391`). |
| Backend stream | `process_chat_payload` (`middleware.py:2018`) prepares the request; `streaming_chat_response_handler` (:4287) streams it. The reply is a list of Responses-style output items (`message`, `reasoning`, `function_call`, `function_call_output` with `embeds`). In-progress state is kept in Redis; the database is written once at the end (:6537). |
| Native tools | `while tool_calls:` (`middleware.py:5868`). Each tool round is another model call. `process_tool_result` (:712) handles `MCPAppResult`, Rich UI `HTMLResponse` and MCP content lists. MCP `structuredContent` becomes a JSON text block (`utils/mcp/client.py:224`). |
| MCP Apps | SEP-1865 host. Backend: `utils/mcp/apps.py`, `routers/tools.py:280` (`/mcp/app/rpc`). Frontend: `MCPApp.svelte`, a sandboxed iframe (:236) with an AppBridge. The fork's trusted-server auto-approve uses `MCP_APP_TRUSTED_SERVERS`. |
| Artifacts | `getCodeBlockContents` (`utils/index.ts:2382`) collects only html, css, js and svg fences. It renders them in a sandboxed srcdoc iframe with CSP (`Artifacts.svelte:245`). |
| Rich UI | `FullHeightIframe.svelte` uses srcdoc, `IFRAME_CSP` and a height postMessage (:157). Tool embeds go through `ToolCallDisplay.svelte:190`. |
| Filters / pipes / actions | Filter `inlet` runs after history has been converted into model messages (`process_messages_with_output` :2197, then inlet :2337). The other hooks are `stream` (per chunk), `outlet` (inline after the reply, persisted, :3899) and `request` (per model call). Filters with `toggle` only run when selected in the composer; defaults come from `meta.defaultFilterIds` (`Chat.svelte:1184`). |
| Persistence / replay | Messages are stored both in the `chat.chat` JSON and in the `chat_message` table (`models/chat_messages.py:161`). Message text is replayed verbatim each turn. Tool outputs replay only `input_text`/`input_image`; embeds are dropped (`utils/misc.py:452`). |
| Chat actions from the page | A same-origin `window.postMessage({type:'input:prompt'})` fills the composer; `input:prompt:submit` sends **without** confirmation (`Chat.svelte:1850`). |
| Theme / responsive | Dark mode is the `.dark` class on `<html>` with `data-theme` (`utils/theme.ts`). Ashpazi tokens `--ashpazi-*` live in `app.css`. RTL helpers are in `utils/bidi.ts` and `i18n/locale.ts`. |

## Approaches evaluated

| Approach | Verdict |
|---|---|
| A. Extensions only: an outlet filter compiles the spec to HTML and emits an `embeds` iframe | Rejected as the primary path. It needs one iframe per view, renders nothing until the reply finishes, can only place the view under the message (never inline), and requires theme/RTL injection and a height postMessage. |
| B. Minimal core frontend patch: dispatch the `genui` fence to native components | **Chosen.** The core changes are a few lines; everything else is new files. |
| C. Dedicated rendering package | **B is structured as C.** `src/lib/genui` imports app code only in `adapter/` and `admin/`, so it can be extracted into a workspace package later. |

## Gap analysis

### First brief

| # | Requirement | Before | Gap | How it is met now |
|---|---|---|---|---|
| 1 | Text, JSON, MCP results, ordinary replies | Only server-provided UI (MCP Apps, Rich UI), plus vega and mermaid fences | No host-side UI for plain tool output | The model composes a view from any input; `$tool` binds JSON tool results directly (`protocol/refs.ts`) |
| 2 | The LLM decides | No guidance | — | Instructions with explicit when/when-not criteria, plus an `auto`/`on_request` mode (`genui/prompt.py`) |
| 3 | Declarative, versioned, no JS | Artifacts and Rich UI are arbitrary HTML/JS in iframes | No safe format | genui v1: a JSON catalog with `v` (`catalog_v1.json`) |
| 4 | Mixed Markdown and UI | Embeds render below the message | Inline placement | The fence is dispatched inline in `MarkdownTokens.svelte` |
| 5 | Validation | None for artifacts | — | `protocol/validate.ts` and its Python mirror `genui/validator.py` |
| 6 | Graceful fallback | Raw-text fallback for mermaid/vega only | — | Per-node degradation, an error card with details, a text projection and a "view as text" toggle |
| 7 | Preserve MCP Apps and Artifacts | — | Avoid collisions | Separate fence language; artifact detection ignores `genui`; the prompt lists app servers whose UI must not be duplicated |
| 8 | No MCP server changes | — | — | All work happens in the model and the host |
| 9 | No extra LLM calls | — | — | The block is written in the primary model's single pass; the presentation model is off by default |
| 10 | Low CPU, memory, latency and tokens | — | — | No iframes, a lazy chunk, history compaction and `$tool`/`$data` bindings (see operations.md) |

### Second brief

| Requirement | How it is met |
|---|---|
| Component library | 33 components across layout, data, content and interaction (`components/registry.ts`). They reuse Chart.js and Open WebUI's Markdown, CodeBlock, mermaid, vega and ConfirmDialog. |
| Protocol: types, props, children, state, bindings, events, registered actions, a11y, responsive | protocol-v1.md |
| No domain components | The catalog is generic; examples compose primitives |
| Model instructions | `genui/prompt.py`, generated from the catalog and settings |
| Optional presentation model, off by default | `genui/hooks.py` outlet, in `repair` or `delegate` mode, at most one call |
| Streaming: no raw syntax, render when complete, few rerenders, persistence | streaming-persistence.md |
| Security | security.md |
| Compatibility: desktop and mobile, themes, old chats, providers, MCP, MCP Apps, Artifacts | Container queries, theme variables, plain-text storage, provider-agnostic fences, separate paths for apps and artifacts |
| Admin configuration | Admin Settings → Generative UI: enable; components; complexity limits; auto vs on-request; presentation model; interaction permissions; image and link policy with a domain allowlist; MCP app servers; default models |
| Tests | Unit (Vitest, pytest), integration (filter hooks, router import in the image), schema/validation, security and browser end-to-end tests (Playwright) |
| Low-maintenance packaging | Small core touch points (listed below); everything else is in new directories |

### Third brief: model intelligence and evaluation

| Requirement | How it is met |
|---|---|
| Presentation principles | "When to use a view" and "Data fidelity" sections of the generated instructions (model-instructions.md maps each principle to its text) |
| Domain-independent behaviour | No topic routing; guidance is by data shape. Plain-text and JSON tool results are both covered; `$tool` binds JSON without copying |
| Local interactions (conversion, sorting, filtering, calculations) | `$expr` bounded calculations (ADR 0010), sortable and searchable tables, tabs/segmented + `when` |
| Server-backed interactions (refresh, more detail, approved MCP tools) | `tool` action composing a chat message, so the existing tool permissions and approval mode apply (ADR 0011) |
| Never bypass permissions or confirmations | Tool requests fill the composer by default; sending needs `fill_or_send` and a confirmation of the exact text; admins can disable tool requests |
| Evaluation fixtures for the 10 scenarios, multiple providers | `tests/genui-eval/scenarios` (14 incl. four text-only controls); runs against Gemini and OpenAI models through LiteLLM |
| Metrics | Validity, rendering (validator and browser), fact recall and grounding, appropriateness, interaction reliability (static and browser), tokens and latency vs baseline, heap and DOM, axe, mobile layout, per-model matrix (evaluation.md) |
| Automated regression tests and reference conversations | `tests/genui-eval/references` + `test_references.py`, `eval.e2e.ts` over the references, shared `$expr` vectors |

## Architecture

```mermaid
flowchart TD
  U[User message] --> MW[Open WebUI middleware<br/>process_chat_payload]
  MW -->|inlet| F[generative_ui filter<br/>genui/hooks.py]
  F -->|append instructions,<br/>compact old genui blocks| L[LiteLLM → any provider]
  L -->|stream: prose + genui fence| S[streaming handler<br/>Redis, then chat_message]
  S --> MT[MarkdownTokens.svelte<br/>lang = genui?]
  MT --> GF[GenUIFence.svelte<br/>placeholder until fence closes]
  GF -->|lazy import| GB[GenUIBlock.svelte<br/>parse → validate → runtime]
  GB --> N[Node.svelte<br/>when / bindings / props]
  N --> R[registry.ts → 33 components]
  GB -.->|policy| P[/GET /api/v1/genui/config/]
  R -->|actions| A[runtime.ts → postMessage input:prompt<br/>confirm dialog / link policy]
  Admin[Admin panel<br/>admin/GenUISettings.svelte] -->|POST /api/v1/genui/settings| RT[genui/router.py]
  RT --> CFG[(Config 'genui.settings')]
  RT --> INST[installer.py → function 'generative_ui'<br/>+ model filterIds/defaultFilterIds]
  CFG --> F
  CFG --> P
```

ASCII fallback:

```
user ─► middleware ─inlet─► generative_ui filter (instructions + history compaction)
         ─► LiteLLM ─► provider ─stream─► Redis → chat_message (text incl. ```genui)
browser: Markdown lexer → MarkdownTokens ─genui─► GenUIFence (placeholder)
         ─closed─► GenUIBlock (lazy): parse → validate(policy) → runtime → Node → registry
         actions: fill composer | confirm+send (if allowed) | copy | link (policy) | local state
admin:   GenUISettings.svelte ─► /api/v1/genui/settings ─► Config + filter install + model defaults
```

## Repository structure

```
backend/open_webui/genui/          catalog_v1.json (shared contract), catalog.py, validator.py,
                                   projection.py, expr.py, settings.py, prompt.py, hooks.py
                                   (filter), installer.py, router.py
backend/tests/test_genui.py, genui_expr_cases.json (shared $expr vectors)
src/lib/genui/                     self-contained renderer
  fence.ts  GenUIFence.svelte      eager, tiny: fence detection and placeholder
  protocol/                        catalog.ts, types.ts, parse.ts, validate.ts, bindings.ts,
                                   expr.ts, refs.ts, projection.ts, format.ts, policy.ts
  runtime.ts                       state, actions, link/image policy, host interface
  genui.css                        scoped theme variables, container queries
  components/                      GenUIBlock, Node, registry, layout/ data/ content/ input/
  adapter/                         Open WebUI binding (host, policy fetch, admin API)
  admin/GenUISettings.svelte       admin panel
  __tests__/                       Vitest + fixtures (*.json, *.md)
src/routes/genui-playground/       dev-only harness (404 in builds)
tests/genui-e2e/                   Playwright runner (own package.json + Dockerfile), eval.e2e.ts
tests/genui-eval/                  evaluation scenarios, scorer, runner, report, references
docs/generative-ui/                these documents
```

## Maintenance on upstream upgrades

Every edit to an upstream file:

| File | Change | Purpose |
|---|---|---|
| `src/lib/components/chat/Messages/Markdown/MarkdownTokens.svelte` | +2 imports (~L49); +3 lines before the `code` branch (~L226) | Dispatch ` ```genui ` to `GenUIFence` |
| `src/lib/components/chat/Messages/ContentRenderer.svelte` | Import `setContext` (L19); +11 lines after the props (~L109) | Provide `genui-message` context (`output`, `interactive`) |
| `src/lib/components/chat/Messages/ResponseMessage.svelte` | +1 import; +4 lines in `copyToClipboard`; 1 changed line in `speak` | Copy turns views into text (lazy `genui/text.ts`); TTS reads prose only |
| `src/lib/i18n/locales/{en-US,fa-IR}/translation.json` | +80 keys each, inserted in sorted position | Persian strings for the renderer and admin panel |
| `src/lib/components/chat/SettingsModal.svelte` | +1 import, +1 group entry, +6-line tab entry, +2-line render branch | Admin tab |
| `src/routes/(app)/admin/+layout.svelte` | +1 sidebar item | Admin sidebar link |
| `src/lib/components/admin/Settings/AdminTabIcon.svelte` | +2 lines | Tab icon |
| `vite.config.ts` | +2 lines `server.fs.allow` | Dev server may serve the shared catalog from `backend/` |
| `backend/open_webui/main.py` | +4 lines (~L962) | Mount `/api/v1/genui` |
| `backend/open_webui/utils/middleware.py` | +2 lines in `background_tasks_handler` (~L3694) | Strip genui fences before generating titles, tags and follow-ups |

Conflict guidance:

- Accept upstream's version, then reapply the hunk above.
- The dispatch depends on marked `code` tokens keeping `lang`, `text` and `raw`, and on `done`
  being available in `MarkdownTokens`.
- The context depends on `ContentRenderer` still receiving `output`, `allowEmbeds` and
  `compactPreview`.
- If upstream ever renders markdown through HTML instead of tokens, the dispatch must move.
- The filter relies on these plugin APIs; recheck them after upgrades:
  - `Functions.insert_new_function` / `update_function_by_id`
  - `load_function_module_by_id`
  - `meta.filterIds` / `meta.defaultFilterIds`
  - `add_or_update_system_message`
  - `outlet_filter_handler` persistence
- Run the regression checks in [operations.md](operations.md#testing).
