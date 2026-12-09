"""Who is acting in this request: the person's agent, a regular Chat model, or the person themselves.

Bound once per model call, right after `chat_completion` builds its metadata, and inherited by the chat
task, its tool calls and anything they start. The server settles it from the model it resolved for the
call, never from a field a client sends, so a form naming `model_id='dana'` gains nothing:

- `agent`: the call runs on the 'dana' engine: a Dana conversation, a delegation, or one of the agent's
  own workflow runs. Only this actor may create or manage the agent's workflows.
- `chat`: any other model.
- unset (owner): no model is involved: the person's own pages and API calls.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional

AGENT, CHAT, OWNER = 'agent', 'chat', 'owner'
DANA_MODEL_ID = 'dana'

_actor: ContextVar[str] = ContextVar('dana_actor', default=OWNER)


def actor() -> str:
    return _actor.get()


@contextmanager
def acting_as(value: str):
    token = _actor.set(value)
    try:
        yield
    finally:
        _actor.reset(token)


def actor_for(metadata: Optional[dict]) -> str:
    metadata = metadata or {}
    model = metadata.get('model')
    model_id = metadata.get('model_id') or (model.get('id') if isinstance(model, dict) else None)
    return AGENT if model_id == DANA_MODEL_ID else CHAT


async def bind(metadata: Optional[dict], form_data: Optional[dict] = None) -> str:
    """Bind the actor and the memory scope of this model call; never raises (an error binds CHAT)."""
    from open_webui.utils import dana_memory

    try:
        value = actor_for(metadata)
    except Exception:  # pragma: no cover - defensive
        value = CHAT
    _actor.set(value)
    await dana_memory.bind(metadata, form_data)
    return value
