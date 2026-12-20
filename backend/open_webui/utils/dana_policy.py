"""What a person lets their agent do with each connected app, enforced on the server.

A capability is one tool of a connected app (an MCP integration), or the agent's web search. Each has a mode:

- allow: the agent may do it on its own;
- ask: it becomes an approval card (`integration_call` proposal) and nothing happens until the person approves;
- never: the tool is not offered to the model and is refused again if an older approval card still waits.

Defaults (no row saved): a tool the app marks read-only (`readOnlyHint`) is allowed; every other tool, including
one the app does not describe at all, asks first. Only the person chooses to loosen that, per tool, and
unattended workflow runs never run a change without approval whatever is saved here. Only the
person's own rows are read (by user id), and a policy that cannot be read removes the integrations for that
call instead of guessing.

Scopes: `read` and `change` (every read-only / every other tool of an app), `tool:<name>` (one tool, wins over
the class), and for the 'builtin' app `web_search`.
"""

from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger(__name__)

ALLOW, ASK, NEVER = 'allow', 'ask', 'never'
READ, CHANGE = 'read', 'change'
BUILTIN = 'builtin'
WEB_SEARCH = 'web_search'
WEB_TOOLS = ('search_web', 'fetch_url')
TOOL_PREFIX = 'tool:'
MAX_TOOL_NAME = 200

DEFAULTS = {READ: ALLOW, CHANGE: ASK}


class PolicyError(ValueError):
    pass


def validate(server_id: str, scope: str, mode: Optional[str]) -> None:
    """Refuse a policy the server would not enforce as written (mode None clears the row)."""
    if not isinstance(server_id, str) or not server_id or len(server_id) > 200:
        raise PolicyError('unknown app')
    if server_id == BUILTIN:
        if scope != WEB_SEARCH:
            raise PolicyError('unknown capability')
        modes = (ALLOW, NEVER)
    elif scope == READ:
        modes = (ALLOW, ASK, NEVER)
    elif scope == CHANGE:
        # Never a blanket yes for changes: allowing one is a choice about that one tool.
        modes = (ASK, NEVER)
    elif scope.startswith(TOOL_PREFIX) and 0 < len(scope) - len(TOOL_PREFIX) <= MAX_TOOL_NAME:
        modes = (ALLOW, ASK, NEVER)
    else:
        raise PolicyError('unknown capability')
    if mode is not None and mode not in modes:
        raise PolicyError(f'"{mode}" is not available for {scope}')


def classify(client, raw: str) -> str:
    """read only when the app says so (readOnlyHint true); everything else, unmarked tools included, is a change."""
    from open_webui.utils import dana_workflows

    return READ if dana_workflows._read_only(client, raw) else CHANGE


def default_mode(kind: str) -> str:
    return DEFAULTS[kind]


def resolve(rows: dict, server_id: str, raw: str, kind: str, unattended: bool = False) -> str:
    """The mode of one tool: its own row, else its class's, else the default. An unattended run never gets
    allow for a change (it asks), and a saved row for the wrong class is ignored."""
    mode = rows.get((server_id, TOOL_PREFIX + raw)) or rows.get((server_id, kind)) or DEFAULTS[kind]
    if kind == CHANGE and mode == ALLOW and unattended:
        return ASK
    return mode


def web_mode(rows: dict) -> str:
    return rows.get((BUILTIN, WEB_SEARCH)) or ALLOW


async def load(user_id: str) -> dict:
    """{(server_id, scope): mode} for this person only. Raises when it cannot be read."""
    from open_webui.models.dana_policy import DanaIntegrationPolicies

    return {(row.server_id, row.scope): row.mode for row in await DanaIntegrationPolicies.list(user_id)}


async def refuse_if_never(user_id: str, server_id: str, raw: str, client) -> None:
    """Right before an approved call is made: a capability the person has since turned off is not run, even
    though its card was approved earlier. Cannot read the policy: nothing is sent."""
    from open_webui.utils.dana_actions import ProposalError

    try:
        rows = await load(user_id)
    except Exception:
        log.exception('Dana policy: could not read the permissions before an approved call')
        raise ProposalError('your permissions could not be checked; nothing was sent')
    definitions = getattr(client, 'tool_definitions', None) or {}
    kind = classify(client, raw) if raw in definitions else CHANGE
    if resolve(rows, server_id, raw, kind) == NEVER:
        raise ProposalError('you turned this action off in Assistant settings; nothing was sent')


