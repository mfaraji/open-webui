"""Who may see a memory: Chat, the person's agent, or nobody in this conversation.

Every memory is `shared` (Chat and the agent both use it) or `agent_only` (only the agent does). The
visibility is stored as `memory.meta.dana_visibility`; a memory without it is shared, which is what
every memory made before this existed stays.

What a request may see is its *scope*, bound once per model call right after `chat_completion`
builds its metadata, and inherited by the chat task, its tool calls and the memory review it starts:

- OWNER: no model is involved (the person's own pages and API calls): every memory.
- AGENT: a call where the person's agent verifiably acts (see utils/dana_context.py): every memory.
- CHAT: any other model call, including the 'dana' engine outside the agent's own conversations: shared
  memories only.
- OFF: a conversation with memory switched off: nothing, and nothing may be written.

The rule is applied where memories are read and written (`models/memories.py`), so recall, the
memory tools, the review and the routes all obey it without knowing about it.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterable, Optional

log = logging.getLogger(__name__)

VISIBILITY_KEY = 'dana_visibility'
SHARED, AGENT_ONLY = 'shared', 'agent_only'
VISIBILITIES = (SHARED, AGENT_ONLY)

OWNER, CHAT, AGENT, OFF = 'owner', 'chat', 'agent', 'off'
DANA_MODEL_ID = 'dana'
MEMORY_OFF_KEY = 'dana_memory_off'

_scope: ContextVar[str] = ContextVar('dana_memory_scope', default=OWNER)


def current() -> str:
    return _scope.get()


@contextmanager
def using(scope: str):
    token = _scope.set(scope)
    try:
        yield
    finally:
        _scope.reset(token)


def visibility_of(memory) -> str:
    meta = memory.get('meta') if isinstance(memory, dict) else getattr(memory, 'meta', None)
    return AGENT_ONLY if (meta or {}).get(VISIBILITY_KEY) == AGENT_ONLY else SHARED


def visible(memory, scope: Optional[str] = None) -> bool:
    scope = scope or current()
    if scope in (OWNER, AGENT):
        return True
    if scope == CHAT:
        return visibility_of(memory) == SHARED
    return False


def filter_rows(rows: Optional[Iterable]):
    """The memories this request may see; None stays None (the table's error value)."""
    if rows is None:
        return None
    scope = current()
    if scope in (OWNER, AGENT):
        return list(rows)
    return [row for row in rows if visible(row, scope)]


def _clean(requested: Optional[str]) -> Optional[str]:
    if requested is None or requested == '':
        return None
    if requested not in VISIBILITIES:
        raise ValueError(f'Unknown memory visibility: {requested}')
    return requested


def on_insert(meta: Optional[dict], requested: Optional[str] = None) -> dict:
    """The meta of a new memory with its visibility settled.

    An explicit choice wins where the scope allows it. Otherwise the agent's own background review
    keeps what it notices to itself, and everything else (the person's explicit "remember this",
    their own pages, Chat) is shared."""
    scope = current()
    requested = _clean(requested if requested is not None else (meta or {}).get(VISIBILITY_KEY))
    if scope == OFF:
        raise ValueError('Memory is switched off for this conversation')
    if scope == CHAT:
        if requested == AGENT_ONLY:
            raise ValueError('Chat can only save shared memories; ask the personal agent to keep one private')
        visibility = SHARED
    elif requested:
        visibility = requested
    elif scope == AGENT and (meta or {}).get('created_by') == 'background_review':
        visibility = AGENT_ONLY
    else:
        visibility = SHARED
    return {**(meta or {}), VISIBILITY_KEY: visibility}


def check_change(memory, requested: Optional[str] = None) -> None:
    """Refuse a change this request may not make: LookupError when it cannot see the memory,
    ValueError when it asks for a visibility it may not give."""
    if memory is None or not visible(memory):
        raise LookupError('Memory not found')
    requested = _clean(requested)
    if requested == AGENT_ONLY and current() == CHAT:
        raise ValueError('Chat can only save shared memories; ask the personal agent to keep one private')


def with_visibility(meta: Optional[dict], visibility: Optional[str]) -> Optional[dict]:
    visibility = _clean(visibility)
    if visibility is None:
        return meta
    return {**(meta or {}), VISIBILITY_KEY: visibility}


async def memory_off(chat_id: Optional[str]) -> bool:
    from open_webui.utils.chat_id import is_saved_chat_id

    if not chat_id or not is_saved_chat_id(chat_id):
        return False
    from open_webui.models.chats import Chats

    row = await Chats.get_chat_metadata_by_id(chat_id)
    return bool(row and (row.meta or {}).get(MEMORY_OFF_KEY))


async def bind(metadata: Optional[dict], form_data: Optional[dict] = None) -> str:
    """Bind the memory scope of this model call; never raises (an error binds CHAT, the narrow one)."""
    scope = CHAT
    try:
        from open_webui.utils import dana_context

        metadata = metadata or {}
        # Settled by dana_context.bind from verified ownership, not from the model id.
        scope = AGENT if dana_context.actor() == dana_context.AGENT else CHAT
        if await memory_off(metadata.get('chat_id')):
            scope = OFF
            for holder in (metadata, form_data):
                if isinstance(holder, dict):
                    features = holder.get('features')
                    holder['features'] = {**(features if isinstance(features, dict) else {}), 'memory': False}
    except Exception as e:  # pragma: no cover - defensive
        log.warning('Could not settle the memory scope: %s', e)
        scope = CHAT
    _scope.set(scope)
    return scope


async def set_memory_off(chat_id: str, user_id: str, off: bool) -> Optional[bool]:
    """Switch memory off (or back on) for one of the person's chats; None when it is not theirs."""
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.chats import Chat

    async with get_async_db_context() as db:
        chat = await db.get(Chat, chat_id)
        if not chat or chat.user_id != user_id:
            return None
        meta = dict(chat.meta or {})
        if off:
            meta[MEMORY_OFF_KEY] = True
        else:
            meta.pop(MEMORY_OFF_KEY, None)
        chat.meta = meta
        await db.commit()
    return bool(off)


def keep_hits(results, allowed_rows, k: Optional[int]):
    """Drop vector hits for memories this request may not see, then keep the best k."""
    if not results or not getattr(results, 'ids', None) or not results.ids:
        return results
    from open_webui.retrieval.vector.main import SearchResult

    allowed = {row.id for row in (allowed_rows or [])}
    limit = max(1, k or 1)
    keep = [idx for idx, memory_id in enumerate(results.ids[0] or []) if memory_id in allowed][:limit]

    def pick(column):
        values = (column or [[]])[0] or []
        return [[values[idx] for idx in keep if idx < len(values)]]

    return SearchResult(
        ids=pick(results.ids),
        documents=pick(getattr(results, 'documents', None)),
        metadatas=pick(getattr(results, 'metadatas', None)),
        distances=pick(getattr(results, 'distances', None)),
    )
