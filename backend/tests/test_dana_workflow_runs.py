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
            return {'content': [{'type': 'text', 'text': json.dumps({'ok': True, 'message_id': 42})}]}

        monkeypatch.setattr(dana_workflows, 'call_integration', call_integration)
        applied = await dana_actions.apply_proposal(user.id, proposal.id, None)
        assert applied.status == 'applied' and calls == [(user.id, 'telegram-mcp', 'send_message', {'chat': 'me', 'text': 'Gold is up'})]
        assert applied.items[0]['evidence'] == {'id': '42', 'status': 'ok'}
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


# Fail closed: a verified run without a valid tool plan does not run


def test_a_run_without_a_valid_tool_plan_does_not_run(integrations):
    async def go():
        user = await new_user()
        made = await make_workflow(user, tools=['tasks'])
        run_chat = await run_chat_for(user)
        claimed, _ = await DanaWorkflowExecutions.claim(made['id'], user.id, 'manual', f'k-{uuid.uuid4()}')
        await DanaWorkflowExecutions.update(claimed.id, chat_id=run_chat.id)
        session = {'user_id': user.id, 'model_id': 'dana', 'chat_id': run_chat.id, 'session_id': f'automation:{made["id"]}'}

        async def bind(metadata, form_data):
            await dana_context.bind(metadata, form_data)
            return metadata

        # A valid plan binds and is recorded for the tool guard.
        ok = await in_task(lambda: bind(dict(session), {'features': {}}))
        assert ok['dana_run']['automation_id'] == made['id']

        # Plans that cannot be trusted: no tool list, a malformed one, a deleted workflow.
        automation = await Automations.get_by_id(made['id'])
        good = automation.meta[dana_workflows.META_KEY]
        for broken in (
            {k: v for k, v in good.items() if k != 'tools'},
            {**good, 'tools': 'tasks'},
            {**good, 'tools': ['tasks', None]},
        ):
            with pytest.raises(dana_workflows.RunPlanError):
                dana_workflows.stored_tools(types.SimpleNamespace(meta={dana_workflows.META_KEY: broken}))
        with pytest.raises(dana_workflows.RunPlanError):
            dana_workflows.stored_tools(None)

        # The real path: the stored workflow loses its tool list, and binding its run is refused (409).
        from open_webui.internal.db import get_async_db_context
        from open_webui.models.automations import Automation

        async with get_async_db_context() as db:
            row = await db.get(Automation, made['id'])
            row.meta = {**row.meta, dana_workflows.META_KEY: {k: v for k, v in good.items() if k != 'tools'}}
            await db.commit()
        with pytest.raises(HTTPException) as e:
            await in_task(lambda: bind(dict(session), {'features': {}}))
        assert e.value.status_code == 409 and 'no stored tool list' in e.value.detail

        # Whatever the reason, binding the run is refused (409): it never falls back to default tools.
        async def failing(*args, **kwargs):
            raise dana_workflows.RunPlanError('the stored tool list is malformed')

        original = dana_workflows.prepare_run
        dana_workflows.prepare_run = failing
        try:
            with pytest.raises(HTTPException) as e:
                await in_task(lambda: bind(dict(session), {'features': {}}))
            assert e.value.status_code == 409 and dana_workflows.RUN_PLAN_ERROR in e.value.detail
        finally:
            dana_workflows.prepare_run = original

        # And the tool guard, reached in a run without a prepared plan, removes every tool and stops.
        tools = {'list_my_tasks': {'type': 'builtin'}, 'search_web': {'type': 'builtin'}, 'x': {'type': 'mcp'}}
        with acting_as(AGENT, Run(made['id'], claimed.id, user.id)):
            for metadata in ({}, {'dana_run': {'automation_id': 'someone-else'}}):
                left = dict(tools)
                with pytest.raises(dana_workflows.RunPlanError):
                    await dana_workflows.guard_run_tools(None, user, left, metadata)
                assert left == {}

    run(go())


# The engine boundary: nothing in a request can claim an exception


