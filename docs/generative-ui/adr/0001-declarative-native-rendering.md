# ADR 0001: Declarative JSON rendered by native Svelte components

**Status:** accepted

## Context

Open WebUI already shows model-written HTML and JS: Artifacts, and Rich UI embeds in sandboxed
srcdoc iframes. That code is arbitrary and needs iframe isolation. It cannot reach the app
theme, RTL handling or accessibility helpers. It also costs several MB per iframe, plus a height
postMessage.

## Decision

The model emits a declarative, versioned JSON spec, never code. The browser validates it against
a closed component catalog and renders it with native Svelte components inside the message DOM.

## Consequences

- No code execution and no iframe; the theme, RTL and accessibility behaviour come for free.
- The UI's expressiveness is limited to the catalog. New needs mean new catalog entries
  (additive, ADR 0008).
- Artifacts and Rich UI stay available for the cases that need arbitrary HTML.
