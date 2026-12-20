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
from open_webui.utils.dana_context import AGENT, CHAT, acting_as
import pytest


def run(coro):
    return asyncio.run(coro)


async def new_user():
    return await Auths.insert_new_auth(f'{uuid.uuid4()}@test.local', 'x', 'Tester', role='user')


def form(name, model_id='gemini', meta=None):
    return AutomationForm(name=name, data=AutomationData(action={'type': 'prompt', 'prompt': 'Summarise my day', 'model_id': model_id}), meta=meta)


async def make(user_id, name, model_id='gemini', meta=None, actor=None):
    """Agent workflows are made by the agent itself: pass actor=AGENT (or meta asking for the agent's scope)."""
    if actor is None and (meta or {}).get('dana_scope') == 'agent':
        actor = AGENT
    if actor:
        with acting_as(actor):
            return await Automations.insert(user_id, form(name, model_id, meta), None)
    return await Automations.insert(user_id, form(name, model_id, meta), None)


async def names(user_id, scope):
    result = await Automations.search_automations(user_id=user_id, limit=100, scope=scope)
    return {a.name for a in result.items}


def test_the_scope_comes_from_who_is_acting_not_the_form():
    async def go():
        user = await new_user()
        chat = await make(user.id, 'chat one')
        assert chat.meta == {'dana_scope': 'chat'} and chat.data['action']['model_id'] == 'gemini'
        # The agent acting: its own workflow, always on the agent, whatever the form named.
        mine = await make(user.id, 'by the agent', model_id='gemini', meta={'note': 'kept'}, actor=AGENT)
        assert mine.data['action']['model_id'] == 'dana' and mine.meta == {'note': 'kept', 'dana_scope': 'agent'}
        # Anyone else asking for the agent's scope or engine is refused.
        for actor in (None, CHAT):
            with pytest.raises(ValueError):
                await make(user.id, 'sneaky', model_id='dana', actor=actor)
            with pytest.raises(ValueError):
                await make(user.id, 'sneaky', meta={'dana_scope': 'agent'}, actor=actor or CHAT)
        # A bogus scope is just a Chat automation.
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
                        data={'triggers': [], 'action': {'type': 'prompt', 'prompt': 'p', 'model_id': 'gemini'}},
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
        assert edited.data['action']['model_id'] == 'dana'

        chat = await make(user.id, 'chat one')
        edited = await Automations.update_by_id(chat.id, form('chat one', 'gemini', {'dana_scope': 'agent'}), None)
        assert edited.meta['dana_scope'] == 'chat'

    run(go())


def test_chat_tools_manage_the_scope_of_whoever_is_acting():
    # What the tool is told does not matter: a Chat model claiming to be Dana is still Chat.
    claims_dana = {'model_id': 'dana', 'chat_id': 'c1'}
    with acting_as(AGENT):
        assert dana_scope.tool_scope(None) == 'agent'
    with acting_as(CHAT):
        assert dana_scope.tool_scope(claims_dana) == 'chat'
    assert dana_scope.tool_scope(claims_dana) == 'chat'  # the person's own calls

    workflow = types.SimpleNamespace(meta={'dana_scope': 'agent'})
    legacy = types.SimpleNamespace(meta=None)
    with acting_as(AGENT):
        assert dana_scope.tool_refusal(workflow, None) is None
        assert 'Automations page' in dana_scope.tool_refusal(legacy, None)
    with acting_as(CHAT):
        assert dana_scope.tool_refusal(legacy, claims_dana) is None
        assert 'Workflows page' in dana_scope.tool_refusal(workflow, claims_dana)


def test_tools_end_to_end():
    from open_webui.tools import builtin

    async def go():
        user = await new_user()
        user_dict = {'id': user.id, 'role': 'user'}
        request = types.SimpleNamespace(app=types.SimpleNamespace(state=types.SimpleNamespace()))
        chat_tool = await make(user.id, 'chat one')
        workflow = await make(user.id, 'workflow', meta={'dana_scope': 'agent'})

        with acting_as(AGENT):
            listed = json.loads(await builtin.list_automations(__request__=request, __user__=user_dict, __metadata__={}))
            items = listed['automations'] if isinstance(listed, dict) else listed
            assert [a['name'] for a in items] == ['workflow']

            refused = json.loads(
                await builtin.manage_automation('delete', id=chat_tool.id, __request__=request, __user__=user_dict, __metadata__={})
            )
            assert 'Automations page' in refused['error']
            assert await Automations.get_by_id(chat_tool.id)

        with acting_as(CHAT):
            # A Chat model that says it is Dana still cannot touch the agent's workflow.
            refused = json.loads(
                await builtin.manage_automation('delete', id=workflow.id, __request__=request, __user__=user_dict, __metadata__={'model_id': 'dana'})
            )
            assert 'Workflows page' in refused['error']

        with acting_as(AGENT):
            deleted = json.loads(
                await builtin.manage_automation('delete', id=workflow.id, __request__=request, __user__=user_dict, __metadata__={})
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

        listed = {c.id for c in await Chats.get_chat_title_id_list_by_user_id(user.id)}
        assert listed == {chats[1].id, chats[2].id}

    run(go())