def test_forged_metadata_never_opens_the_engine(monkeypatch):
    from open_webui.utils import dana_experience
    from open_webui.utils.chat import generate_chat_completion

    async def go():
        user = await new_user()
        request = fake_request()
        for metadata in ({'task': 'title_generation'}, {'task': 'genui_presentation'}, {'task': True, 'dana_run': {}}):
            form = {'model': 'dana', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': False, 'metadata': metadata}
            with acting_as(CHAT):
                with pytest.raises(HTTPException) as e:
                    await generate_chat_completion(request, form_data=form, user=user)
                assert e.value.status_code == 403
            with pytest.raises(HTTPException) as e:
                dana_context.check_engine(form)  # no actor bound at all
            assert e.value.status_code == 403

        # Where any route loads the engine's row (e.g. /openai/chat/completions with a client body).
        row = types.SimpleNamespace(id='dana')
        with acting_as(CHAT):
            with pytest.raises(HTTPException) as e:
                await dana_agent.personalize(request, user, row, {'task': 'title_generation'})
            assert e.value.status_code == 403
        other = types.SimpleNamespace(id='gemini')
        assert await dana_agent.personalize(request, user, other, {}) is other

        # In the agent's context the call goes on, with the response policy appended once.
        form = {'model': 'dana', 'messages': [{'role': 'system', 'content': 'Preset.'}, {'role': 'user', 'content': 'hi'}]}
        with acting_as(AGENT):
            dana_context.check_engine(form)
            dana_context.check_engine(form)  # a tool loop passes again
        system = form['messages'][0]['content']
        assert system.startswith('Preset.') and system.count(dana_experience.POLICY_MARK) == 1
        # Chat models never get it.
        chat_form = {'model': 'gemini', 'messages': [{'role': 'user', 'content': 'hi'}]}
        with acting_as(CHAT):
            dana_context.check_engine(chat_form)
        assert chat_form['messages'] == [{'role': 'user', 'content': 'hi'}]

    run(go())


def test_an_approved_integration_call_is_done_only_when_the_integration_did_it(monkeypatch):
    def text(value):
        return [{'type': 'text', 'text': json.dumps(value)}]

    async def go():
        user = await new_user()
        scripts = {
            # Asks for its own confirmation first: the card approval confirms it once, then it is done.
            'confirm': [text({'status': 'confirmation_required', 'confirmation_token': 'tok-1'}), text({'status': 'sent', 'message_id': 7})],
            # Keeps asking: failed, nothing claimed.
            'stubborn': [text({'status': 'confirmation_required', 'confirmation_token': 'tok-1'})] * 2,
            # Reports an error: failed with its message.
            'error': [text({'status': 'error', 'error': 'Destination is not verified'})],
            # Plain success.
            'plain': [text({'status': 'sent'})],
        }
        for name, replies in scripts.items():
            calls = []

            async def call_integration(user_id, server_id, tool, arguments, replies=replies, calls=calls):
                calls.append(arguments)
                return replies[len(calls) - 1]

            monkeypatch.setattr(dana_workflows, 'call_integration', call_integration)
            proposal = await dana_actions.create_integration_proposal(
                user.id, 'UTC', server_id='telegram-mcp', server_name='Telegram', tool='telegram_send_message',
                arguments={'destination': 'kaseb', 'text': 'hi'}, workflow_name='Test', chat_id=None, message_id=None,
            )
            applied = await dana_actions.apply_proposal(user.id, proposal.id, None)
            item = applied.items[0]
            if name in ('confirm', 'plain'):
                assert item['status'] == 'done', (name, item)
            else:
                assert item['status'] == 'failed' and item['error'], (name, item)
            if name == 'confirm':
                assert calls == [{'destination': 'kaseb', 'text': 'hi'}, {'destination': 'kaseb', 'text': 'hi', 'confirmation_token': 'tok-1'}]
            if name == 'error':
                assert 'not verified' in item['error'] and len(calls) == 1

    run(go())


def test_an_integration_change_is_never_called_done_without_evidence_nor_sent_twice(monkeypatch):
    """Outcomes are confirmed (evidence), failed (known not to have happened: safe to retry) or unverified
    (may have happened: never re-sent unless the person explicitly chooses to), with every attempt kept."""

    def answer(value, is_error=False):
        return {'content': [{'type': 'text', 'text': value if isinstance(value, str) else json.dumps(value)}], **({'isError': True} if is_error else {})}

    async def go():
        user = await new_user()
        calls = []
        replies = []

        async def call_integration(user_id, server_id, tool, arguments):
            calls.append(arguments)
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        monkeypatch.setattr(dana_workflows, 'call_integration', call_integration)

        async def proposal():
            return await dana_actions.create_integration_proposal(
                user.id, 'UTC', server_id='gmail', server_name='Gmail', tool='send_message',
                arguments={'to': 'a@example.com', 'text': 'hi'}, workflow_name='Test', chat_id=None, message_id=None,
            )

        # No answer (a timeout after sending): unverified, and "retry" does not send it again.
        p = await proposal()
        replies[:] = [asyncio.TimeoutError()]
        item = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert item['status'] == 'unverified' and 'No answer' in item['error'] and len(calls) == 1
        assert (await DanaProposals.get_by_id_and_user(p.id, user.id)).status == 'partial'
        again = await dana_actions.apply_proposal(user.id, p.id, None)
        assert again.items[0]['status'] == 'unverified' and len(calls) == 1  # not re-sent
        # The person checked: it went through. Done, on their word, with the history kept.
        settled = await dana_actions.resolve_item(user.id, p.id, item['id'], 'done')
        done = settled.items[0]
        assert settled.status == 'applied' and done['status'] == 'done' and done['evidence'] == {'confirmed_by_person': True}
        assert [a['status'] for a in done['attempts']] == ['unverified', 'done']

        # The explicit "send again" sends exactly once more, and a real id confirms it.
        p = await proposal()
        replies[:] = [ConnectionResetError('connection reset'), answer({'id': 'msg-77'})]
        calls.clear()
        first = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert first['status'] == 'unverified'
        sent = await dana_actions.apply_proposal(user.id, p.id, [first['id']])
        assert sent.items[0]['status'] == 'done' and sent.items[0]['evidence']['id'] == 'msg-77' and len(calls) == 2

        # An answer that confirms nothing is not done.
        p = await proposal()
        replies[:] = [answer('ok')]
        bare = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert bare['status'] == 'unverified' and 'without confirming' in bare['error']

        # The integration's own error keeps its message, and is known not to have happened: retry sends it.
        p = await proposal()
        replies[:] = [answer('Recipient address rejected: a@example.com', is_error=True), answer({'status': 'sent'})]
        calls.clear()
        failed = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert failed['status'] == 'failed' and 'Recipient address rejected' in failed['error']
        retried = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert retried['status'] == 'done' and len(calls) == 2
        assert [a['status'] for a in retried['attempts']] == ['failed', 'done']

        # Refused before sending (no longer allowed): failed, nothing sent.
        p = await proposal()
        replies[:] = [dana_actions.ProposalError('you can no longer use that integration')]
        refused = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert refused['status'] == 'failed' and 'no longer use' in refused['error']

        # A crash while the call was being made leaves the item 'executing': it is never re-sent blindly.
        p = await proposal()
        stuck = [{**dict(p.items[0]), 'status': 'executing'}]
        await DanaProposals.save(p.id, user.id, items=stuck, status='partial')
        calls.clear()
        recovered = (await dana_actions.apply_proposal(user.id, p.id, None)).items[0]
        assert recovered['status'] == 'unverified' and calls == []

    run(go())


def test_an_approval_cut_off_by_a_restart_is_settled_not_left_spinning(monkeypatch):
    from sqlalchemy import update

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.dana import DanaProposal

    async def go():
        user = await new_user()
        calls = []

        async def call_integration(*args):
            calls.append(args)
            return {'content': [{'type': 'text', 'text': '{"id": "x"}'}]}

        monkeypatch.setattr(dana_workflows, 'call_integration', call_integration)
        proposal = await dana_actions.create_integration_proposal(
            user.id, 'UTC', server_id='gmail', server_name='Gmail', tool='send_message',
            arguments={'to': 'a@example.com'}, workflow_name='Test', chat_id=None, message_id=None,
        )
        # The worker died mid-call: 'executing', claim 'applying', last touched long ago.
        items = [{**dict(proposal.items[0]), 'status': 'executing'}]
        await DanaProposals.save(proposal.id, user.id, items=items, status='applying')
        assert await dana_actions.settle_stale() == 0  # a live claim is left alone
        async with get_async_db_context() as db:
            await db.execute(update(DanaProposal).where(DanaProposal.id == proposal.id).values(updated_at=1))
            await db.commit()
        assert (await dana_workflows.recover(fake_request().app))['approvals'] == 1
        settled = await DanaProposals.get_by_id_and_user(proposal.id, user.id)
        assert settled.status == 'partial' and settled.items[0]['status'] == 'unverified'
        assert 'restart' in settled.items[0]['error'] and calls == []  # nothing re-sent
        assert await dana_actions.settle_stale() == 0  # once only

    run(go())


# 5. A workflow with an approval waiting is not "done"


def test_workflow_view_reports_approvals_waiting_from_its_runs():
    async def go():
        user = await new_user()
        made = await make_workflow(user)
        other = await make_workflow(user, name='Other', objective='Something else')
        chat = await run_chat_for(user, 'Drafted a message')
        await AutomationRuns.insert(made['id'], 'success', chat_id=chat.id)
        proposal = await dana_actions.create_integration_proposal(
            user.id,
            None,
            server_id='telegram-mcp',
            server_name='Telegram',
            tool='send_message',
            arguments={'chat': 'me', 'text': 'Hi'},
            workflow_name='Morning digest',
            chat_id=chat.id,
        )
        rows = [await Automations.get_by_id(made['id']), await Automations.get_by_id(other['id'])]
        views = {view['id']: view for view in await dana_workflows.views(rows)}
        assert views[made['id']]['approvals_waiting'] == 1
        assert views[made['id']]['approval_proposal_ids'] == [proposal.id]
        assert views[made['id']]['last_run']['status'] == 'success'
        assert views[other['id']]['approvals_waiting'] == 0
        await dana_actions.reject_proposal(user.id, proposal.id)
        again = (await dana_workflows.views(rows[:1]))[0]
        assert again['approvals_waiting'] == 0 and again['approval_proposal_ids'] == []

    run(go())
