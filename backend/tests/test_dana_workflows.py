"""The agent's workflows, made and changed in conversation: scope from who is acting, plain-field schedules,
no duplicates, pause/resume/stop/run, results posted back into the agent's conversation with delivery kept
apart from execution, and the generic automation routes closed to them.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import asyncio
import json
import types
import uuid
from datetime import datetime

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from fastapi import HTTPException
from open_webui.models.auths import Auths
from open_webui.models.automations import AutomationData, AutomationForm, AutomationRuns, Automations
from open_webui.models.chats import ChatForm, Chats
from open_webui.models.dana import DanaAgents, DanaProposals, DanaWorkflowDeliveries
from open_webui.models.users import Users
from open_webui.utils import dana_actions, dana_agent, dana_delegation, dana_workflows
from open_webui.utils.dana_context import AGENT, CHAT, acting_as
from open_webui.utils.dana_workflows import WorkflowError, schedule_to_rrule


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    async def dana_model(app, request, user):
        return {'id': 'dana'}

    monkeypatch.setattr(dana_actions, 'emit', nothing)
    monkeypatch.setattr(dana_delegation, '_dana_model', dana_model)


async def new_user(tz='Asia/Tehran'):
    user = await Auths.insert_new_auth(f'{uuid.uuid4()}@test.local', 'x', 'Tester', role='user')
    await Users.update_user_by_id(user.id, {'timezone': tz})
    return await Users.get_user_by_id(user.id)


def fake_request(headers=None):
    return types.SimpleNamespace(
        app=types.SimpleNamespace(state=types.SimpleNamespace(redis=None, MODELS={'dana': {}})), headers=headers or {}
    )


async def settle():
    """Let background work (runs, deliveries) finish."""
    for _ in range(5):
        await asyncio.sleep(0)
        if dana_workflows._background:
            await asyncio.gather(*list(dana_workflows._background), return_exceptions=True)


DAILY = {'type': 'daily', 'at': '08:00'}


async def make_workflow(user, name='Morning digest', objective='Send a short news digest', schedule=DAILY, **kw):
    with acting_as(AGENT):
        return await dana_workflows.create(fake_request(), user.id, name=name, objective=objective, schedule=schedule, **kw)


def test_plain_schedules_become_rrules_in_local_time():
    now = datetime(2026, 12, 9, 10, 0)
    assert schedule_to_rrule(DAILY, 'Asia/Tehran', now) == 'DTSTART:20261209T080000\nRRULE:FREQ=DAILY'
    assert (
        schedule_to_rrule({'type': 'weekly', 'days': ['sa', 'Tue'], 'at': '18:30'}, 'Asia/Tehran', now)
        == 'DTSTART:20261209T183000\nRRULE:FREQ=WEEKLY;BYDAY=SA,TU'
    )
    # "once" later today stays today; a time already gone today moves to tomorrow.
    assert schedule_to_rrule({'type': 'once', 'at': '11:15'}, None, now) == 'DTSTART:20261209T111500\nRRULE:FREQ=DAILY;COUNT=1'
    assert schedule_to_rrule({'type': 'once', 'at': '07:00'}, None, now) == 'DTSTART:20261210T070000\nRRULE:FREQ=DAILY;COUNT=1'
    assert schedule_to_rrule({'type': 'monthly', 'day_of_month': 1, 'at': '9'}, None, now).endswith('FREQ=MONTHLY;BYMONTHDAY=1')
    assert schedule_to_rrule({'type': 'hourly', 'interval': 2}, None, now) == 'RRULE:FREQ=HOURLY;INTERVAL=2'
    assert schedule_to_rrule({'type': 'daily', 'at': '08:00', 'count': 5}, None, now).endswith('FREQ=DAILY;COUNT=5')
    assert 'UNTIL=20270101T235959' in schedule_to_rrule({'type': 'daily', 'at': '08:00', 'end_date': '2027-01-01'}, None, now)
    for bad in ({'type': 'weekly', 'at': '08:00'}, {'type': 'daily', 'at': '25:00'}, {'type': 'yearly'}, None):
        with pytest.raises(WorkflowError):
            schedule_to_rrule(bad, None, now)
    with pytest.raises(WorkflowError):
        schedule_to_rrule({'type': 'once', 'at': '07:00', 'start_date': '2026-12-09'}, None, now)


def test_only_the_agent_creates_its_workflows_and_they_are_confirmed_from_what_was_stored():
    async def go():
        user = await new_user()
        with pytest.raises(PermissionError):
            await dana_workflows.create(fake_request(), user.id, name='x', objective='y', schedule=DAILY)
        with acting_as(CHAT), pytest.raises(PermissionError):
            await dana_workflows.create(fake_request(), user.id, name='x', objective='y', schedule=DAILY)

        made = await make_workflow(user, tools=['tasks'])
        stored = await Automations.get_by_id(made['id'])
        assert stored.meta['dana_scope'] == 'agent' and stored.data['action']['model_id'] == 'dana'
        assert (rule := stored.data['triggers'][0]['rrule']).endswith('RRULE:FREQ=DAILY') and 'T080000' in rule
        assert made['status'] == 'active' and made['schedule_text'] == 'every day at 08:00'
        assert made['timezone'] == 'Asia/Tehran' and made['next_runs_local'][0].endswith('08:00+03:30')
        assert made['tools'] == ['tasks'] and 'Send a short news digest' in stored.data['action']['prompt']
        assert made['deliver'] == 'conversation'
        # Tools the account may not use (web search is off here) are refused, with what is available.
        with pytest.raises(WorkflowError) as e:
            await make_workflow(user, name='Other', objective='Search things', tools=['web_search'])
        assert 'not allowed' in str(e.value) and 'tasks' in str(e.value) and 'web_search' not in str(e.value).split('Available:')[1]
        with pytest.raises(WorkflowError):
            await make_workflow(user, name='Other', objective='Search things', tools=['teleport'])

        with acting_as(AGENT):
            with pytest.raises(WorkflowError):
                await dana_workflows.create(
                    fake_request(), user.id, name='Hi', objective='Greet {{name}}', schedule=DAILY
                )

    run(go())


def test_the_same_workflow_is_not_made_twice():
    async def go():
        user = await new_user()
        first = await make_workflow(user)
        again = await make_workflow(user, name='morning  DIGEST!')
        assert again['duplicate_of']['id'] == first['id']
        similar = await make_workflow(user, name='News', objective='Send a short news digest.')
        assert similar['duplicate_of']['id'] == first['id']
        different = await make_workflow(user, name='Prices', objective='Check gold prices', schedule={'type': 'hourly'})
        assert 'id' in different
        forced = await make_workflow(user, name='Morning digest', confirm_new=True)
        assert forced['id'] != first['id']
        # Another person's workflow is not a duplicate of mine.
        other = await new_user()
        assert 'id' in await make_workflow(other)

    run(go())


def test_change_pause_resume_stop_and_run_the_same_workflow():
    async def go():
        user = await new_user()
        made = await make_workflow(user)
        moved = await dana_workflows.update(user.id, made['id'], schedule={'type': 'daily', 'at': '09:00'})
        assert moved['id'] == made['id'] and moved['schedule_text'] == 'every day at 09:00'
        assert len(await dana_workflows.list_rows(user.id)) == 1

        assert (await dana_workflows.pause(user.id, made['id']))['status'] == 'paused'
        assert (await dana_workflows.resume(user.id, made['id']))['status'] == 'active'
        stopped = await dana_workflows.stop(user.id, made['id'])
        assert stopped['status'] == 'ended' and stopped['next_run_at'] is None
        assert [w['id'] for w in await dana_workflows.views(await dana_workflows.list_rows(user.id, 'ended'))] == [made['id']]
        with pytest.raises(WorkflowError):
            await dana_workflows.run_now(fake_request().app, user.id, made['id'])
        assert (await dana_workflows.resume(user.id, made['id']))['status'] == 'active'

        started = []

        async def fake_execute(app, automation, variables=None):
            started.append(automation.id)

        import open_webui.utils.automations as automations_utils

        original = automations_utils.execute_automation
        automations_utils.execute_automation = fake_execute
        try:
            result = await dana_workflows.run_now(fake_request().app, user.id, made['id'])
            await settle()
        finally:
            automations_utils.execute_automation = original
        assert result['run_started'] and started == [made['id']]

        # Someone else's id looks missing.
        other = await new_user()
        for fn in (dana_workflows.pause, dana_workflows.resume, dana_workflows.stop):
            with pytest.raises(LookupError):
                await fn(other.id, made['id'])
        with pytest.raises(LookupError):
            await dana_workflows.update(other.id, made['id'], name='mine now')

    run(go())


def test_the_tools_speak_plain_fields():
    from open_webui.tools import dana_workflow_tools as tools

    async def go():
        user = await new_user()
        user_dict = {'id': user.id}
        with acting_as(AGENT):
            made = json.loads(
                await tools.create_workflow(
                    'Gold price', 'Tell me the gold price', {'type': 'weekly', 'days': ['sa'], 'at': '10:00'},
                    __request__=fake_request(), __user__=user_dict, __metadata__={'chat_id': 'c1'},
                )
            )
            assert made['schedule_text'] == 'every week on Sat at 10:00'
            found = json.loads(await tools.find_workflows('gold', __user__=user_dict))
            assert [w['id'] for w in found] == [made['id']]
            bad = json.loads(await tools.update_workflow(made['id'], schedule={'type': 'weekly'}, __user__=user_dict))
            assert 'error' in bad
            missing = json.loads(await tools.pause_workflow('nope', __user__=user_dict))
            assert 'find_workflows' in missing['error']
            stopped = json.loads(await tools.stop_workflow(made['id'], __user__=user_dict))
            assert stopped['status'] == 'ended'
        with acting_as(CHAT):
            refused = json.loads(
                await tools.create_workflow('x', 'y', DAILY, __request__=fake_request(), __user__=user_dict)
            )
            assert 'error' in refused

    run(go())


def test_the_generic_automation_routes_are_closed_to_agent_workflows():
    from open_webui.routers import automations as router

    async def go():
        user = await new_user()
        made = await make_workflow(user)
        for permission in ('read', 'write'):
            with pytest.raises(HTTPException) as e:
                await router.get_accessible_automation(made['id'], user, permission, None)
            assert e.value.status_code == 404

        chat_form = AutomationForm(name='c', data=AutomationData(action={'type': 'prompt', 'prompt': 'p', 'model_id': 'gemini'}))
        from open_webui.utils import dana_scope

        dana_scope.check_create(chat_form)  # a Chat automation is fine
        for form in (
            AutomationForm(name='c', data=AutomationData(action={'type': 'prompt', 'prompt': 'p', 'model_id': 'dana'})),
            AutomationForm(name='c', data=AutomationData(action={'type': 'prompt', 'prompt': 'p', 'model_id': 'gemini'}), meta={'dana_scope': 'agent'}),
        ):
            with pytest.raises(HTTPException) as e:
                dana_scope.check_create(form)
            assert e.value.status_code == 400
            with acting_as(CHAT), pytest.raises(HTTPException):
                dana_scope.check_create(form)

        # The Chat list never shows them.
        listed = await Automations.search_automations(user_id=user.id, scope='chat')
        assert made['id'] not in {a.id for a in listed.items}

    run(go())


async def run_chat_for(user, text='Headlines: rain in Tehran.'):
    return await Chats.insert_new_chat(
        str(uuid.uuid4()),
        user.id,
        ChatForm(
            chat={
                'title': 'run',
                'history': {
                    'currentId': 'a1',
                    'messages': {
                        'u1': {'id': 'u1', 'role': 'user', 'content': 'go', 'parentId': None, 'childrenIds': ['a1']},
                        'a1': {'id': 'a1', 'role': 'assistant', 'content': text, 'parentId': 'u1', 'childrenIds': [], 'done': True},
                    },
                },
            }
        ),
    )


async def delivered(run_id):
    return (await DanaWorkflowDeliveries.get_by_run_ids([run_id]))[run_id]


def test_results_come_back_to_the_agents_conversation_once():
    async def go():
        user = await new_user()
        made = await make_workflow(user)
        automation = await Automations.get_by_id(made['id'])
        run_chat = await run_chat_for(user)
        ok = await AutomationRuns.insert(automation.id, 'success', chat_id=run_chat.id)
        await dana_workflows.after_run(fake_request().app, automation.id, ok)
        await settle()
        first = await delivered(ok.id)
        assert first.card_status == 'posted' and first.push_status == 'no_device'
        assert first.summary == 'Headlines: rain in Tehran.' and first.destination == 'conversation'
        # Recording the same run again, or delivering it again, changes nothing.
        await dana_workflows.after_run(fake_request().app, automation.id, ok)
        await settle()
        assert await dana_workflows.deliver(fake_request().app, first.id) is None
        assert (await delivered(ok.id)).card_message_id == first.card_message_id

        primary = (await DanaAgents.get(user.id)).primary_chat_id
        assert first.card_chat_id == primary
        card = await Chats.get_message_by_id_and_message_id(primary, first.card_message_id)
        assert card['role'] == 'assistant' and card['content'] == 'Headlines: rain in Tehran.'
        assert card['meta']['dana']['workflow_result']['run_chat_id'] == run_chat.id

        failed = await AutomationRuns.insert(automation.id, 'error', error='Search is down')
        await dana_workflows.after_run(fake_request().app, automation.id, failed)
        await settle()
        second = await delivered(failed.id)
        card2 = await Chats.get_message_by_id_and_message_id(primary, second.card_message_id)
        assert card2['parentId'] == first.card_message_id  # appended after the first card
        assert card2['meta']['dana']['workflow_result']['status'] == 'error'

        runs = await dana_workflows.run_views(automation.id)
        assert [r['status'] for r in runs] == ['error', 'success']
        assert runs[1]['delivery'] == {'card_status': 'posted', 'push_status': 'no_device'}
        listed = (await dana_workflows.views([automation]))[0]
        assert listed['failing'] is True and listed['last_run']['summary'] == 'Search is down'

        # A Chat automation gets no card and no delivery row.
        chat_automation = await Automations.insert(user.id, AutomationForm(name='c', data=AutomationData(action={'type': 'prompt', 'prompt': 'p', 'model_id': 'gemini'})), None)
        chat_run = await AutomationRuns.insert(chat_automation.id, 'success')
        await dana_workflows.after_run(fake_request().app, chat_automation.id, chat_run)
        await settle()
        assert (await DanaWorkflowDeliveries.get_by_run_ids([chat_run.id])) == {}

    run(go())


def test_renaming_the_agent_or_changing_its_model_keeps_the_workflows():
    async def go():
        user = await new_user()
        made = await make_workflow(user)
        await DanaAgents.get_or_create(user.id)
        await DanaAgents.update(user.id, {'name': 'Nilufar', 'base_model_id': 'gpt-6.2-astra'})
        rows = await dana_workflows.list_rows(user.id)
        assert [r.id for r in rows] == [made['id']] and rows[0].data['action']['model_id'] == 'dana'

    run(go())


def test_the_ongoing_work_routes(monkeypatch):
    from open_webui.routers import automations as automations_router
    from open_webui.routers import dana as dana_router

    async def allowed(request, user):
        return None

    monkeypatch.setattr(automations_router, 'check_automations_permission', allowed)

    async def go():
        user = await new_user()
        other = await new_user()
        made = await make_workflow(user)
        request = fake_request()
        listed = await dana_router.list_workflows(request, 'active', user)
        assert [w['id'] for w in listed] == [made['id']]
        assert await dana_router.list_workflows(request, 'all', other) == []
        paused = await dana_router.act_on_workflow(made['id'], 'pause', request, user)
        assert paused['status'] == 'paused'
        with pytest.raises(HTTPException) as e:
            await dana_router.act_on_workflow(made['id'], 'stop', request, other)
        assert e.value.status_code == 404
        with pytest.raises(HTTPException):
            await dana_router.list_workflow_runs(made['id'], request, 10, other)
        assert await dana_router.list_workflow_runs(made['id'], request, 10, user) == []

    run(go())


def test_run_outcome_comes_from_the_proposals_current_state_not_the_stored_summary():
    assert dana_workflows.run_outcome([]) is None
    assert dana_workflows.run_outcome(['applied', 'pending']) == 'awaiting_approval'
    assert dana_workflows.run_outcome(['applied', 'partial']) == 'failed'
    assert dana_workflows.run_outcome(['rejected', 'applied']) == 'rejected'
    assert dana_workflows.run_outcome(['expired']) == 'expired'
    assert dana_workflows.run_outcome(['applied']) == 'approved'


def test_a_finished_run_that_asked_for_approval_never_keeps_its_stale_summary():
    async def go():
        user = await new_user()
        made = await make_workflow(user)
        automation = await Automations.get_by_id(made['id'])
        run_chat = await run_chat_for(user)
        ran = await AutomationRuns.insert(automation.id, 'success', chat_id=run_chat.id)
        await dana_workflows.after_run(fake_request().app, automation.id, ran)
        await settle()
        before = (await dana_workflows.views([await Automations.get_by_id(automation.id)]))[0]
        assert before['last_run']['outcome'] is None and before['last_run']['summary']  # the stored text, nothing pending
        proposal = await DanaProposals.create(user.id, 'Send Telegram message', [{'id': 'a', 'kind': 'integration_call', 'status': 'proposed'}], chat_id=run_chat.id)

        async def last():
            return (await dana_workflows.views([await Automations.get_by_id(automation.id)]))[0]

        waiting = await last()
        assert waiting['approvals_waiting'] == 1
        assert waiting['last_run']['outcome'] == 'awaiting_approval' and waiting['last_run']['summary'] == ''

        await DanaProposals.save(proposal.id, user.id, items=[{'id': 'a', 'kind': 'integration_call', 'status': 'skipped'}], status='rejected')
        rejected = await last()
        assert rejected['approvals_waiting'] == 0
        assert rejected['last_run']['outcome'] == 'rejected' and rejected['last_run']['summary'] == ''

        await DanaProposals.save(proposal.id, user.id, items=[{'id': 'a', 'kind': 'integration_call', 'status': 'done'}], status='applied')
        assert (await last())['last_run']['outcome'] == 'approved'

    run(go())
