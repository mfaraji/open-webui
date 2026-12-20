"""Assistant: the apps the agent can use and what it may do with each.

Mounted at /api/v1/dana/connections. Every route reads and writes only the signed-in user's own rows. The
modes saved here are enforced by the server (utils/dana_policy.py), not only shown.
"""

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from open_webui.models.dana_policy import DanaIntegrationPolicies
from open_webui.models.users import UserModel
from open_webui.utils import dana_policy
from open_webui.utils import dana_workflows as wf
from open_webui.utils.auth import get_verified_user
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)
router = APIRouter()

LIST_TIMEOUT = 8  # seconds per app


class PolicyForm(BaseModel):
    scope: str = Field(..., min_length=1, max_length=240)
    mode: Optional[str] = Field(default=None, max_length=10)  # null: back to the default


async def _tools_of(request: Request, user: UserModel, server_id: str, rows: dict) -> Optional[list[dict]]:
    """The app's own tools as it lists them right now, or None when it cannot be reached."""
    from open_webui.utils.tools import connect_mcp_server

    try:
        connected = await asyncio.wait_for(connect_mcp_server(request, server_id, user, {'__metadata__': {}}), LIST_TIMEOUT)
    except Exception:
        log.debug('Dana connections: could not list %s', server_id, exc_info=True)
        return None
    if connected is None:
        return None
    client, specs = connected
    try:
        out = []
        for spec in specs:
            raw = spec['name']
            kind = dana_policy.classify(client, raw)
            row = rows.get((server_id, dana_policy.TOOL_PREFIX + raw))
            out.append(
                {
                    'name': raw,
                    'description': (spec.get('description') or '')[:300],
                    'kind': kind,
                    # An app that does not say a tool is read-only is treated as changing things.
                    'marked': kind == dana_policy.READ,
                    'mode': dana_policy.resolve(rows, server_id, raw, kind),
                    'custom': row is not None,
                }
            )
        return sorted(out, key=lambda t: (t['kind'], t['name']))
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


@router.get('')
async def list_connections(request: Request, user: UserModel = Depends(get_verified_user)):
    rows = await dana_policy.load(user.id)
    connected, missing = await dana_policy.available(user)
    apps = []
    for connection in connected + missing:
        info = connection['info']
        is_connected = connection in connected
        apps.append(
            {
                'id': info['id'],
                'name': wf._integration_name(connection),
                'description': (info.get('description') or '')[:300],
                'connected': is_connected,
                'auth_type': connection.get('auth_type') or 'none',
                'read': rows.get((info['id'], dana_policy.READ)) or dana_policy.DEFAULTS[dana_policy.READ],
                'change': rows.get((info['id'], dana_policy.CHANGE)) or dana_policy.DEFAULTS[dana_policy.CHANGE],
                'tools': await _tools_of(request, user, info['id'], rows) if is_connected else None,
            }
        )
    return {'apps': apps, 'web_search': dana_policy.web_mode(rows)}


@router.put('/{server_id}/policy')
async def set_policy(server_id: str, form: PolicyForm, user: UserModel = Depends(get_verified_user)):
    try:
        dana_policy.validate(server_id, form.scope, form.mode)
    except dana_policy.PolicyError as e:
        raise HTTPException(422, str(e))
    if server_id != dana_policy.BUILTIN:
        connections = [c for c in await wf._integrations() if c['info']['id'] == server_id]
        # The same 404 for an app that does not exist and one this person may not use.
        if not connections or not await wf._integration_allowed(user, connections[0]):
            raise HTTPException(404, 'Not found')
    if form.mode is None:
        await DanaIntegrationPolicies.clear(user.id, server_id, form.scope)
    else:
        try:
            await DanaIntegrationPolicies.put(user.id, server_id, form.scope, form.mode)
        except ValueError as e:
            raise HTTPException(400, str(e))
    return {'ok': True}
