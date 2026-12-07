# ADR 0011: Server-backed interactions go through the chat as tool requests

**Status:** accepted (extends ADR 0006)

## Context

Some interactions need fresh data: refreshing a forecast, loading more rows, fetching detail for
an item, or running another approved MCP tool. Two designs were possible:

1. **Direct execution.** A new endpoint lets the view call a tool and rebind the result.
2. **Through the chat.** The view composes a message asking the assistant to run the tool; the
   normal tool loop executes it.

## Decision

Option 2. A new action type `tool` with `tool`, `args` (templated from state) and `text`
composes a chat message: the request in plain words followed by a machine-readable line
`[tool: <name> <args JSON>]`. The instructions tell the model to call that tool with those
arguments when it has it. The message is filled into the composer by default; with
`fill_or_send`, it is sent after the user confirms the exact text. Admins can turn tool requests
off (`actions.tools`).

## Why not direct execution

- Open WebUI's tool authorisation is spread over the chat request: the tools enabled for that
  chat and model, user and group grants, tool valves, MCP OAuth sessions, and the tool-approval
  mode (`ask`, `full`, `auto`). A second execution path would have to re-implement all of it in
  core code that changes with every upstream release (see `routers/tools.py` `mcp_app_rpc`,
  which needs an HMAC binding and app-visible tools for exactly this reason).
- A view is written by a model that may have read injected content. Routing through the model
  keeps its judgement, the conversation context and the transcript in the loop.
- MCP Apps already provide direct, sandboxed tool calls for servers that ship their own UI.

## Consequences

- No new endpoint, no new authorisation logic, no core patch; permissions cannot be bypassed.
- A refresh costs one model turn (seconds, tokens), unlike local `$expr` interactions, which
  cost nothing. The instructions steer models to local interactions where possible.
- The `[tool: …]` line is visible in the transcript, which is honest about what was asked.
- If upstream later offers a safe direct-call API for chats, a `mode: direct` could be added to
  the action without changing specs.
