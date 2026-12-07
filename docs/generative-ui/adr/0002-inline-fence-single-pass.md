# ADR 0002: Inline ```genui fence written in the primary model's single pass

**Status:** accepted

## Context

A `render_ui` tool would cost an extra model round, because every native tool call re-invokes
the model (`middleware.py:5868`). A second "presentation" call would double latency and cost.

## Decision

The primary model writes ` ```genui ` blocks as part of its normal streamed answer, mixed with
Markdown.

## Consequences

- No extra LLM calls and no extra latency beyond the spec's output tokens.
- It works with any provider behind LiteLLM, and does not depend on tool-calling support.
- Weaker models may emit invalid JSON. This is handled by degradation and fallbacks, and
  optionally by the presentation model (ADR 0009).
- `recover_tool_calls` (`utils/tool_calling.py`) only matches `<tool_call>`/`<function=>`
  wrappers, so JSON inside a fence is never mistaken for a tool call.