async def guard_tools(user, tools_dict: dict, metadata: dict) -> None:
    """Apply the person's permissions to the tools of an agent conversation. Chat is never passed here."""
    from open_webui.utils import dana_workflows as wf

    try:
        rows = await load(user.id)
        connections = {c['info']['id']: c for c in await wf._integrations()}
        label = await _label(user)
    except Exception:
        log.exception('Dana policy: could not read the permissions; integrations are left out of this call')
        for name in [n for n, t in tools_dict.items() if t.get('type') == 'mcp']:
            tools_dict.pop(name)
        return
    for name, tool in list(tools_dict.items()):
        if tool.get('type') == 'builtin' and name in WEB_TOOLS and web_mode(rows) == NEVER:
            tools_dict.pop(name)
            continue
        if tool.get('type') != 'mcp':
            continue
        server_id = wf._mcp_server_of(name, list(connections))
        client = tool.get('client')
        raw = wf._mcp_tool_name(client, name, server_id) if server_id else None
        if server_id is None or raw is None:
            tools_dict.pop(name)  # cannot tell what it is or where it goes: not offered
            continue
        mode = resolve(rows, server_id, raw, classify(client, raw))
        if mode == NEVER:
            tools_dict.pop(name)
        elif mode == ASK:
            tools_dict[name] = {
                **tool,
                'callable': wf._awaiting_approval(user, '', label, server_id, connections[server_id], raw, metadata),
            }


async def _label(user) -> str:
    from open_webui.models.dana import DanaAgents

    agent = await DanaAgents.get(user.id)
    return (agent.name if agent and agent.name else None) or 'Dana'


async def guard_agent_chat(user, tools_dict: dict, metadata: dict) -> None:
    """Hook for a call that is not a workflow run: only the agent's own conversations are touched."""
    from open_webui.utils import dana_context

    if dana_context.actor() != dana_context.AGENT:
        return
    await guard_tools(user, tools_dict, metadata)


# Which apps the agent gets in a conversation


def _oauth_kind(connection: dict) -> bool:
    return connection.get('auth_type') in ('oauth_2.1', 'oauth_2.1_static', 'oauth_2.1_cimd')


async def is_connected(user, connection: dict) -> bool:
    """The person can use this app right now: it needs no sign-in, or they have signed in to it."""
    if not _oauth_kind(connection):
        return True
    try:
        from open_webui.main import app

        server_id = (connection.get('info') or {}).get('id') or ''
        parts = server_id.split(':')
        server_id = parts[-1] if len(parts) > 1 else server_id
        return await app.state.oauth_client_manager.get_oauth_token(user.id, f'mcp:{server_id}') is not None
    except Exception:
        return False


async def available(user) -> tuple[list[dict], list[dict]]:
    """(connected, not connected) apps this person may use, each as the connection dict."""
    from open_webui.utils import dana_workflows as wf

    connected, missing = [], []
    for connection in await wf._integrations():
        if not await wf._integration_allowed(user, connection):
            continue
        (connected if await is_connected(user, connection) else missing).append(connection)
    return connected, missing


INTEGRATIONS_MARK = '<dana-integrations>'


def prompt_block(connected: list[str], missing: list[str]) -> str:
    lines = [INTEGRATIONS_MARK, 'Apps you can use for this person, chosen by you when a request needs them:']
    lines.append('- Connected: ' + (', '.join(connected) if connected else 'none'))
    if missing:
        lines.append('- Not connected yet: ' + ', '.join(missing))
        lines.append(
            'If a request needs an app that is not connected, say which one and that they can connect it in '
            'Assistant settings, under Connections and permissions. Do not pretend you used it.'
        )
    lines.append(
        'Some actions wait for the person\'s approval or are turned off by them; when a tool says so, tell them '
        'plainly and never work around it. If they ask you not to use something for this question (for example '
        'the internet, or to use only one app), follow that for this reply.'
    )
    lines.append('</dana-integrations>')
    return '\n'.join(lines)


async def prepare_chat(metadata: dict, form_data: dict) -> None:
    """Called by dana_context.bind for the agent's conversations (not runs): the apps the person may use and has
    connected are offered to the model, whatever the browser selected. Failing here offers none."""
    from open_webui.utils import dana_workflows as wf
    from open_webui.utils.misc import add_or_update_system_message

    user = await wf._user(metadata.get('user_id'))
    try:
        rows = await load(user.id)
        connected, missing = await available(user)
    except Exception:
        log.exception('Dana policy: could not prepare the apps for this conversation')
        for holder in (metadata, form_data):
            if isinstance(holder, dict):
                holder['tool_ids'] = []
                holder['features'] = {**(holder.get('features') or {}), WEB_SEARCH: False}
        return
    tool_ids = [f"server:mcp:{c['info']['id']}" for c in connected]
    for holder in (metadata, form_data):
        if not isinstance(holder, dict):
            continue
        holder['tool_ids'] = list(tool_ids)
        if web_mode(rows) == NEVER:
            holder['features'] = {**(holder.get('features') or {}), WEB_SEARCH: False}
    messages = (form_data or {}).get('messages')
    if isinstance(messages, list) and not any(
        INTEGRATIONS_MARK in str(m.get('content')) for m in messages if m.get('role') == 'system'
    ):
        form_data['messages'] = add_or_update_system_message(
            prompt_block([wf._integration_name(c) for c in connected], [wf._integration_name(c) for c in missing]),
            messages,
            append=True,
        )
