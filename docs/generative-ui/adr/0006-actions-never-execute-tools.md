# ADR 0006: Views never execute tools; prompts fill the composer by default

**Status:** accepted; amended by [ADR 0011](0011-server-backed-interactions.md), which adds a `tool`
action that composes a chat message and therefore keeps this ADR's guarantees.

## Context

Views are written by a model that may have read prompt-injected content. Direct tool calls from
the UI would bypass the conversation, the model's reasoning and Open WebUI's tool-approval flow.

## Decision

- Only five registered action types exist: prompt, setState, reset, link and copy.
- `prompt` fills the composer (`input:prompt`).
- Sending (`input:prompt:submit`) needs admin mode `fill_or_send` **and** a confirmation dialog
  that shows the exact text.
- A model-declared `confirm` adds a dialog before any action.
- Read-only views disable prompt and link actions.

## Consequences

- Every tool use still happens through a user-sent message, under the user's permissions and the
  existing approvals.
- On mobile this costs one extra tap (Send) compared with chips that submit directly.
