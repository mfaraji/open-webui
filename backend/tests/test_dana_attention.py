"""Needs attention: snooze, dismiss and restore.

Run with a throwaway DATABASE_URL (see test_dana_actions.py); migrations run on import.
"""

import asyncio
import functools
import time

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from fastapi import HTTPException
from open_webui.models.dana import DanaAttentionStates, DanaProposals
from open_webui.routers import dana as dana_router
from open_webui.utils import dana_actions, dana_attention

from test_dana_workflows import make_workflow, new_user

NS = 1_000_000_000


def asynchronous(fn):
    import inspect

    @functools.wraps(fn)
    def wrapper(**fixtures):
        return asyncio.run(fn(**fixtures))

    wrapper.__signature__ = inspect.signature(fn)
    return wrapper


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    monkeypatch.setattr(dana_actions, 'emit', nothing)


async def a_proposal(user):
    return await DanaProposals.create(user.id, 'Reply to Sam', [{'id': 'x', 'kind': 'task', 'status': 'proposed'}])


def test_snooze_presets_are_in_the_persons_own_time():
    # Sunday 2026-12-20 10:00 in Toronto (UTC-5) = 15:00 UTC.
    now = 1_797_778_800 * NS
    from datetime import datetime
    from zoneinfo import ZoneInfo

    def local(ns):
        return datetime.fromtimestamp(ns / NS, ZoneInfo('America/Toronto'))

    assert local(now).hour == 10 and local(now).weekday() == 6
    later = local(dana_attention.snooze_until('later_today', 'America/Toronto', now))
    assert (later.day, later.hour) == (20, 13)
    tomorrow = local(dana_attention.snooze_until('tomorrow_morning', 'America/Toronto', now))
    assert (tomorrow.day, tomorrow.hour, tomorrow.minute) == (21, 8, 0)
    week = local(dana_attention.snooze_until('next_week', 'America/Toronto', now))
    assert (week.weekday(), week.day, week.hour) == (0, 21, 8)  # the coming Monday
    with pytest.raises(dana_attention.AttentionError):
        dana_attention.snooze_until('someday', 'America/Toronto', now)
    # An unknown time zone falls back to UTC rather than failing.
    assert dana_attention.snooze_until('later_today', 'Not/AZone', now) == now + 3 * 3600 * NS


def test_next_week_on_a_monday_is_a_week_away():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    monday = int(datetime(2026, 12, 21, 9, 0, tzinfo=ZoneInfo('UTC')).timestamp()) * NS
    end = datetime.fromtimestamp(dana_attention.snooze_until('next_week', 'UTC', monday) / NS, ZoneInfo('UTC'))
    assert (end.day, end.month, end.hour) == (28, 12, 8)


@asynchronous
async def test_an_approval_can_be_snoozed_but_never_dismissed():
    user = await new_user()
    proposal = await a_proposal(user)
    key = f'approval:{proposal.id}'
    row = await dana_attention.snooze(user.id, key, 'tomorrow_morning', user.timezone)
    assert row.state == 'snoozed' and row.until > time.time_ns()
    with pytest.raises(dana_attention.AttentionError):
        await dana_attention.dismiss(user.id, key)
    # The proposal itself is untouched: still pending, still to be decided.
    assert (await DanaProposals.get_by_id_and_user(proposal.id, user.id)).status == 'pending'
    states = await dana_attention.states(user.id)
    assert [s['item_key'] for s in states] == [key] and states[0]['state'] == 'snoozed'


@asynchronous
async def test_snoozing_again_replaces_the_earlier_snooze_and_restore_clears_it():
    user = await new_user()
    key = f'approval:{(await a_proposal(user)).id}'
    first = await dana_attention.snooze(user.id, key, 'next_week', user.timezone)
    second = await dana_attention.snooze(user.id, key, 'later_today', user.timezone)
    assert second.until < first.until and len(await DanaAttentionStates.list(user.id)) == 1
    assert await dana_attention.restore(user.id, key) is True
    assert await dana_attention.states(user.id) == []
    assert await dana_attention.restore(user.id, key) is False


