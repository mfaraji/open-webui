# Generative UI model instructions

The instruction layer teaches any chat model when a view helps and how to build one, without
the MCP servers knowing anything about UI. It is generated, not hand-maintained:
`backend/open_webui/genui/prompt.py` builds it from the shared catalog and the admin settings,
and the managed filter appends it to the system prompt of enabled models (inlet). It is
domain-independent: there is no routing by topic or tool name; the model reasons about the
shape of the data it has.

Print the current text with `python -m open_webui.genui.prompt` (inside the app image), or see
it in **Admin → Settings → Generative UI → Instructions preview**, which reflects the saved
settings.

## Structure

| Section | Purpose | Presentation principles it carries |
|---|---|---|
| Opening | What a genui block is; automatic vs on-request mode | — |
| When to use a view | Default to text; data shapes that justify each component | Prefer plain text for simple questions · charts for trends and quantitative comparisons · cards for concise summaries · tables for structured comparisons · forms for several inputs · controls for exploration and calculations · avoid decorative or redundant components · do not duplicate information |
| Data fidelity | Only real data; plain-text and JSON tool results; provenance | Never fabricate missing data · preserve sources, timestamps and uncertainty · interpret plain-text and structured tool responses |
| Interactions | Local (`$expr`, tabs, sortable/searchable tables) vs server-backed (`tool`, `prompt`) | Local interactions without model calls · server-backed interactions through the existing authorisation layer · never bypass permissions or confirmations |
| Format | Envelope, node grammar, enums, bindings, limits | Schema constraints |
| Components | One line per enabled category, generated from the catalog | Available components and props |
| Actions | Enabled action types with their effect under the current policy | Registered actions only |
| App servers | MCP servers whose tools render their own MCP App | Do not duplicate MCP Apps |
| Example | One compact weather view with provenance and a follow-up action | How to compose views |

## How settings change the text

- **Mode** `on_request`: views only when the user asks for one.
- **Components**: disabled components disappear from the component list and from the "when to
  use" guidance (no advice to use charts if charts are off).
- **Forms** off: `form` is removed and the "several inputs" guidance with it.
- **Prompt** policy: `off` removes prompt and tool actions and the example's button;
  `fill_or_send` documents `send:true`.
- **Tool requests** off: the server-backed guidance falls back to prompt actions.
- **Links / copy** off: those actions are removed.
- **Limits**: the stated limits are the effective (admin-tightened) ones.
- **App servers**: listed so the model does not build a view for their results.

The built text is cached per settings hash (16 entries).

## Conventions the model relies on

- **Compact JSON.** Pretty-printed JSON can double the output tokens of a view; the instructions
  ask for compact JSON.
- **Prose first.** One to three sentences before the block carry the takeaway; the view holds
  the detail. This keeps answers useful when views are disabled, copied or read aloud (they are
  converted to text projections).
- **Numeric options for formulas.** `$expr` has no strings, so options a formula depends on use
  numbers (`unit == 1 ? c*9/5+32 : c`).
- **Tool request line.** A user message ending in `[tool: name {json}]` was composed by a view's
  tool action. The model should call that tool with those arguments if available, else say so.
- **History compaction.** Earlier views are replaced in history with
  `[Interactive view shown to the user: …]`, so the model sees what it showed without paying for
  the JSON again.

## Size

With every component enabled the default instructions are about 8.6 k characters, roughly
2,150 tokens (o200k); the news-briefing guidance (`brief`) accounts for about 160 of them. Restricting components shrinks the component list and guidance; the
evaluation measures the real per-request overhead against a baseline without instructions
(see [compatibility.md](compatibility.md)).

## Changing the instructions

1. Edit `prompt.py` (wording) or `catalog_v1.json` (components, props, descriptions).
2. Run `pytest backend/tests/test_genui.py` (budget, settings coverage, example validity) and
   `tests/genui-eval/test_references.py`.
3. Rerun the live evaluation for at least one model per provider and compare against the last
   report before shipping.
