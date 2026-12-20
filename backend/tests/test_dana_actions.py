"""Dana tasks and proposals: nothing is written before approval, only approved items are applied (once),
partial failures are reported per item and retried alone, and one user can never reach another's data.

Needs the app (imports open_webui and its database): run inside the Open WebUI image with a throwaway
DATABASE_URL, e.g. sqlite:////tmp/dana-test.db (migrations run on import and create the tables).
"""

import asyncio
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import open_webui.config  # noqa: F401  (runs the migrations that create the tables)
from open_webui.models.calendar import CalendarEventForm, CalendarEvents, Calendars
from open_webui.models.dana import DanaProposals, DanaTasks
from open_webui.utils import dana_actions
from open_webui.utils.dana_actions import ProposalError

NS = 1_000_000_000
TZ = 'Asia/Tehran'


def run(coro):
    return asyncio.run(coro)


def ns(text: str, tz: str = TZ) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(tz)).timestamp()) * NS


def new_user() -> str:
    return f'user-{uuid.uuid4()}'


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    """No socket or inbox side effects unless a test asks for them."""
    sent = []

    async def emit(user_id, kind, data=None):
        sent.append((user_id, kind, data))

    async def nothing(*args, **kwargs):
        return None

    monkeypatch.setattr(dana_actions, 'emit', emit)
    monkeypatch.setattr(dana_actions, 'notify_inbox', nothing)
    monkeypatch.setattr(dana_actions, 'mark_approval_read', nothing)
    return sent


async def add_event(user_id, title, start, end=None, rrule=None):
    calendar_id = await dana_actions.default_calendar_id(user_id)
    if not calendar_id:
        calendar_id = (await Calendars.get_or_create_defaults(user_id))[0].id
    return await CalendarEvents.insert_new_event(
        user_id,
        CalendarEventForm(
            calendar_id=calendar_id,
            title=title,
            start_at=ns(start),
            end_at=ns(end) if end else None,
            rrule=rrule,
            meta={'alert_minutes': 10},
        ),
    )


ITEMS = [
    {'kind': 'task', 'title': 'Send the budget to Sara', 'due': '2026-12-14'},
    {'kind': 'task', 'title': 'Book the venue'},
    {'kind': 'event_create', 'title': 'Review meeting', 'start': '2026-12-15 10:00', 'repeat': 'FREQ=WEEKLY;BYDAY=TU'},
]


# Proposing writes nothing


def test_proposal_writes_nothing_and_shows_local_times():
    async def go():
        user = new_user()
        await Calendars.get_or_create_defaults(user)
        proposal = await dana_actions.create_proposal(user, TZ, 'Follow-ups', ITEMS, chat_id='chat-1')
        return user, proposal, await DanaTasks.get_by_user(user)

    user, proposal, tasks = run(go())
    assert tasks == [] and proposal.status == 'pending' and proposal.time_zone == TZ
    assert [i['status'] for i in proposal.items] == ['proposed'] * 3
    event = proposal.items[2]['show']
    assert event['start'] == '2026-12-15 10:00' and event['end'] == '2026-12-15 11:00'
    assert event['next'] == ['2026-12-15 10:00', '2026-12-22 10:00', '2026-12-29 10:00']
    assert proposal.items[0]['show']['due'] == '2026-12-14 23:59'


def test_one_bad_item_rejects_the_whole_proposal_with_every_reason():
    async def go():
        user = new_user()
        await Calendars.get_or_create_defaults(user)
        bad = [
            {'kind': 'task', 'title': ''},
            {'kind': 'event_create', 'title': 'x', 'start': 'next tuesday'},
            {'kind': 'event_create', 'title': 'x', 'start': '2026-12-15 10:00', 'repeat': 'FREQ=HOURLY'},
            {'kind': 'task', 'title': 'fine'},
        ]
        with pytest.raises(ProposalError) as error:
            await dana_actions.create_proposal(user, TZ, 't', bad)
        return user, str(error.value)

    user, message = run(go())
    assert 'item 1' in message and 'item 2' in message and 'item 3' in message and 'item 4' not in message
    assert run(DanaProposals.get_by_user(user)) == []


# Approving applies only what was ticked, once