@asynchronous
async def test_failures_and_notices_can_be_dismissed_and_restored_for_30_days():
    user = await new_user()
    for key in ('notice:n-1', 'notice:n-2'):
        await dana_attention.dismiss(user.id, key)
    assert {s['item_key'] for s in await dana_attention.states(user.id)} == {'notice:n-1', 'notice:n-2'}
    # A dismissal older than the restore window is forgotten; a newer one stays restorable.
    old = int(time.time_ns() - 31 * 24 * 3600 * NS)
    async with __import__('open_webui.internal.db', fromlist=['x']).get_async_db_context() as db:
        from open_webui.models.dana import DanaAttentionState
        from sqlalchemy import update

        await db.execute(
            update(DanaAttentionState)
            .where(DanaAttentionState.user_id == user.id, DanaAttentionState.item_key == 'notice:n-1')
            .values(updated_at=old)
        )
        await db.commit()
    assert [s['item_key'] for s in await dana_attention.states(user.id)] == ['notice:n-2']


@asynchronous
async def test_a_snooze_that_ended_is_not_reported():
    user = await new_user()
    await DanaAttentionStates.put(user.id, 'notice:late', 'snoozed', time.time_ns() - NS)
    assert await dana_attention.states(user.id) == []


@asynchronous
async def test_a_workflow_failure_is_dismissed_per_run_so_a_new_failure_returns():
    user = await new_user()
    workflow = await make_workflow(user)
    first, second = f'workflow:{workflow["id"]}:run-1', f'workflow:{workflow["id"]}:run-2'
    await dana_attention.dismiss(user.id, first)
    keys = {s['item_key'] for s in await dana_attention.states(user.id)}
    assert first in keys and second not in keys


@asynchronous
async def test_bad_keys_and_other_peoples_items_are_refused():
    alice, bob = await new_user(), await new_user()
    proposal = await a_proposal(alice)
    for bad in ('', 'junk', 'task:1', 'approval:', 'x' * 300):
        with pytest.raises(dana_attention.AttentionError):
            await dana_attention.snooze(bob.id, bad, 'later_today', bob.timezone)
    with pytest.raises(LookupError):
        await dana_attention.snooze(bob.id, f'approval:{proposal.id}', 'later_today', bob.timezone)
    workflow = await make_workflow(alice)
    with pytest.raises(LookupError):
        await dana_attention.dismiss(bob.id, f'workflow:{workflow["id"]}:run-1')
    assert await dana_attention.states(bob.id) == []
    assert await dana_attention.states(alice.id) == []


@asynchronous
async def test_routes_map_errors_to_http_codes():
    user = await new_user()
    proposal = await a_proposal(user)
    ok = await dana_router.snooze_attention(
        dana_router.AttentionSnoozeForm(item_key=f'approval:{proposal.id}', preset='later_today'), user
    )
    assert ok['state'] == 'snoozed'
    with pytest.raises(HTTPException) as refused:
        await dana_router.dismiss_attention(dana_router.AttentionItemForm(item_key=f'approval:{proposal.id}'), user)
    assert refused.value.status_code == 400
    with pytest.raises(HTTPException) as missing:
        await dana_router.snooze_attention(
            dana_router.AttentionSnoozeForm(item_key='approval:nope', preset='later_today'), user
        )
    assert missing.value.status_code == 404
    listed = await dana_router.attention_states(user)
    assert listed['restore_days'] == 30 and len(listed['states']) == 1
    await dana_router.restore_attention(dana_router.AttentionItemForm(item_key=f'approval:{proposal.id}'), user)
    assert (await dana_router.attention_states(user))['states'] == []


# What an external call will do, and editing its text before it is sent


