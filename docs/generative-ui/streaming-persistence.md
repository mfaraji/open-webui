# Streaming and persistence

## Streaming

1. The model streams prose and a ` ```genui ` fence as ordinary text. The backend does nothing
   special with it.
2. `Markdown.svelte` re-lexes the message at most once per animation frame. As soon as the
   opening line ` ```genui ` arrives, marked emits a `code` token with `lang: genui`, and
   `MarkdownTokens.svelte` renders `GenUIFence` (eager, about 1 KB) instead of `CodeBlock`.
3. `GenUIFence` shows a fixed-height placeholder (`role="status"`, "Preparing view…") until the
   block is complete. A block is complete once the closing fence appears in `token.raw`
   (`fence.ts` `isFenceClosed`) or the message is `done`. **Raw protocol JSON is never shown.**
4. On completion, the renderer chunk (`GenUIBlock.svelte` and its components) is imported lazily,
   once per page. The block's text is parsed and validated once, memoised on the text and policy
   (`GenUIBlock.svelte`). The policy is fetched once per page (`adapter/openwebui.ts`
   `loadPolicy`), with a skeleton shown until it arrives.
5. Tokens are keyed by index, so later re-lexes as more prose streams keep the component mounted.
   Its text is unchanged, so nothing is parsed again. Inside the view, `Node.svelte` recomputes
   only the props of nodes reading local state when that state changes.
6. Prose before the block is visible immediately; the instructions ask for a lead sentence.
   Progressive rendering of a partially streamed block is deliberately not implemented.

The browser test "shows a placeholder, never raw JSON, while a block streams" samples the DOM
throughout a simulated stream.

## Persistence and reload

- **The spec is part of the assistant text.** It is stored in the `message` output item and in
  `content`, in both the `chat_message` table and the `chat.chat` JSON. There is no new table or
  migration; existing persistence, export and sharing carry it.
- **Data for `$tool` bindings is the message's own `function_call_output` items.** These are
  already persisted in `message.output`. `ContentRenderer` exposes them through the
  `genui-message` context, and `refs.ts` parses them once per output array (WeakMap cache).
- **On reload the same pipeline renders the view again.** Local UI state (selected tab, inputs)
  starts from the spec's initial `state`.
- **Existing conversations are unaffected:** they contain no `genui` fences. If Generative UI is
  later disabled by the admin, stored views render as their text projection rather than raw JSON.

## Replay to the model

- **History compaction.** The managed filter's `inlet` (`genui/hooks.py` `compact_messages`)
  replaces every genui block in earlier assistant turns with a one-line summary:
  `[Interactive view shown to the user: <projection ≤600 chars>]`, or `[Interactive view]` if the
  block is invalid. The model keeps the facts while the replay cost of each view stays at about
  150 tokens or less. Tool results remain in the history as before.
- **Background tasks.** Titles, tags and follow-ups use a copy of the content with genui fences
  stripped (`middleware.py`, `background_tasks_handler`).

## Copy and text views

- The view's "View as text" and "Copy as text" controls use the deterministic projection
  (`protocol/projection.ts`): Markdown lines, tables and series values.
- The message-level Copy button replaces each block with the same projection
  (`src/lib/genui/text.ts`, loaded on demand) and text-to-speech reads only the prose around views.
- Beyond `maxBlocksPerMessage` (default 8) interactive views in one message, further blocks are
  shown as their text projection.

## Presentation model (optional) and outlet persistence

When enabled, the filter's `outlet` either repairs an invalid block or, in delegate mode,
appends a new block. Open WebUI renders `output` items in preference to `content`, so the hook
changes both together:

- `replace_in_message` edits the `output_text` part.
- `append_to_message` appends a new `message` output item.

`outlet_filter_handler` (`middleware.py`) persists the changed message and emits `chat:outlet`
to the open tab. The view then renders through the normal path.
