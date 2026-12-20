"""Who an automation belongs to: Chat or the person's agent.

Chat automations are the ones people make on the Automations page or from a regular chat. Agent
workflows belong to the agent: they run on the 'dana' engine (with the person's own agent settings),
are made only by the agent itself (see utils/dana_context.py), and are listed only in the agent's pages. Both run on the same
scheduler and tables; the scope is stored as `meta.dana_scope`, and a row without it is a Chat
automation, which is what every automation made before this existed stays.
"""

from typing import Optional

SCOPE_KEY = 'dana_scope'
CHAT, AGENT = 'chat', 'agent'
SCOPES = (CHAT, AGENT)
DANA_MODEL_ID = 'dana'


def scope_of(meta: Optional[dict]) -> str:
    return AGENT if (meta or {}).get(SCOPE_KEY) == AGENT else CHAT


def _with_scope(meta: Optional[dict], scope: str) -> dict:
    return {**(meta or {}), SCOPE_KEY: scope}


AGENT_ONLY_MESSAGE = "Agent workflows are created by talking to your assistant"


def asks_for_agent(form) -> bool:
    return (form.meta or {}).get(SCOPE_KEY) == AGENT or form.data.action.model_id == DANA_MODEL_ID


def on_create(form):
    """Settle the scope of a new automation from who is acting, never from the form.

    Only the agent itself (a tool call in its conversation, or one of its own runs) makes agent workflows,
    and they always run on the agent. Anyone else makes a Chat automation, and a form that asks for the
    agent's scope or engine is refused."""
    from open_webui.utils.dana_context import AGENT as AGENT_ACTOR, actor

    if actor() == AGENT_ACTOR:
        form.meta = _with_scope(form.meta, AGENT)
        form.data.action.model_id = DANA_MODEL_ID
        return form
    if asks_for_agent(form):
        raise ValueError(AGENT_ONLY_MESSAGE)
    form.meta = _with_scope(form.meta, CHAT)
    return form


def check_create(form) -> None:
    """For the generic create route: refuse a form that asks to be an agent workflow."""
    from fastapi import HTTPException
    from open_webui.utils.dana_context import AGENT as AGENT_ACTOR, actor

    if actor() != AGENT_ACTOR and asks_for_agent(form):
        raise HTTPException(status_code=400, detail=AGENT_ONLY_MESSAGE)


def refuse_agent(automation) -> None:
    """The generic automation routes manage Chat automations only: an agent workflow looks missing there."""
    from fastapi import HTTPException

    if automation is not None and scope_of(automation.meta) == AGENT:
        raise HTTPException(status_code=404, detail='Not found')


def on_update(row, meta: Optional[dict]) -> None:
    """An edit never moves an automation between Chat and the agent: keep the stored scope."""
    scope = scope_of(row.meta)
    row.meta = _with_scope(meta, scope)
    action = row.data.get('action') if isinstance(row.data, dict) else None
    if scope == AGENT and isinstance(action, dict) and action.get('model_id') != DANA_MODEL_ID:
        row.data = {**row.data, 'action': {**action, 'model_id': DANA_MODEL_ID}}


def filter_scope(stmt, scope: Optional[str]):
    """Only the automations of one scope; None or 'all' keeps every one."""
    if scope not in SCOPES:
        return stmt
    from open_webui.models.automations import Automation
    from sqlalchemy import or_

    stored = Automation.meta[SCOPE_KEY].as_string()
    if scope == AGENT:
        return stmt.where(stored == AGENT)
    return stmt.where(or_(Automation.meta.is_(None), stored.is_(None), stored != AGENT))


def tool_scope(metadata: Optional[dict] = None) -> str:
    """Chat tools manage the automations of whoever is acting: the agent's workflows when the agent calls
    them, Chat automations otherwise. Settled by the server for this call, not by what the tool is told."""
    from open_webui.utils.dana_context import AGENT as AGENT_ACTOR, actor

    return AGENT if actor() == AGENT_ACTOR else CHAT


def tool_refusal(automation, metadata: Optional[dict]) -> Optional[str]:
    """An error for a tool asked to touch an automation of the other scope, else None."""
    if scope_of(automation.meta) == tool_scope(metadata):
        return None
    if tool_scope(metadata) == AGENT:
        return 'That is a Chat automation; manage it from the Automations page or a regular chat.'
    return "That is one of the agent's workflows; manage it from the agent's conversation or its Workflows page."
