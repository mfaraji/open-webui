"""What a person lets their agent do with each connected app: the modes, and that the server enforces them.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import pytest
from fastapi import HTTPException
from open_webui.models.dana import DanaProposals
from open_webui.models.dana_policy import DanaIntegrationPolicies
from open_webui.routers import dana_connections
from open_webui.utils import dana_actions, dana_policy, dana_workflows
from open_webui.utils.dana_context import AGENT, CHAT, Run, acting_as

from test_dana_workflows import fake_request, make_workflow, new_user, run

CONNECTIONS = [
    {'type': 'mcp', 'info': {'id': 'telegram-mcp', 'name': 'Telegram'}, 'config': {'enable': True}},
    {'type': 'mcp', 'info': {'id': 'finance', 'name': 'Finance'}, 'config': {'enable': True}},
]


class FakeClient:
    tool_definitions = {
        'send_message': {'name': 'send_message'},  # no hint: treated as a change
        'get_chats': {'name': 'get_chats', 'annotations': {'readOnlyHint': True}},
        'delete_chat': {'name': 'delete_chat', 'annotations': {'readOnlyHint': False, 'destructiveHint': True}},
        'search': {'name': 'search'},  # a read the app does not mark: asks first like a change
    }


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    async def listed():
        return CONNECTIONS

    async def may_use(user, connection):
        return True

    monkeypatch.setattr(dana_actions, 'emit', nothing)
    monkeypatch.setattr(dana_workflows, '_integrations', listed)
    monkeypatch.setattr(dana_workflows, '_integration_allowed', may_use)


async def original(**kwargs):
    return {'ran': True}


def tools():
    client = FakeClient()
    return {
        'telegram-mcp_get_chats': {'type': 'mcp', 'client': client, 'callable': original},
        'telegram-mcp_send_message': {'type': 'mcp', 'client': client, 'callable': original},
        'telegram-mcp_delete_chat': {'type': 'mcp', 'client': client, 'callable': original},
        'telegram-mcp_search': {'type': 'mcp', 'client': client, 'callable': original},
        'search_web': {'type': 'builtin', 'callable': original},
        'list_my_tasks': {'type': 'builtin', 'callable': original},
    }


# The rules


def test_the_modes_each_scope_accepts():
    v = dana_policy.validate
    v('telegram-mcp', 'read', 'allow'), v('telegram-mcp', 'read', 'ask'), v('telegram-mcp', 'read', 'never')
    v('telegram-mcp', 'change', 'ask'), v('telegram-mcp', 'change', 'never')
    v('telegram-mcp', 'tool:send_message', 'allow')  # one change allowed on purpose
    v('builtin', 'web_search', 'never'), v('telegram-mcp', 'change', None)
    for bad in (
        ('telegram-mcp', 'change', 'allow'),  # never a blanket yes
        ('telegram-mcp', 'tool:', 'allow'),
        ('telegram-mcp', 'tool:x', 'maybe'),
        ('telegram-mcp', 'other', 'never'),
        ('builtin', 'web_search', 'ask'),
        ('builtin', 'read', 'never'),
        ('', 'read', 'never'),
    ):
        with pytest.raises(dana_policy.PolicyError):
            v(*bad)


def test_defaults_and_precedence():
    r = dana_policy.resolve
    assert r({}, 's', 'x', 'read') == 'allow' and r({}, 's', 'x', 'change') == 'ask'
    assert r({('s', 'change'): 'never'}, 's', 'x', 'change') == 'never'
    # One tool wins over its class, in both directions.
    assert r({('s', 'change'): 'never', ('s', 'tool:x'): 'allow'}, 's', 'x', 'change') == 'allow'
    assert r({('s', 'read'): 'never', ('s', 'tool:x'): 'allow'}, 's', 'x', 'read') == 'allow'
    assert r({('s', 'read'): 'never'}, 's', 'y', 'read') == 'never'
    # A row for the other class does not leak.
    assert r({('s', 'read'): 'never'}, 's', 'x', 'change') == 'ask'
    # Nobody is there to approve in an unattended run: an allowed change still asks.
    assert r({('s', 'tool:x'): 'allow'}, 's', 'x', 'change', unattended=True) == 'ask'
    assert r({('s', 'tool:x'): 'never'}, 's', 'x', 'change', unattended=True) == 'never'


# In the agent's conversations


def test_an_agent_conversation_follows_the_saved_modes():
    async def go():
        user = await new_user()
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'tool:delete_chat', 'never')
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'tool:send_message', 'allow')
        await DanaIntegrationPolicies.put(user.id, 'builtin', 'web_search', 'never')
        t = tools()
        with acting_as(AGENT):
            await dana_workflows.guard_run_tools(None, user, t, {'chat_id': None})
        assert 'telegram-mcp_delete_chat' not in t and 'search_web' not in t  # never: not offered
        assert t['telegram-mcp_get_chats']['callable'] is original  # marked read-only: runs
        assert t['telegram-mcp_send_message']['callable'] is original  # allowed on purpose
        assert 'list_my_tasks' in t
        # An unmarked tool asks first, even though it only reads.
        waiting = await t['telegram-mcp_search']['callable'](query='x')
        assert waiting['status'] == 'awaiting_approval'
        proposal = await DanaProposals.get_by_id_and_user(waiting['proposal_id'], user.id)
        assert proposal.items[0]['kind'] == 'integration_call'
        assert proposal.items[0]['apply']['tool'] == 'search'

    run(go())


def test_defaults_ask_for_every_change_and_never_loosen():
    async def go():
        user = await new_user()
        t = tools()
        with acting_as(AGENT):
            await dana_workflows.guard_run_tools(None, user, t, {})
        assert t['telegram-mcp_get_chats']['callable'] is original
        for name in ('telegram-mcp_send_message', 'telegram-mcp_delete_chat', 'telegram-mcp_search'):
            assert t[name]['callable'] is not original
        assert 'search_web' in t

    run(go())


def test_chat_is_never_touched():
    async def go():
        user = await new_user()
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'change', 'never')
        t = tools()
        before = dict(t)
        with acting_as(CHAT):
            await dana_workflows.guard_run_tools(None, user, t, {})
        assert t == before
        await dana_policy.guard_agent_chat(user, t, {})  # no actor bound at all
        assert t == before

    run(go())


def test_one_persons_modes_never_reach_another():
    async def go():
        a, b = await new_user(), await new_user()
        await DanaIntegrationPolicies.put(a.id, 'telegram-mcp', 'read', 'never')
        await DanaIntegrationPolicies.put(a.id, 'builtin', 'web_search', 'never')
        t = tools()
        with acting_as(AGENT):
            await dana_workflows.guard_run_tools(None, b, t, {})
        assert 'telegram-mcp_get_chats' in t and 'search_web' in t
        # B saves their own row for the same app: A's is untouched.
        await dana_connections.set_policy('telegram-mcp', dana_connections.PolicyForm(scope='read', mode='allow'), user=b)
        assert (await dana_policy.load(a.id))[('telegram-mcp', 'read')] == 'never'
        assert (await dana_policy.load(b.id))[('telegram-mcp', 'read')] == 'allow'

    run(go())


def test_an_unreadable_policy_leaves_integrations_out_not_open(monkeypatch):
    async def go():
        user = await new_user()

        async def broken(user_id):
            raise RuntimeError('database is down')

        monkeypatch.setattr(dana_policy, 'load', broken)
        t = tools()
        with acting_as(AGENT):
            await dana_workflows.guard_run_tools(None, user, t, {})
        assert set(t) == {'search_web', 'list_my_tasks'}

    run(go())


def test_a_tool_that_cannot_be_identified_is_not_offered():
    async def go():
        user = await new_user()
        t = tools()
        t['stranger_do_it'] = {'type': 'mcp', 'client': FakeClient(), 'callable': original}
        with acting_as(AGENT):
            await dana_workflows.guard_run_tools(None, user, t, {})
        assert 'stranger_do_it' not in t

    run(go())


# Turning something off after a card was made


def test_an_older_approval_cannot_run_what_was_turned_off(monkeypatch):
    async def go():
        user = await new_user()
        t = tools()
        with acting_as(AGENT):
            await dana_workflows.guard_run_tools(None, user, t, {'chat_id': None})
        waiting = await t['telegram-mcp_send_message']['callable'](chat='me', text='hi')
        proposal_id = waiting['proposal_id']
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'tool:send_message', 'never')

        sent = []

        class Live(FakeClient):
            async def call_tool_raw(self, name, arguments):
                sent.append(name)
                return {'content': []}

            async def disconnect(self):
                pass

        async def connect(request, server_id, user_, extra):
            return Live(), []

        import types
        import sys
        import open_webui.utils.automations as automations
        import open_webui.utils.tools as tools_module

        monkeypatch.setattr(tools_module, 'connect_mcp_server', connect)
        monkeypatch.setattr(automations, '_build_request', lambda app: None)
        monkeypatch.setitem(sys.modules, 'open_webui.main', types.SimpleNamespace(app=object()))
        applied = await dana_actions.apply_proposal(user.id, proposal_id, None)
        assert applied.items[0]['status'] == 'failed' and 'turned this action off' in applied.items[0]['error']
        assert sent == []  # nothing was sent

    run(go())


async def _refusal(user_id, server_id, tool):
    try:
        await dana_policy.refuse_if_never(user_id, server_id, tool, FakeClient())
    except dana_actions.ProposalError as e:
        return str(e)
    return None


def test_refuse_if_never_checks_the_current_mode():
    async def go():
        user = await new_user()
        assert await _refusal(user.id, 'telegram-mcp', 'send_message') is None  # asking is fine: it was approved
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'change', 'never')
        assert 'turned this action off' in await _refusal(user.id, 'telegram-mcp', 'send_message')
        assert await _refusal(user.id, 'telegram-mcp', 'get_chats') is None  # the read class is not turned off
        assert await _refusal(user.id, 'finance', 'send_message') is None  # another app

    run(go())


def test_refuse_if_never_cannot_read_the_policy(monkeypatch):
    async def go():
        user = await new_user()

        async def broken(user_id):
            raise RuntimeError('database is down')

        monkeypatch.setattr(dana_policy, 'load', broken)
        assert 'could not be checked' in await _refusal(user.id, 'telegram-mcp', 'get_chats')

    run(go())


# Workflow runs


def test_a_run_never_runs_a_change_unattended_and_honours_never(monkeypatch):
    async def go():
        user = await new_user()
        made = await make_workflow(user, tools=['telegram'])
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'tool:send_message', 'allow')
        await DanaIntegrationPolicies.put(user.id, 'telegram-mcp', 'tool:delete_chat', 'never')
        await DanaIntegrationPolicies.put(user.id, 'builtin', 'web_search', 'never')
        metadata = {'chat_id': 'c', 'message_id': 'm', 'features': {}}
        run_ = Run(made['id'], 'exec-1', user.id)
        await dana_workflows.prepare_run(run_, metadata, {})
        metadata['dana_run']['builtins'] = sorted(set(metadata['dana_run']['builtins']) | {'search_web', 'fetch_url'})
        t = tools()
        with acting_as(AGENT, run_):
            await dana_workflows.guard_run_tools(None, user, t, metadata)
        assert 'telegram-mcp_delete_chat' not in t and 'search_web' not in t
        assert t['telegram-mcp_get_chats']['callable'] is original
        assert t['telegram-mcp_send_message']['callable'] is not original  # allowed in a chat, still asks here

    run(go())


# Which apps the agent gets


def test_the_agent_gets_the_connected_apps_whatever_the_browser_picked(monkeypatch):
    async def go():
        user = await new_user()
        await DanaIntegrationPolicies.put(user.id, 'builtin', 'web_search', 'never')

        async def available(u):
            return [CONNECTIONS[0]], [CONNECTIONS[1]]

        monkeypatch.setattr(dana_policy, 'available', available)
        metadata = {'user_id': user.id, 'tool_ids': ['server:mcp:finance'], 'features': {'web_search': True}}
        form = {'tool_ids': ['server:mcp:finance', 'server:mcp:other'], 'features': {'web_search': True}, 'messages': [{'role': 'user', 'content': 'hi'}]}
        await dana_policy.prepare_chat(metadata, form)
        assert form['tool_ids'] == metadata['tool_ids'] == ['server:mcp:telegram-mcp']
        assert form['features']['web_search'] is False
        system = form['messages'][0]['content']
        assert 'Connected: Telegram' in system and 'Not connected yet: Finance' in system
        await dana_policy.prepare_chat(metadata, form)  # a repeated call adds the block once
        assert sum(dana_policy.INTEGRATIONS_MARK in str(m['content']) for m in form['messages']) == 1

    run(go())


def test_oauth_apps_without_a_sign_in_are_not_attached(monkeypatch):
    async def go():
        user = await new_user()
        needs = {'info': {'id': 'g', 'name': 'G'}, 'auth_type': 'oauth_2.1', 'config': {'enable': True}}

        async def listed():
            return [needs, CONNECTIONS[0]]

        monkeypatch.setattr(dana_workflows, '_integrations', listed)
        connected, missing = await dana_policy.available(user)  # no app state in tests: not signed in
        assert [c['info']['id'] for c in connected] == ['telegram-mcp']
        assert [c['info']['id'] for c in missing] == ['g']

    run(go())


def test_an_app_the_person_may_not_use_is_not_attached(monkeypatch):
    async def go():
        user = await new_user()

        async def may_use(u, connection):
            return connection['info']['id'] == 'finance'

        monkeypatch.setattr(dana_workflows, '_integration_allowed', may_use)
        connected, missing = await dana_policy.available(user)
        assert [c['info']['id'] for c in connected] == ['finance'] and missing == []

    run(go())


# The routes


def test_the_policy_route_checks_the_app_and_the_mode(monkeypatch):
    async def go():
        user = await new_user()
        form = dana_connections.PolicyForm
        with pytest.raises(HTTPException) as e:
            await dana_connections.set_policy('telegram-mcp', form(scope='change', mode='allow'), user=user)
        assert e.value.status_code == 422
        with pytest.raises(HTTPException) as e:
            await dana_connections.set_policy('no-such-app', form(scope='read', mode='never'), user=user)
        assert e.value.status_code == 404

        async def refuse(u, connection):
            return False

        monkeypatch.setattr(dana_workflows, '_integration_allowed', refuse)
        with pytest.raises(HTTPException) as e:  # an app this person may not use looks missing
            await dana_connections.set_policy('telegram-mcp', form(scope='read', mode='never'), user=user)
        assert e.value.status_code == 404
        async def allow(u, connection):
            return True

        monkeypatch.setattr(dana_workflows, '_integration_allowed', allow)
        await dana_connections.set_policy('builtin', form(scope='web_search', mode='never'), user=user)
        assert (await dana_policy.load(user.id))[('builtin', 'web_search')] == 'never'
        await dana_connections.set_policy('builtin', form(scope='web_search', mode=None), user=user)
        assert ('builtin', 'web_search') not in await dana_policy.load(user.id)

    run(go())
