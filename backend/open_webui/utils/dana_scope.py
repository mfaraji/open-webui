"""Who an automation belongs to: Chat or the person's agent.

Chat automations are the ones people make on the Automations page or from a regular chat. Agent
workflows belong to the agent: they run on the 'dana' engine (with the person's own agent settings),
are made from a Dana conversation or the agent tab, and are listed only there. Both run on the same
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


def on_create(form):
    """Settle the scope of a new automation: the one asked for, else agent when it runs on Dana.

    An agent workflow always runs on the agent, whatever model the form named."""
    requested = (form.meta or {}).get(SCOPE_KEY)
    scope = requested if requested in SCOPES else (AGENT if form.data.model_id == DANA_MODEL_ID else CHAT)
    form.meta = _with_scope(form.meta, scope)
    if scope == AGENT:
        form.data.model_id = DANA_MODEL_ID
    return form


def on_update(row, meta: Optional[dict]) -> None:
    """An edit never moves an automation between Chat and the agent: keep the stored scope."""
    scope = scope_of(row.meta)
    row.meta = _with_scope(meta, scope)
    if scope == AGENT and isinstance(row.data, dict) and row.data.get('model_id') != DANA_MODEL_ID:
        row.data = {**row.data, 'model_id': DANA_MODEL_ID}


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


def tool_scope(metadata: Optional[dict]) -> str:
    """Chat tools manage the automations of the place they are called from: Dana's conversations manage
    the agent's workflows, every other chat manages Chat automations."""
    metadata = metadata or {}
    model = metadata.get('model')
    model_id = metadata.get('model_id') or (model.get('id') if isinstance(model, dict) else None)
    return AGENT if model_id == DANA_MODEL_ID else CHAT


def tool_refusal(automation, metadata: Optional[dict]) -> Optional[str]:
    """An error for a tool asked to touch an automation of the other scope, else None."""
    if scope_of(automation.meta) == tool_scope(metadata):
        return None
    if tool_scope(metadata) == AGENT:
        return 'That is a Chat automation; manage it from the Automations page or a regular chat.'
    return "That is one of the agent's workflows; manage it from the agent's conversation or its Workflows page."
