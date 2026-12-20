"""Who is acting in this request: the person's agent, a regular Chat model, or the person themselves.

Bound once per model call, right after `chat_completion` builds its metadata, and inherited by the chat
task, its tool calls and anything they start. The server settles it from what it can verify, never from a
field a client sends, a model id alone, or which tool categories a model has turned on:

- `agent`: the call runs on the 'dana' engine AND in a context the server can tie to the person's agent:
  - a conversation of the agent that this person owns: their main conversation, one made by "Send to
    Dana", or one an agent workflow ran in (`dana_chat_ids_select`); or
  - a run of one of their agent workflows that the server itself claimed (a `running` execution of that
    workflow, owned by this person, in this very chat). Such a call is also a *run*: see `run()`.
- `chat`: any other model. A call on the 'dana' engine outside those contexts (picked by hand in an
  ordinary chat, a temporary chat, an API call naming it) is refused with 403: the engine is not a Chat
  model.
- unset (owner): no model is involved: the person's own pages and API calls.

The same actor decides the memory scope (utils/dana_memory.py), the workflow tools, and whether writes
must go through approval cards (utils/tools.py).
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)

AGENT, CHAT, OWNER = 'agent', 'chat', 'owner'
DANA_MODEL_ID = 'dana'
RUN_SESSION_PREFIX = 'automation:'
AGENT_ONLY_MESSAGE = 'The personal agent only answers in its own conversations'


@dataclass(frozen=True)
class Run:
    """The agent workflow run this call belongs to, as verified against its claimed execution."""

    automation_id: str
    execution_id: str
    user_id: str


_actor: ContextVar[str] = ContextVar('dana_actor', default=OWNER)
_run: ContextVar[Optional[Run]] = ContextVar('dana_run', default=None)


def actor() -> str:
    return _actor.get()


def run() -> Optional[Run]:
    """The verified workflow run of this call, or None (a conversation, or not the agent)."""
    return _run.get() if _actor.get() == AGENT else None


@contextmanager
def acting_as(value: str, as_run: Optional[Run] = None):
    token = _actor.set(value)
    run_token = _run.set(as_run)
    try:
        yield
    finally:
        _run.reset(run_token)
        _actor.reset(token)


def model_id_of(metadata: Optional[dict]) -> Optional[str]:
    metadata = metadata or {}
    model = metadata.get('model')
    return metadata.get('model_id') or (model.get('id') if isinstance(model, dict) else None)


async def is_agent_chat(user_id: Optional[str], chat_id: Optional[str]) -> bool:
    """A saved chat this person owns that is one of their agent's conversations."""
    if not user_id or not chat_id or not isinstance(chat_id, str) or ':' in chat_id:
        return False
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.chats import Chat
    from open_webui.models.dana import dana_chat_ids_select
    from sqlalchemy import select

    async with get_async_db_context() as db:
        found = await db.scalar(
            select(Chat.id).where(
                Chat.id == chat_id,
                Chat.user_id == user_id,
                Chat.id.in_(dana_chat_ids_select(user_id)),
            )
        )
    return found is not None


async def verified_run(user_id: Optional[str], chat_id: Optional[str], session_id: Optional[str]) -> Optional[Run]:
    """The run of this call, only if the server claimed it: a running execution of one of this person's agent
    workflows, in this chat. A client sending session_id='automation:…' gets nothing from it."""
    if not user_id or not chat_id or not isinstance(session_id, str) or not session_id.startswith(RUN_SESSION_PREFIX):
        return None
    automation_id = session_id[len(RUN_SESSION_PREFIX) :]
    from open_webui.models.automations import Automations
    from open_webui.models.dana import DanaWorkflowExecutions
    from open_webui.utils.dana_scope import AGENT as AGENT_SCOPE, scope_of

    automation = await Automations.get_by_id(automation_id)
    if automation is None or automation.user_id != user_id or scope_of(automation.meta) != AGENT_SCOPE:
        return None
    execution = await DanaWorkflowExecutions.get_running(automation_id)
    if execution is None or execution.user_id != user_id or execution.chat_id != chat_id:
        return None
    return Run(automation_id=automation_id, execution_id=execution.id, user_id=user_id)


