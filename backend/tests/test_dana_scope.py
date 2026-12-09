"""Chat automations and the agent's workflows: one scheduler and table, two scopes that never mix.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import asyncio
import json
import types
import uuid

import open_webui.config  # noqa: F401  (runs the migrations)
from open_webui.models.auths import Auths
from open_webui.models.automations import (
    Automation,
    AutomationData,
    AutomationForm,
    AutomationRuns,
    Automations,
)
from open_webui.models.chats import ChatForm, Chats
from open_webui.internal.db import get_async_db_context
from open_webui.utils import dana_scope


def run(coro):
    return asyncio.run(coro)


async def new_user():
    return await Auths.insert_new_auth(f'{uuid.uuid4()}@test.local', 'x', 'Tester', role='user')


def form(name, model_id='gemini', meta=None):
    return AutomationForm(name=name, data=AutomationData(prompt='Summarise my day', model_id=model_id), meta=meta)


async def make(user_id, name, model_id='gemini', meta=None):
    return await Automations.insert(user_id, form(name, model_id, meta), None)


async def names(user_id, scope):
    result = await Automations.search_automations(user_id=user_id, limit=100, scope=scope)
    return {a.name for a in result.items}


def test_new_automations_get_an_explicit_scope():
    async def go():
        user = await new_user()
        chat = await make(user.id, 'chat one')
        assert chat.meta == {'dana_scope': 'chat'} and chat.data['model_id'] == 'gemini'
        # Made on Dana (e.g. from Dana's conversation): the agent's.
        on_dana = await make(user.id, 'on dana', model_id='dana')
        assert on_dana.meta['dana_scope'] == 'agent'
        # Asked for as an agent workflow: it runs on the agent whatever model the form named.
        asked = await make(user.id, 'asked', meta={'dana_scope': 'agent', 'note': 'kept'})
        assert asked.data['model_id'] == 'dana' and asked.meta == {'dana_scope': 'agent', 'note': 'kept'}
        # A bogus scope falls back to the model rule.
        bogus = await make(user.id, 'bogus', meta={'dana_scope': 'everything'})
        assert bogus.meta['dana_scope'] == 'chat'

    run(go())


def test_each_tab_lists_only_its_own_and_old_rows_stay_in_chat():
    async def go():
        user = await new_user()
        await make(user.id, 'chat one')
        await make(user.id, 'workflow', meta={'dana_scope': 'agent'})
        # Rows from before scopes existed: no meta at all, or meta without the key.
        old_id, older_id = str(uuid.uuid4()), str(uuid.uuid4())
        async with get_async_db_context() as db:
            for id, name, meta in ((old_id, 'legacy', None), (older_id, 'legacy meta', {'x': 1})):
                db.add(
                    Automation(
                        id=id,
                        user_id=user.id,
                        name=name,
                        data={'prompt': 'p', 'model_id': 'gemini'},
                        meta=meta,
                        is_active=True,
                        created_at=1,
                        updated_at=1,
                    )
                )
            await db.commit()

        assert await names(user.id, 'chat') == {'chat one', 'legacy', 'legacy meta'}
        assert await names(user.id, 'agent') == {'workflow'}
        assert await names(user.id, None) == {'chat one', 'workflow', 'legacy', 'legacy meta'}
        assert await names(user.id, 'all') == await names(user.id, None)
        other = await new_user()
        assert await names(other.id, 'agent') == set()

    run(go())


def test_an_edit_never_moves_an_automation_between_scopes():
    async def go():
        user = await new_user()
        workflow = await make(user.id, 'workflow', meta={'dana_scope': 'agent'})
        # The editor sends its own meta and model: the scope and the agent model stay.
        edited = await Automations.update_by_id(workflow.id, form('renamed', 'gemini', {'tag': 'x'}), None)
        assert edited.name == 'renamed' and edited.meta == {'tag': 'x', 'dana_scope': 'agent'}
        assert edited.data['model_id'] == 'dana'

        chat = await make(user.id, 'chat one')
        edited = await Automations.update_by_id(chat.id, form('chat one', 'dana', {'dana_scope': 'agent'}), None)
        assert edited.meta['dana_scope'] == 'chat'

    run(go())


def test_chat_tools_manage_the_scope_they_are_called_from():
    dana_chat = {'model_id': 'dana', 'chat_id': 'c1'}
    regular = {'model': {'id': 'gemini'}, 'chat_id': 'c2'}
    assert dana_scope.tool_scope(dana_chat) == 'agent'
    assert dana_scope.tool_scope({'model': {'id': 'dana'}}) == 'agent'
    assert dana_scope.tool_scope(regular) == 'chat' and dana_scope.tool_scope(None) == 'chat'

    workflow = types.SimpleNamespace(meta={'dana_scope': 'agent'})
    legacy = types.SimpleNamespace(meta=None)
    assert dana_scope.tool_refusal(workflow, dana_chat) is None
    assert dana_scope.tool_refusal(legacy, regular) is None
    assert 'Automations page' in dana_scope.tool_refusal(legacy, dana_chat)
    assert 'Workflows page' in dana_scope.tool_refusal(workflow, regular)


def test_tools_end_to_end():
    from open_webui.tools import builtin

    async def go():
        user = await new_user()
        user_dict = {'id': user.id, 'role': 'user'}
        request = types.SimpleNamespace(app=types.SimpleNamespace(state=types.SimpleNamespace()))
        chat_tool = await make(user.id, 'chat one')
        workflow = await make(user.id, 'workflow', meta={'dana_scope': 'agent'})

        listed = json.loads(
            await builtin.list_automations(__request__=request, __user__=user_dict, __metadata__={'model_id': 'dana'})
        )
        items = listed['automations'] if isinstance(listed, dict) else listed
        assert [a['name'] for a in items] == ['workflow']

        refused = json.loads(
            await builtin.delete_automation(chat_tool.id, __request__=request, __user__=user_dict, __metadata__={'model_id': 'dana'})
        )
        assert 'Automations page' in refused['error']
        assert await Automations.get_by_id(chat_tool.id)

        deleted = json.loads(
            await builtin.delete_automation(workflow.id, __request__=request, __user__=user_dict, __metadata__={'model_id': 'dana'})
        )
        assert deleted['status'] == 'success'

    run(go())


def test_chats_the_agents_workflows_ran_in_stay_out_of_the_chat_tab():
    async def go():
        user = await new_user()
        chats = []
        for title in ('workflow run', 'chat automation run', 'plain'):
            chats.append(
                await Chats.insert_new_chat(str(uuid.uuid4()), user.id, ChatForm(chat={'title': title, 'history': {'messages': {}}}))
            )
        workflow = await make(user.id, 'workflow', meta={'dana_scope': 'agent'})
        chat_automation = await make(user.id, 'chat one')
        await AutomationRuns.insert(workflow.id, 'success', chat_id=chats[0].id)
        await AutomationRuns.insert(chat_automation.id, 'success', chat_id=chats[1].id)

        listed = {c.id for c in await Chats.get_chat_title_id_list_by_user_id(user.id, exclude_dana=True)}
        assert listed == {chats[1].id, chats[2].id}

    run(go())
