# Generative UI security and threat model

## Assets and trust boundaries

**Assets:**

- the user's session (bearer token in `localStorage.token`, cookies);
- chat and tool data;
- the user's intent: what gets sent to the model and which tools run;
- the integrity of the Open WebUI interface;
- the user's IP and privacy;
- the server's CPU and memory.

**Untrusted inputs, all treated as attacker-controlled:**

- the model's output, which may be steered by prompt injection from tool results, web pages,
  files, MCP servers or other users' shared content;
- MCP and tool output that is bound into views;
- specs stored in chats, including shared and imported chats;
- the policy payload as parsed by the client. It is re-normalised (`protocol/policy.ts`) and can
  only lower the protocol limits.

**Boundaries:**

- model text → JSON parser → validator → Svelte components;
- view → host, only through `runtime.ts` → `adapter/openwebui.ts`;
- browser → `/api/v1/genui/*`, under Open WebUI's auth dependencies.

## Threats and mitigations

| # | Threat (STRIDE) | Mitigation | Enforced in | Covered by |
|---|---|---|---|---|
| 1 | Script execution: injected HTML, JS, event handlers or CSS (E/T) | Specs are data. There is no `eval`, `Function` or template engine. Calculations use `$expr`, a closed arithmetic language with its own parser (threat 15). Text goes through Svelte interpolation and there is no `{@html}` in genui components. Unknown props (`style`, `class`, `onclick`) are dropped. `markdown`, `code` and `diagram` reuse the chat's own sanitised Markdown pipeline. | `protocol/validate.ts`, `protocol/bindings.ts` (`interpolate` only substitutes `{{key}}`), `components/**` | e2e "never executes markup or scripts from model output", "rejects unsafe URLs, ignores style props…"; pytest `test_unknown_component_degrades_to_children_or_text` |
| 2 | Malicious URLs: `javascript:`, `data:` SVG, credentials, plain http (E/I) | `url` accepts only https without credentials (`safeHttpsUrl`). `image` also accepts base64 png, jpeg, gif or webp, never SVG. URLs are not bindable, so tool data cannot supply them. | `validate.ts`, `validator.py` | Vitest "only allows https URLs and safe data images"; pytest `test_urls_https_only`; e2e "rejects unsafe URLs…" |
| 3 | Data exfiltration or tracking through remote resources (I) | Image policy: off, allowlist or https. Images load with `referrerpolicy="no-referrer"` and lazily. Links require a click; in `confirm` mode a dialog shows the full URL for hosts outside the allowlist, and links open with `noopener,noreferrer`. Specs can never make fetch or XHR requests. | `runtime.ts` (`openLink`, `imageAllowed`), `ImageBlock.svelte`, `LinkBlock.svelte` | Vitest "apply the image policy", "confirm external links…", "block non-allowlisted links…"; e2e "blocks images when the administrator disables them", "asks before opening external links and shows the full URL" |
| 4 | Prompt-injected actions: a deceptive button sends a harmful instruction or triggers a tool (S/E) | Views cannot call tools. Prompt actions only **fill the composer** by default. Sending requires admin mode `fill_or_send` **and** a confirm dialog showing the exact text, not the label. A model-declared `confirm` covers sensitive steps. Anything sent goes through the normal chat, so the user's model and tool permissions and Open WebUI's tool-approval flow still apply. | `runtime.ts` `run()`, `adapter/openwebui.ts` (`input:prompt` vs `input:prompt:submit`) | Vitest "fill the composer by default and never send", "send only after confirming the exact text…", "do nothing when the user declines", "honour a confirm prompt on non-prompt actions"; e2e "a deceptive button label cannot send a message", "send-capable buttons confirm…" |
| 5 | Prototype pollution (T) | The parser rebuilds every object and rejects `__proto__`, `constructor` and `prototype`. JSON pointers refuse those tokens and read only own properties. | `parse.ts`, `bindings.ts`, `validator.py` | Vitest "rejects invalid JSON, oversized input and prototype keys", "resolves JSON pointers safely"; pytest `test_forbidden_keys_rejected_on_parse`; e2e "rejects prototype keys" |
| 6 | Denial of service: huge or deep specs, many points, render loops (D) | Byte, node, depth, row, point, list, string, action and state limits; admins can only lower them. A block is parsed once, when its fence closes, and is memoised on the text and policy. Validation is linear. Charts load lazily. There is no autoplay or timers. | `parse.ts`, `validate.ts`, `GenUIFence.svelte`, `GenUIBlock.svelte` | Vitest "enforces node, depth and size limits"; pytest `test_depth_and_node_limits`, `test_parse_limits_and_invalid_json` |
| 7 | Spoofing the Open WebUI interface, such as fake dialogs or login forms (S) | Views render inside a bordered `section.genui-root` (`position: relative; isolation: isolate`). No component uses fixed or absolute overlays. There is no password, file or hidden input type. Confirmations use Open WebUI's own dialog. | `genui.css`, `components/**`, catalog | e2e "rejects unsafe URLs, ignores style props…" (no `position: fixed` descendants) |
| 8 | Bound tool data used as an injection vector (T) | Every binding result is sanitised again against the target prop through a validator instance that rejects further bindings. Invalid values render as `—`. | `bindings.ts` `resolveProp` → `validate.ts` `sanitizeBound` | Vitest "resolves state, data and tool bindings and re-sanitises the result"; e2e "binds data from tool results…" |
| 9 | Nested views or recursion through Markdown (T/D) | `MarkdownBlock` strips genui fences. `CodeBlock` shows `lang: genui` as JSON. In document mode, `MarkdownTokens` dispatches only outside `markdown.document`. | `fence.ts` `stripGenUIFences`, `content/*.svelte` | Vitest "strips genui blocks from text"; e2e "does not render UI nested inside Markdown" |
| 10 | Stored content in shared or read-only chats acting for the viewer (E) | `interactive` is false unless the message allows embeds and is not a compact preview. Without the context (notes, previews) views are read-only, and prompt and link actions are disabled; local state still works. | `ContentRenderer.svelte` context, `runtime.ts` `canRun` | Vitest "are unavailable in read-only views"; e2e "read-only views disable chat actions but keep local controls" |
| 11 | Token or secret access (I) | Renderer components never read `localStorage`, cookies or the network. Only `adapter/openwebui.ts` (policy fetch) and `adapter/api.ts` (admin panel) send the existing bearer token, to same-origin `/api/v1/genui`. | `adapter/*` | Code review; no spec field reaches the adapter's fetch calls |
| 12 | Unauthorised configuration changes or policy reads (E/I) | `GET /config` requires a verified user and returns no secrets. `GET`/`POST /settings` and `GET /instructions` are admin-only (`get_admin_user`). Settings are validated by pydantic; enums are closed and limits are clamped. | `genui/router.py`, `genui/settings.py` | pytest `test_settings_normalisation_and_policy` |
| 13 | Tampering with the managed filter function (T) | `installer.ensure_filter` rewrites the shim whenever its content differs. The function only imports `open_webui.genui.hooks`. Editing functions already requires the admin or function permission. | `genui/installer.py` | — |
| 14 | Hook failures breaking chat (D) | `inlet` and `outlet` catch every exception and return the body unchanged. The presentation call is bounded by `asyncio.wait_for(timeout)`. | `genui/hooks.py` | pytest `test_outlet_noop_by_default`, `test_inlet_disabled_and_delegate` |
| 15 | Calculations as a code-execution or DoS vector (E/D) | `$expr` is parsed by a hand-written recursive-descent parser over a closed grammar: numbers, booleans, state keys, arithmetic, comparison, logic, ternary and a fixed function table. No strings, member access, indexing, assignment, loops or lambdas, so no route to globals or prototypes (constants and state are read with own-property checks). Bounds: 500 characters, 200 nodes, lists ≤2,000, results finite or `null`. Parsing is cached; evaluation is pure. | `protocol/expr.ts`, `genui/expr.py` | Vitest `expr.test.ts` (shared vectors incl. `alert('x')`, `a.b`, `constructor`, `__proto__`; bounds; "only reads own state keys"); pytest `test_expr_*` |
| 16 | Tool requests used to escalate (E/S) | A `tool` action only composes a chat message (`text` + `[tool: name {args}]`). It fills the composer by default; sending needs `fill_or_send` and a dialog showing the exact text. The model then decides whether to call the tool, only tools enabled for the chat are callable, and Open WebUI's tool-approval mode applies. Tool names and arguments are validated (pattern, ≤4 KB, depth ≤3); invalid arguments drop the action. Admins can disable tool requests. | `runtime.ts` `sendOrFill`, `validate.ts` `args`, `genui/prompt.py` | Vitest "tool requests …"; e2e "a tool request only fills the composer…" |
| 17 | A questionnaire sending on the user's behalf (S/E) | `questions` sends without a dialog because the message is built only from the user's own answers: `- label: answer` lines, where answers are typed text or the labels of options the user picked. The model's labels are part of that message and visible in the form before the tap. It never sends from read-only views, and is off when the admin disables forms or prompt actions. One send at a time; the result comes back from `Chat.svelte` (`input:prompt:result`), and a reply still being written is refused instead of queued. | `runtime.ts` `sendAnswers`, `adapter/openwebui.ts` `sendMessage`, `Chat.svelte` (dana-hook) | Vitest "sending answers"; e2e `troubleshooting.e2e.ts` |