async def settle(metadata: Optional[dict]) -> tuple[str, Optional[Run]]:
    """(actor, run) for this model call."""
    metadata = metadata or {}
    if model_id_of(metadata) != DANA_MODEL_ID:
        return CHAT, None
    user_id = metadata.get('user_id')
    chat_id = metadata.get('chat_id')
    run_ = await verified_run(user_id, chat_id, metadata.get('session_id'))
    if run_ is not None:
        return AGENT, run_
    if await is_agent_chat(user_id, chat_id):
        return AGENT, None
    return CHAT, None


async def bind(metadata: Optional[dict], form_data: Optional[dict] = None) -> str:
    """Bind the actor (and run) and the memory scope of this model call. Raises 403 only for the 'dana' engine
    outside a verified agent context; anything else that goes wrong binds CHAT."""
    from open_webui.utils import dana_memory

    try:
        value, run_ = await settle(metadata)
    except Exception:
        log.exception('Could not settle who is acting; treating the call as an ordinary chat')
        value, run_ = CHAT, None
    _actor.set(value)
    _run.set(run_)
    if value != AGENT and model_id_of(metadata) == DANA_MODEL_ID:
        # The agent's engine runs only in the agent's own conversations and runs: picking it by hand, or
        # naming it in an API call, is refused rather than quietly run as an ordinary chat.
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail=AGENT_ONLY_MESSAGE)
    await dana_memory.bind(metadata, form_data)
    if value == AGENT and run_ is None:
        # The agent's conversations get every app the person may use and has connected, whatever the browser
        # selected; their permissions are applied where the tools are resolved (dana_policy.guard_agent_chat).
        from open_webui.utils import dana_policy

        try:
            await dana_policy.prepare_chat(metadata, form_data)
        except Exception:
            log.exception('Could not prepare the apps of the agent conversation; it gets none')
            for holder in (metadata, form_data):
                if isinstance(holder, dict):
                    holder['tool_ids'] = []
    if run_ is not None:
        # Fail closed: a run whose tool plan cannot be prepared does not run (with default tools or any).
        from fastapi import HTTPException
        from open_webui.utils import dana_workflows

        try:
            await dana_workflows.prepare_run(run_, metadata, form_data)
        except Exception as e:
            log.exception('Could not prepare the tools of workflow run %s', run_.automation_id)
            raise HTTPException(status_code=409, detail=f'{dana_workflows.RUN_PLAN_ERROR}: {e}')
    return value


def check_engine(form_data: Optional[dict]) -> None:
    """Hook in `generate_chat_completion`: the 'dana' engine runs only where the agent verifiably acts (bound
    by `bind` above, and inherited by everything a call starts, background title or tag tasks included).
    Nothing in the request can claim an exception: no metadata flag (`task` or otherwise) is trusted.
    When the agent acts, the response policy is applied (utils/dana_experience.py)."""
    form_data = form_data or {}
    if form_data.get('model') != DANA_MODEL_ID:
        return
    require_agent()
    from open_webui.utils import dana_experience

    dana_experience.apply_response_policy(form_data)


def require_agent() -> None:
    """403 unless the agent verifiably acts. Also called where any route loads the 'dana' model row
    (`dana_agent.personalize`), so direct provider routes such as /openai/chat/completions are covered."""
    if actor() == AGENT:
        return
    from fastapi import HTTPException

    raise HTTPException(status_code=403, detail=AGENT_ONLY_MESSAGE)


def internal_engine(models: list) -> list:
    """Hook in GET /api/models: the 'dana' engine stays in the list (the agent's own conversations render
    with it) but is hidden and marked internal, so no Chat model selector, @-mention list, default-model
    choice or comparison offers it."""
    for model in models or []:
        if isinstance(model, dict) and model.get('id') == DANA_MODEL_ID:
            info = model.get('info') if isinstance(model.get('info'), dict) else {}
            meta = info.get('meta') if isinstance(info.get('meta'), dict) else {}
            model['info'] = {**info, 'meta': {**meta, 'hidden': True, 'dana_internal': True}}
    return models