def test_effects_describe_a_recognised_call_from_the_request_alone():
    mail = dana_actions.effects_of(
        'send_message',
        {'to': 'a@example.com, b@example.com', 'cc': ['c@example.com'], 'subject': 'Invoice', 'body': 'Hi ' * 300},
    )
    assert mail['kind'] == 'message' and mail['verb'] == 'send'
    assert mail['recipients'] == ['a@example.com', 'b@example.com', 'c@example.com']
    assert mail['fields'] == ['subject', 'body'] and mail['editable'] == ['subject', 'body']
    assert len(mail['preview']) == dana_actions.PREVIEW_CHARS
    draft = dana_actions.effects_of('gmail_create_draft', {'body': 'x'})
    assert draft['verb'] == 'draft' and draft['recipients'] == []  # nobody is named, so nobody is shown
    event = dana_actions.effects_of('create_event', {'summary': 'Lunch', 'attendees': [{'email': 'a@example.com'}]})
    assert event['kind'] == 'calendar' and event['verb'] == 'create' and event['recipients'] == ['a@example.com']
    assert event['editable'] == ['summary']


def test_effects_are_left_out_for_tools_it_does_not_recognise():
    assert dana_actions.effects_of('apex_create_invoice', {'client': 'X', 'amount': 5}) is None
    assert dana_actions.effects_of('send_message', 'not a dict') is None
    assert dana_actions.effects_of('list_messages', {'q': 'x'}) is None  # a read has no verb we describe


async def a_send_proposal(user, **arguments):
    return await dana_actions.create_integration_proposal(
        user.id, 'UTC', server_id='gmail', server_name='Gmail', tool='send_message',
        arguments={'to': 'a@example.com', 'subject': 'Hi', 'body': 'Original', **arguments},
        workflow_name='Test', chat_id=None, message_id=None,
    )


@asynchronous
async def test_a_new_integration_proposal_carries_its_effects():
    user = await new_user()
    item = (await a_send_proposal(user)).items[0]
    assert item['show']['effects']['recipients'] == ['a@example.com']


@asynchronous
async def test_text_can_be_edited_before_approval_and_the_edit_is_what_is_sent(monkeypatch):
    from open_webui.utils import dana_workflows

    sent = []

    async def call_integration(user_id, server_id, tool, arguments):
        sent.append(arguments)
        return {'content': [{'type': 'text', 'text': '{"id": "m-1", "status": "sent"}'}]}

    monkeypatch.setattr(dana_workflows, 'call_integration', call_integration)
    user = await new_user()
    proposal = await a_send_proposal(user)
    item_id = proposal.items[0]['id']
    edited = await dana_actions.edit_item(user.id, proposal.id, item_id, {'body': 'Friendlier text'})
    item = edited.items[0]
    assert edited.status == 'pending' and item['edited'] is True
    assert item['apply']['arguments']['body'] == 'Friendlier text' and item['apply']['arguments']['to'] == 'a@example.com'
    assert 'Friendlier text' in item['show']['details'] and 'Original' not in item['show']['details']
    done = await dana_actions.apply_proposal(user.id, proposal.id, None)
    assert done.status == 'applied' and sent[0]['body'] == 'Friendlier text'


@asynchronous
async def test_only_existing_text_fields_can_be_edited_and_only_while_waiting():
    user = await new_user()
    proposal = await a_send_proposal(user)
    item_id = proposal.items[0]['id']
    for bad in ({'to': 'evil@example.com'}, {'bcc': 'x@example.com'}, {'body': 5}, {'body': 'x' * 20_001}, {}):
        with pytest.raises(dana_actions.ProposalError):
            await dana_actions.edit_item(user.id, proposal.id, item_id, bad)
    with pytest.raises(LookupError):
        await dana_actions.edit_item(user.id, proposal.id, 'nope', {'body': 'x'})
    # Every refusal left the proposal exactly as it was, waiting.
    unchanged = await DanaProposals.get_by_id_and_user(proposal.id, user.id)
    assert unchanged.status == 'pending' and unchanged.items[0]['apply']['arguments']['body'] == 'Original'
    await dana_actions.reject_proposal(user.id, proposal.id)
    with pytest.raises(dana_actions.ProposalError):
        await dana_actions.edit_item(user.id, proposal.id, item_id, {'body': 'late'})


@asynchronous
async def test_one_person_cannot_edit_anothers_proposal():
    alice, bob = await new_user(), await new_user()
    proposal = await a_send_proposal(alice)
    with pytest.raises(LookupError):
        await dana_actions.edit_item(bob.id, proposal.id, proposal.items[0]['id'], {'body': 'x'})