## Residual risks

- **Deceptive labels are mitigated, not eliminated.** A view can still label a button
  misleadingly. The prepared text is visible in the composer, and in send mode in the dialog,
  but a user who does not read it can still send it. Keep `prompt` at `fill` where this matters.
- **Questionnaire labels are model text.** A model could word a question so the user's answer
  reads like an instruction in the sent message. The message only ever contains what the form
  showed, so this is no stronger than the user typing the same words.
- **Remote images reveal the user's IP to the image host when allowed.** The default `https`
  matches Open WebUI's existing Markdown image behaviour. Use `allowlist` or `off` for stricter
  privacy.
- **A tool request is a suggestion the model may act on.** The `[tool: …]` line asks the model to
  call a tool; it cannot call tools the chat does not have, and approvals still apply, but a
  user who sends a request without reading it is asking the model to run that tool.
- **Bound or written data can be wrong or misleading.** The validator checks shape, not truth;
  the instructions require real data and labelled estimates.
- **The presentation model, when enabled, receives the user question and the answer text**
  (truncated to 2,000 and 6,000 characters). Pick a model whose data handling is acceptable;
  it is off by default.
- **Remote content is pulled in when a `diagram` or `markdown` node renders.** These use Open
  WebUI's existing mermaid, vega and Markdown renderers, so they share those components'
  security posture: the vega loader is blocked, mermaid uses its sanitising mode, and Markdown
  HTML is sanitised by DOMPurify.
- **Settings are cached for 10 seconds per worker.** A tightened policy can take up to 10 seconds
  to reach other workers, and already-open browser tabs keep the policy they loaded until the
  next page load.