def test_only_selected_items_are_applied_and_the_rest_skipped():
    async def go():
        user = new_user()
        await Calendars.get_or_create_defaults(user)
        proposal = await dana_actions.create_proposal(user, TZ, 'Follow-ups', ITEMS, chat_id='chat-1')
        chosen = [proposal.items[0]['id'], proposal.items[2]['id']]
        applied = await dana_actions.apply_proposal(user, proposal.id, chosen)
        events = await CalendarEvents.get_events_by_range(user, ns('2026-12-01 00:00'), ns('2027-01-01 00:00'))
        return applied, await DanaTasks.get_by_user(user), events

    applied, tasks, events = run(go())
    assert [i['status'] for i in applied.items] == ['done', 'skipped', 'done']
    assert applied.status == 'applied'
    assert [t.title for t in tasks] == ['Send the budget to Sara']
    assert tasks[0].due_at == ns('2026-12-14 23:59') and tasks[0].source_chat_id == 'chat-1'
    assert [(e.title, e.rrule) for e in events] == [('Review meeting', 'FREQ=WEEKLY;BYDAY=TU')]


def test_a_finished_proposal_cannot_be_applied_again():
    async def go():
        user = new_user()
        proposal = await dana_actions.create_proposal(user, TZ, 't', ITEMS[:1])
        await dana_actions.apply_proposal(user, proposal.id, None)
        with pytest.raises(ProposalError):
            await dana_actions.apply_proposal(user, proposal.id, None)
        return await DanaTasks.get_by_user(user)

    assert len(run(go())) == 1


def test_two_devices_approving_at_once_apply_once():
    async def go():
        user = new_user()
        proposal = await dana_actions.create_proposal(user, TZ, 't', ITEMS[:2])
        results = await asyncio.gather(
            dana_actions.apply_proposal(user, proposal.id, None),
            dana_actions.apply_proposal(user, proposal.id, None),
            return_exceptions=True,
        )
        return results, await DanaTasks.get_by_user(user)

    results, tasks = run(go())
    assert sum(isinstance(r, ProposalError) for r in results) == 1
    assert len(tasks) == 2


def test_a_task_is_never_created_twice_for_the_same_item():
    async def go():
        user = new_user()
        first = await DanaTasks.create(user, 'x', origin_key='p1:item1')
        again = await DanaTasks.create(user, 'x', origin_key='p1:item1')
        return first, again, await DanaTasks.get_by_user(user)

    first, again, tasks = run(go())
    assert first.id == again.id and len(tasks) == 1


# Partial failure


def test_failures_are_reported_per_item_and_retry_runs_only_those(monkeypatch):
    async def go():
        user = new_user()
        await Calendars.get_or_create_defaults(user)
        proposal = await dana_actions.create_proposal(user, TZ, 't', ITEMS)

        original = CalendarEvents.insert_new_event
        calls = []

        async def broken(*args, **kwargs):
            calls.append(1)
            raise RuntimeError('database is locked')

        monkeypatch.setattr(CalendarEvents, 'insert_new_event', broken)
        first = await dana_actions.apply_proposal(user, proposal.id, None)
        monkeypatch.setattr(CalendarEvents, 'insert_new_event', original)
        retried = await dana_actions.apply_proposal(user, proposal.id, None)
        return first, retried, await DanaTasks.get_by_user(user)

    first, retried, tasks = run(go())
    assert [i['status'] for i in first.items] == ['done', 'done', 'failed']
    assert first.status == 'partial' and 'RuntimeError' in first.items[2]['error']
    assert [i['status'] for i in retried.items] == ['done', 'done', 'done'] and retried.status == 'applied'
    assert len(tasks) == 2  # the tasks that succeeded the first time were not created again


def test_rejecting_skips_everything():
    async def go():
        user = new_user()
        proposal = await dana_actions.create_proposal(user, TZ, 't', ITEMS[:2])
        rejected = await dana_actions.reject_proposal(user, proposal.id)
        return rejected, await DanaTasks.get_by_user(user)

    rejected, tasks = run(go())
    assert rejected.status == 'rejected' and tasks == []


# Calendar changes


def test_moving_an_event_keeps_its_length_and_shows_before_and_after():
    async def go():
        user = new_user()
        event = await add_event(user, 'Standup', '2026-12-15 09:00', '2026-12-15 09:30')
        proposal = await dana_actions.create_proposal(
            user, TZ, 't', [{'kind': 'event_update', 'event_id': event.id, 'start': '2026-12-15 11:00'}]
        )
        await dana_actions.apply_proposal(user, proposal.id, None)
        return proposal, await CalendarEvents.get_event_by_id(event.id)

    proposal, moved = run(go())
    show = proposal.items[0]['show']
    assert show['before']['start'] == '2026-12-15 09:00' and show['start'] == '2026-12-15 11:00'
    assert show['end'] == '2026-12-15 11:30'
    assert moved.start_at == ns('2026-12-15 11:00') and moved.end_at == ns('2026-12-15 11:30')


