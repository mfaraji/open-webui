"""Agent workflow runs: who may act as the agent, what a run may use, one run at a time, and delivery that
survives restarts without duplicates.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import asyncio
import json
import time
import types
import uuid

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from fastapi import HTTPException
from open_webui.models.automations import AutomationRuns, Automations
from open_webui.models.chat_messages import ChatMessages
from open_webui.models.chats import ChatForm, Chats
from open_webui.models.dana import (
    DanaAgents,
    DanaProposals,
    DanaWorkflowDeliveries,
    DanaWorkflowExecutions,
)
from open_webui.models.push import PushDeliveries
from open_webui.utils import dana_actions, dana_agent, dana_context, dana_delegation, dana_workflows
from open_webui.utils.dana_context import AGENT, CHAT, Run, acting_as

from test_dana_workflows import DAILY, delivered, fake_request, make_workflow, new_user, run, run_chat_for, settle


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    async def dana_model(app, request, user):
        return {'id': 'dana'}

    monkeypatch.setattr(dana_actions, 'emit', nothing)
    monkeypatch.setattr(dana_delegation, '_dana_model', dana_model)


@pytest.fixture
def held_runs(monkeypatch):
    """Replace the real runner: each run holds until released, and records a result like the real one."""
    import open_webui.utils.automations as automations_utils

    state = types.SimpleNamespace(started=[], gate=asyncio.Event)
    gates: list[asyncio.Event] = []

    async def fake_execute(app, automation, variables=None):
        if await dana_workflows.claim_scheduled(app, automation, variables):
            return
        state.started.append(automation.id)
        gate = asyncio.Event()
        gates.append(gate)
        await gate.wait()
        chat = await run_chat_for(await dana_workflows._user(automation.user_id), 'done')
        await dana_workflows.attach_chat(automation.id, chat.id)
        made = await AutomationRuns.insert(automation.id, 'success', chat_id=chat.id)
        await dana_workflows.after_run(app, automation.id, made)

    monkeypatch.setattr(automations_utils, 'execute_automation', fake_execute)
    state.gates = gates
    state.execute = fake_execute

    async def release():
        # Wait for a run that is actually holding, then let every run go.
        while not any(not gate.is_set() for gate in gates):
            await asyncio.sleep(0.01)
        for gate in gates:
            gate.set()
        await settle()

    state.release = release
    return state


async def in_task(coro_fn):
    """A request runs in its own task: its context does not leak into the test."""
    return await asyncio.create_task(coro_fn())


# 1. Who may act as the agent


def test_the_agent_acts_only_in_its_own_verified_conversations_and_runs():
    async def go():
        user = await new_user()
        other = await new_user()
        app = fake_request().app
        primary = await dana_agent.ensure_primary(app, None, user)
        plain = await Chats.insert_new_chat(str(uuid.uuid4()), user.id, ChatForm(chat={'title': 't', 'history': {'messages': {}}}))

        async def settle_for(metadata):
            return await dana_context.settle({'user_id': user.id, **metadata})

        assert await settle_for({'model_id': 'dana', 'chat_id': primary}) == (AGENT, None)
        assert await settle_for({'model_id': 'dana', 'chat_id': plain.id}) == (CHAT, None)
        assert await settle_for({'model_id': 'dana'}) == (CHAT, None)
        assert await settle_for({'model_id': 'gemini', 'chat_id': primary}) == (CHAT, None)
        assert await dana_context.settle({'user_id': other.id, 'model_id': 'dana', 'chat_id': primary}) == (CHAT, None)

        # A client naming a workflow's session gets nothing without a run the server claimed in that chat.
        made = await make_workflow(user)
        run_chat = await run_chat_for(user)
        session = {'model_id': 'dana', 'chat_id': run_chat.id, 'session_id': f'automation:{made["id"]}'}
        assert await settle_for(session) == (CHAT, None)
        claimed, _ = await DanaWorkflowExecutions.claim(made['id'], user.id, 'manual', f'k-{uuid.uuid4()}')
        assert await settle_for(session) == (CHAT, None)  # claimed, but not in this chat yet
        await DanaWorkflowExecutions.update(claimed.id, chat_id=run_chat.id)
        actor, run_ = await settle_for(session)
        assert actor == AGENT and run_ == Run(made['id'], claimed.id, user.id)
        assert await dana_context.settle({**session, 'user_id': other.id}) == (CHAT, None)
        await DanaWorkflowExecutions.finish(claimed.id, 'done')
        # Finished, and no run was recorded in that chat: it is not the agent's.
        assert await settle_for(session) == (CHAT, None)
        await AutomationRuns.insert(made['id'], 'success', chat_id=run_chat.id)
        assert await settle_for({'model_id': 'dana', 'chat_id': run_chat.id}) == (AGENT, None)  # a run's chat is

    run(go())


def test_the_agent_engine_is_refused_outside_the_agent_and_tools_follow_the_actor():
    from open_webui.tools import dana_workflow_tools

    async def go():
        user = await new_user()

        async def bind(metadata):
            await dana_context.bind({'user_id': user.id, **metadata})
            return dana_context.actor()

        with pytest.raises(HTTPException) as e:
            await in_task(lambda: bind({'model_id': 'dana', 'chat_id': str(uuid.uuid4())}))
        assert e.value.status_code == 403
        assert await in_task(lambda: bind({'model_id': 'gemini'})) == CHAT

        with acting_as(AGENT):
            assert dana_workflow_tools.get_workflow_history in dana_workflow_tools.tools_for(False)
        with acting_as(CHAT):
            assert dana_workflow_tools.tools_for(True) == []  # the engine's category alone gives nothing
            assert dana_workflow_tools.tools_for(False) is None  # Chat keeps its own automation tools

    run(go())


# 2. What a run may use


CONNECTIONS = [
    {'type': 'mcp', 'info': {'id': 'telegram-mcp', 'name': 'telegram'}, 'config': {'enable': True}},
    {'type': 'mcp', 'info': {'id': 'google-workspace', 'name': 'google-workspace'}, 'config': {'enable': True}},
]


@pytest.fixture
def integrations(monkeypatch):
    allowed = {'telegram-mcp'}

    async def listed():
        return CONNECTIONS

    async def may_use(user, connection):
        return connection['info']['id'] in allowed

    monkeypatch.setattr(dana_workflows, '_integrations', listed)
    monkeypatch.setattr(dana_workflows, '_integration_allowed', may_use)
    return allowed


class FakeClient:
    tool_definitions = {
        'send_message': {'name': 'send_message'},
        'get_chats': {'name': 'get_chats', 'annotations': {'readOnlyHint': True}},
    }


def test_integrations_are_checked_against_the_account(integrations):
    async def go():
        user = await new_user()
        assert await dana_workflows.check_tools(user, ['telegram', 'tasks']) == ['integration:telegram-mcp', 'tasks']
        assert await dana_workflows.check_tools(user, ['integration:telegram-mcp', 'server:mcp:telegram-mcp']) == [
            'integration:telegram-mcp'
        ]
        with pytest.raises(dana_workflows.WorkflowError) as e:
            await dana_workflows.check_tools(user, ['google-workspace'])
        assert 'cannot use that integration' in str(e.value) and 'integration:telegram-mcp' in str(e.value)

        made = await make_workflow(user, tools=['telegram', 'tasks'])
        assert made['tools'] == ['integration:telegram-mcp', 'tasks']
        # Access revoked after the workflow was made: the run goes without it.
        integrations.clear()
        builtins, allowed, refused = await dana_workflows.allowed_tools(user, made['tools'])
        assert allowed == {} and refused == ['integration:telegram-mcp'] and 'update_my_task' in builtins

    run(go())


def test_a_run_gets_only_its_tools_and_integration_changes_wait_for_approval(integrations, monkeypatch):
    async def go():
        user = await new_user()
        made = await make_workflow(user, tools=['telegram', 'tasks'])
        run_chat = await run_chat_for(user)
        run_ = Run(made['id'], 'exec-1', user.id)
        metadata = {'chat_id': run_chat.id, 'message_id': 'a1', 'features': {'memory': True, 'web_search': True}}
        form_data = {'features': {'web_search': True, 'image_generation': True}, 'tool_ids': ['server:mcp:google-workspace']}
        await dana_workflows.prepare_run(run_, metadata, form_data)
        assert form_data['tool_ids'] == ['server:mcp:telegram-mcp']
        assert form_data['features']['web_search'] is False and form_data['features']['image_generation'] is False
        assert metadata['dana_run']['integrations'] == ['telegram-mcp']

        async def original(**kwargs):
            return {'sent': True}

        tools = {
            'list_my_tasks': {'type': 'builtin', 'callable': original},
            'search_web': {'type': 'builtin', 'callable': original},
            'create_workflow': {'type': 'builtin', 'callable': original},
            'propose_actions': {'type': 'builtin', 'callable': original},
            'telegram-mcp_send_message': {'type': 'mcp', 'client': FakeClient(), 'callable': original},
            'telegram-mcp_get_chats': {'type': 'mcp', 'client': FakeClient(), 'callable': original},
            'google-workspace_send': {'type': 'mcp', 'client': FakeClient(), 'callable': original},
            'my_tool': {'type': 'function', 'callable': original},
        }
        with acting_as(AGENT, run_):
            await dana_workflows.guard_run_tools(None, user, tools, metadata)
        assert set(tools) == {'list_my_tasks', 'propose_actions', 'telegram-mcp_send_message', 'telegram-mcp_get_chats'}
        assert tools['telegram-mcp_get_chats']['callable'] is original  # read only: runs unattended
        waiting = await tools['telegram-mcp_send_message']['callable'](chat='me', text='Gold is up')
        assert waiting['status'] == 'awaiting_approval'
        proposal = await DanaProposals.get_by_id_and_user(waiting['proposal_id'], user.id)
        assert proposal.status == 'pending' and proposal.chat_id == run_chat.id
        assert proposal.items[0]['kind'] == 'integration_call'
        assert proposal.items[0]['apply'] == {'server_id': 'telegram-mcp', 'tool': 'send_message', 'arguments': {'chat': 'me', 'text': 'Gold is up'}}

        # Outside a run nothing is filtered.
        untouched = {'search_web': {'type': 'builtin'}}
        await dana_workflows.guard_run_tools(None, user, untouched, {'dana_run': metadata['dana_run']})
        assert 'search_web' in untouched

        calls = []

        async def call_integration(user_id, server_id, tool, arguments):
            calls.append((user_id, server_id, tool, arguments))
            return [{'type': 'text', 'text': 'ok'}]

        monkeypatch.setattr(dana_workflows, 'call_integration', call_integration)
        applied = await dana_actions.apply_proposal(user.id, proposal.id, None)
        assert applied.status == 'applied' and calls == [(user.id, 'telegram-mcp', 'send_message', {'chat': 'me', 'text': 'Gold is up'})]
        # Approving again sends nothing twice.
        with pytest.raises(dana_actions.ProposalError):
            await dana_actions.apply_proposal(user.id, proposal.id, None)
        assert len(calls) == 1

    run(go())


# 4. One run at a time


def test_concurrent_manual_runs_start_once_and_keys_are_idempotent(held_runs):
    async def go():
        user = await new_user()
        made = await make_workflow(user)
        app = fake_request().app
        results = await asyncio.gather(*(dana_workflows.run_now(app, user.id, made['id']) for _ in range(6)))
        started = [r for r in results if r['run_started']]
        assert len(started) == 1 and all(r.get('already_running') for r in results if not r['run_started'])
        await asyncio.sleep(0.05)
        assert held_runs.started == [made['id']]
        running = await DanaWorkflowExecutions.get_running(made['id'])
        assert running.trigger == 'manual' and (await dana_workflows.views([await Automations.get_by_id(made['id'])]))[0]['running']

        # The scheduler firing meanwhile does not start a second run; it leaves a note.
        automation = await Automations.get_by_id(made['id'])
        automation = automation.model_copy(update={'last_run_at': time.time_ns()})
        await held_runs.execute(app, automation)
        assert held_runs.started == [made['id']]
        skipped = [e for e in await DanaWorkflowExecutions.list_for(made['id']) if e.status == 'skipped']
        assert len(skipped) == 1 and skipped[0].trigger == 'schedule'

        await held_runs.release()
        done = await DanaWorkflowExecutions.get_by_id(running.id)
        assert done.status == 'done' and done.run_id and done.chat_id
        assert await DanaWorkflowExecutions.get_running(made['id']) is None

        # The same idempotency key never runs again, even after the first finished.
        first = await dana_workflows.run_now(app, user.id, made['id'], key='tap-1')
        assert first['run_started']
        await held_runs.release()
        again = await dana_workflows.run_now(app, user.id, made['id'], key='tap-1')
        assert again['run_started'] is False and again['duplicate_request'] and again['execution']['status'] == 'done'
        assert held_runs.started == [made['id'], made['id']]

        # A scheduled run while nothing else runs is claimed and recorded like any other.
        fired = (await Automations.get_by_id(made['id'])).model_copy(update={'last_run_at': time.time_ns() + 1})
        task = asyncio.create_task(held_runs.execute(app, fired))
        await held_runs.release()
        await task
        assert [e.trigger for e in await DanaWorkflowExecutions.list_for(made['id']) if e.status == 'done'].count('schedule') == 1

    run(go())


def test_the_run_route_honours_the_idempotency_key(held_runs, monkeypatch):
    from open_webui.routers import automations as automations_router
    from open_webui.routers import dana as dana_router

    async def allowed(request, user):
        return None

    monkeypatch.setattr(automations_router, 'check_automations_permission', allowed)

    async def go():
        user = await new_user()
        made = await make_workflow(user)
        request = fake_request({'idempotency-key': 'abc'})
        first, second = await asyncio.gather(
            dana_router.act_on_workflow(made['id'], 'run', request, user),
            dana_router.act_on_workflow(made['id'], 'run', request, user),
        )
        assert sorted([first['run_started'], second['run_started']]) == [False, True]
        await held_runs.release()
        assert len(held_runs.started) == 1
        history = await dana_router.workflow_history(made['id'], request, 5, user)
        assert history['runs'][0]['trigger'] == 'manual'
        other = await new_user()
        with pytest.raises(HTTPException) as e:
            await dana_router.workflow_history(made['id'], request, 5, other)
        assert e.value.status_code == 404

    run(go())


# 3 and 5. Delivery: restart-safe, once, where the workflow says


def card_count(messages: dict, run_id: str) -> int:
    return sum(
        1
        for m in messages.values()
        if ((m.get('meta') or {}).get('dana') or {}).get('workflow_result', {}).get('run_id') == run_id
    )


def test_interrupted_deliveries_are_finished_once_after_a_restart():
    async def go():
        user = await new_user()
        app = fake_request().app
        made = await make_workflow(user)
        automation = await Automations.get_by_id(made['id'])

        # (a) The process died after the run was saved, before any delivery row existed.
        lost = await AutomationRuns.insert(automation.id, 'success', chat_id=(await run_chat_for(user)).id)
        # (b) It died after the card was posted but before that was recorded, and after the notification was
        # claimed but before it was sent.
        half = await AutomationRuns.insert(automation.id, 'success', chat_id=(await run_chat_for(user, 'Gold up')).id)
        row = await DanaWorkflowDeliveries.open(half.id, automation.id, user.id, 'conversation')
        await dana_workflows.post_card(app, user, automation, half, 'Gold up', await dana_workflows._card_chat(app, user, automation, 'conversation'))
        await PushDeliveries.claim(user.id, 'workflow', f'workflow:{half.id}')
        # (c) Another worker holds a delivery right now.
        held_run = await AutomationRuns.insert(automation.id, 'error', error='x')
        held = await DanaWorkflowDeliveries.open(held_run.id, automation.id, user.id, 'conversation')
        assert await DanaWorkflowDeliveries.lease(held.id, 600) is not None

        result = await dana_workflows.recover(app)
        assert result['opened'] >= 1
        a, b = await delivered(lost.id), await delivered(half.id)
        assert a.card_status == 'posted' and a.push_status == 'no_device'
        assert b.card_status == 'posted' and b.push_status == 'failed'  # claimed earlier: never sent twice
        assert (await delivered(held_run.id)).card_status == 'pending'  # left to its holder

        primary = (await DanaAgents.get(user.id)).primary_chat_id
        messages = await ChatMessages.get_messages_map_by_chat_id(primary)
        assert card_count(messages, lost.id) == 1 and card_count(messages, half.id) == 1
        # Recovering again (every worker does, every minute) adds nothing.
        await dana_workflows.recover(app)
        messages = await ChatMessages.get_messages_map_by_chat_id(primary)
        assert card_count(messages, lost.id) == 1 and card_count(messages, half.id) == 1
        from open_webui.internal.db import get_async_db_context
        from open_webui.models.push import PushDelivery
        from sqlalchemy import func, select

        async with get_async_db_context() as db:
            pushes = await db.scalar(
                select(func.count()).select_from(PushDelivery).where(PushDelivery.dedupe_key == f'workflow:{half.id}')
            )
        assert pushes == 1

    run(go())


def test_a_run_cut_off_by_a_restart_is_closed_and_reported():
    async def go():
        user = await new_user()
        app = fake_request().app
        made = await make_workflow(user)
        claimed, _ = await DanaWorkflowExecutions.claim(made['id'], user.id, 'schedule', f'k-{uuid.uuid4()}')
        await DanaWorkflowExecutions.update(claimed.id, heartbeat_at=int(time.time()) - 3600)
        assert (await dana_workflows.recover(app))['interrupted'] == 1
        await settle()
        closed = await DanaWorkflowExecutions.get_by_id(claimed.id)
        assert closed.status == 'interrupted' and closed.run_id
        report = await delivered(closed.run_id)
        assert report.card_status == 'posted' and 'restarted' in report.summary
        # The workflow can run again.
        assert await DanaWorkflowExecutions.get_running(made['id']) is None
        history = await dana_workflows.history(user.id, made['id'])
        assert any('restart' in note for note in history['diagnosis'])

    run(go())


def test_results_go_where_the_workflow_says():
    async def go():
        user = await new_user()
        app = fake_request().app
        primary = await dana_agent.ensure_primary(app, None, user)

        async def deliver_to(destination, created_in_chat=None, name=None):
            made = await make_workflow(
                user, name=name or destination, objective=f'Report {destination} {uuid.uuid4()}', deliver=destination,
                schedule={'type': 'hourly'},
            )
            automation = await Automations.get_by_id(made['id'])
            if created_in_chat:
                meta = dict(automation.meta)
                meta['dana_workflow'] = {**meta['dana_workflow'], 'created_in_chat': created_in_chat}
                automation = await dana_workflows._save(automation, meta=meta)
            result = await AutomationRuns.insert(automation.id, 'success', chat_id=(await run_chat_for(user)).id)
            await dana_workflows.after_run(app, automation.id, result)
            await settle()
            return await delivered(result.id)

        only_push = await deliver_to('notification')
        assert only_push.card_status == 'skipped' and only_push.push_status == 'no_device'
        silent = await deliver_to('conversation_silent')
        assert silent.card_status == 'posted' and silent.push_status == 'skipped' and silent.card_chat_id == primary

        # "origin": the agent conversation it was made in (a run's chat is one); an ordinary chat falls back.
        made = await make_workflow(user, name='Origin source', objective='x', schedule={'type': 'hourly'})
        origin_chat = await run_chat_for(user)
        await AutomationRuns.insert(made['id'], 'success', chat_id=origin_chat.id)
        here = await deliver_to('origin', origin_chat.id, name='origin-1')
        assert here.card_status == 'posted' and here.card_chat_id == origin_chat.id
        plain = await Chats.insert_new_chat(str(uuid.uuid4()), user.id, ChatForm(chat={'title': 't', 'history': {'messages': {}}}))
        fallback = await deliver_to('origin', plain.id, name='origin-2')
        assert fallback.card_chat_id == primary

        # A destination can be changed in conversation, and a bad one is refused.
        changed = await dana_workflows.update(user.id, made['id'], deliver='push')
        assert changed['deliver'] == 'notification'
        with pytest.raises(dana_workflows.WorkflowError):
            await dana_workflows.update(user.id, made['id'], deliver='email')

    run(go())


# 6. History and diagnosis


def test_history_explains_what_happened():
    from open_webui.tools import dana_workflow_tools as tools

    async def go():
        user = await new_user()
        app = fake_request().app
        made = await make_workflow(user)
        chat = await Chats.insert_new_chat(
            str(uuid.uuid4()),
            user.id,
            ChatForm(
                chat={
                    'title': 'run',
                    'history': {
                        'currentId': 'a1',
                        'messages': {
                            'u1': {'id': 'u1', 'role': 'user', 'content': 'go', 'parentId': None, 'childrenIds': ['a1']},
                            'a1': {
                                'id': 'a1', 'role': 'assistant', 'content': 'Could not search.', 'parentId': 'u1',
                                'childrenIds': [], 'done': True,
                                'output': [
                                    {'type': 'function_call', 'call_id': 'c1', 'name': 'search_web', 'status': 'failed'},
                                    {'type': 'function_call_output', 'call_id': 'c1', 'output': 'Error: rate limited'},
                                ],
                            },
                        },
                    },
                }
            ),
        )
        for status, error in (('error', 'Search is down'), ('error', 'Search is down')):
            result = await AutomationRuns.insert(made['id'], status, chat_id=chat.id, error=error)
            await dana_workflows.after_run(app, made['id'], result)
        await settle()
        user_dict = {'id': user.id}
        with acting_as(AGENT):
            report = json.loads(await tools.get_workflow_history(made['id'], 5, __user__=user_dict))
        assert len(report['runs']) == 2 and report['runs'][0]['tools'][0]['tool'] == 'search_web'
        assert report['runs'][0]['tools'][0]['status'] == 'failed' and 'rate limited' in report['runs'][0]['tools'][0]['error']
        assert report['runs'][0]['delivery']['card_status'] == 'posted'
        assert any('All of the last 2 runs failed' in note for note in report['diagnosis'])
        assert any('search_web failed' in note for note in report['diagnosis'])
        other = await new_user()
        missing = json.loads(await tools.get_workflow_history(made['id'], __user__={'id': other.id}))
        assert 'error' in missing

    run(go())