# Privacy between two people


def test_one_user_cannot_touch_another_users_events_or_proposals_or_tasks():
    async def go():
        alice, bob = new_user(), new_user()
        alice_event = await add_event(alice, 'Doctor', '2026-12-15 09:00', '2026-12-15 10:00')
        errors = []
        for kind in ('event_update', 'event_delete'):
            try:
                await dana_actions.create_proposal(
                    bob, TZ, 't', [{'kind': kind, 'event_id': alice_event.id, 'title': 'mine now'}]
                )
            except ProposalError as e:
                errors.append(str(e))
        proposal = await dana_actions.create_proposal(alice, TZ, 't', ITEMS[:1])
        try:
            await dana_actions.apply_proposal(bob, proposal.id, None)
            bob_applied = True
        except LookupError:
            bob_applied = False
        task = await DanaTasks.create(alice, 'private')
        return (
            errors,
            bob_applied,
            await DanaProposals.get_by_id_and_user(proposal.id, bob),
            await DanaTasks.get_by_id_and_user(task.id, bob),
            await DanaTasks.update_by_id_and_user(task.id, bob, {'status': 'done'}),
            await DanaTasks.delete_by_id_and_user(task.id, bob),
            await DanaTasks.get_by_user(bob),
            await CalendarEvents.get_event_by_id(alice_event.id),
        )

    errors, bob_applied, proposal, task, updated, deleted, bob_tasks, event = run(go())
    assert len(errors) == 2 and all('not found in your calendar' in e for e in errors)
    assert bob_applied is False and proposal is None and task is None and updated is None
    assert deleted is False and bob_tasks == [] and event.title == 'Doctor'


def test_api_routes_only_serve_the_signed_in_user():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from open_webui.routers import dana as dana_router
    from open_webui.utils.auth import get_verified_user

    class U:
        def __init__(self, id):
            self.id = id

    alice, bob = new_user(), new_user()
    current = {'user': U(alice)}
    app = FastAPI()
    app.include_router(dana_router.router, prefix='/api/v1/dana')
    app.dependency_overrides[get_verified_user] = lambda: current['user']
    client = TestClient(app)

    task = client.post('/api/v1/dana/tasks', json={'title': 'Alice task'}).json()
    proposal = run(dana_actions.create_proposal(alice, TZ, 't', ITEMS[:1]))
    current['user'] = U(bob)
    assert client.get('/api/v1/dana/tasks').json() == []
    assert client.patch(f'/api/v1/dana/tasks/{task["id"]}', json={'status': 'done'}).status_code == 404
    assert client.delete(f'/api/v1/dana/tasks/{task["id"]}').status_code == 404
    assert client.get(f'/api/v1/dana/proposals/{proposal.id}').status_code == 404
    assert client.post(f'/api/v1/dana/proposals/{proposal.id}/apply', json={}).status_code == 404
    assert client.post(f'/api/v1/dana/proposals/{proposal.id}/reject').status_code == 404
    current['user'] = U(alice)
    assert client.post(f'/api/v1/dana/proposals/{proposal.id}/apply', json={}).json()['status'] == 'applied'
    assert len(client.get('/api/v1/dana/tasks').json()) == 2


# Free time


def test_free_slots_skip_busy_and_repeating_events_in_the_users_zone():
    async def go():
        user = new_user()
        await add_event(user, 'Daily standup', '2026-12-01 09:00', '2026-12-01 09:30', rrule='FREQ=DAILY')
        await add_event(user, 'Lunch', '2026-12-15 12:00', '2026-12-15 13:00')
        return await dana_actions.free_slots(
            user, TZ, duration_minutes=60, start='2026-12-15', end='2026-12-15', day_start='09:00', day_end='14:00'
        )

    result = run(go())
    assert result['time_zone'] == TZ
    assert [(s['start'], s['end']) for s in result['slots']] == [
        ('2026-12-15 09:30', '2026-12-15 12:00'),
        ('2026-12-15 13:00', '2026-12-15 14:00'),
    ]


def test_free_slots_respect_working_days():
    async def go():
        return await dana_actions.free_slots(
            new_user(), TZ, duration_minutes=30, start='2026-12-17', end='2026-12-19', days='SA,SU,MO,TU,WE'
        )

    days = {s['start'][:10] for s in run(go())['slots']}
    assert days == {'2026-12-19'}  # Thu 17 and Fri 18 are off; Sat 19 is a working day


# The tools the model sees


def test_dana_tools_replace_direct_calendar_writes_only_when_turned_on():
    import inspect

    from open_webui.utils import tools

    source = inspect.getsource(tools.get_builtin_tools)
    assert "is_builtin_tool_enabled('dana', False)" in source
    assert '[list_calendars, search_calendar_events, find_free_slots]' in source


def test_propose_tool_returns_the_card_contents_and_saves_nothing():
    from open_webui.tools import builtin

    async def go():
        user = {'id': new_user(), 'role': 'user', 'timezone': TZ}
        await Calendars.get_or_create_defaults(user['id'])
        result = json.loads(
            await builtin.propose_actions(
                title='پیگیری‌ها', items=[builtin.DanaProposedItem(**i) for i in ITEMS], __user__=user, __chat_id__='c1'
            )
        )
        bad = json.loads(
            await builtin.propose_actions(title='x', items=[{'kind': 'event_delete', 'event_id': 'nope'}], __user__=user)
        )
        return result, bad, await DanaTasks.get_by_user(user['id'])

    result, bad, tasks = run(go())
    assert result['status'] == 'waiting_for_approval' and len(result['items']) == 3 and tasks == []
    assert bad['error'].startswith('Not proposed') and 'not found' in bad['error']


# Inbox


def test_inbox_shows_approval_then_result_only_to_the_owner(monkeypatch):
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.chats import ChatForm, Chats
    from open_webui.models.notifications import Notification
    from open_webui.models.users import Users
    from open_webui.utils.inbox import visible_clause
    from sqlalchemy import select

    monkeypatch.undo()  # this test wants the real inbox calls
    changed = []

    async def emit(user_id, kind, data=None):
        changed.append(kind)

    async def emit_changes(user_ids):
        changed.append(('inbox', tuple(user_ids)))

    monkeypatch.setattr(dana_actions, 'emit', emit)
    monkeypatch.setattr('open_webui.models.notifications.emit_changes', emit_changes)

    async def inbox(user):
        async with get_async_db_context() as db:
            rows = (await db.scalars(select(Notification).where(await visible_clause(user, db)))).all()
            return sorted((r.event_type, r.data.get('count', r.data.get('done')), r.read_at is not None) for r in rows)

    async def go():
        alice_id, bob_id = new_user(), new_user()
        alice = await Users.insert_new_user(alice_id, 'Alice', f'{alice_id}@example.com', role='user')
        bob = await Users.insert_new_user(bob_id, 'Bob', f'{bob_id}@example.com', role='user')
        chat_id = str(uuid.uuid4())
        await Chats.insert_new_chat(chat_id, alice_id, ChatForm(chat={'title': 'Notes'}))
        proposal = await dana_actions.create_proposal(alice_id, TZ, 'Follow-ups', ITEMS[:2], chat_id=chat_id)
        await dana_actions.after_create(proposal)
        waiting = await inbox(alice)
        await dana_actions.apply_proposal(alice_id, proposal.id, [proposal.items[0]['id']])
        return waiting, await inbox(alice), await inbox(bob)

    waiting, after, bob_sees = run(go())
    assert waiting == [('dana.approval_needed', 2, False)]
    assert after == [('dana.actions_done', 1, False), ('dana.approval_needed', 2, True)]
    assert bob_sees == []
    assert 'dana:tasks:changed' in changed and 'dana:proposal:changed' in changed


def test_an_interrupted_approval_never_creates_a_task_or_event_twice():
    async def go():
        user = new_user()
        await Calendars.get_or_create_defaults(user)
        proposal = await dana_actions.create_proposal(user, TZ, 't', ITEMS)
        applied = await dana_actions.apply_proposal(user, proposal.id, None)
        assert applied.status == 'applied'
        assert all(item['evidence'] and item['attempts'] for item in applied.items)
        # A crash right after the changes were made, before their outcome was saved: all left 'executing'.
        stuck = [{**item, 'status': 'executing'} for item in applied.items]
        await DanaProposals.save(proposal.id, user, items=stuck, status='partial')
        again = await dana_actions.apply_proposal(user, proposal.id, None)
        # Dana's own changes are found again instead of being made twice.
        assert again.status == 'applied' and [i['status'] for i in again.items] == ['done', 'done', 'done']
        assert again.items[2]['result']['event_id'] == applied.items[2]['result']['event_id']
        from sqlalchemy import select

        from open_webui.internal.db import get_async_db_context
        from open_webui.models.calendar import CalendarEvent

        async with get_async_db_context() as db:
            events = (await db.execute(select(CalendarEvent.id).where(CalendarEvent.user_id == user))).all()
        return await DanaTasks.get_by_user(user), events, again

    tasks, events, again = run(go())
    assert len(tasks) == 2 and len(events) == 1
