"""Phone reminders: when an occurrence is due, once-only delivery, and the confirm-before-save tool flow.

Needs the app (imports open_webui and its database): run inside the Open WebUI image with a throwaway
DATABASE_URL, e.g. sqlite:////tmp/reminders-test.db (migrations run on import and create the tables).
"""

import asyncio
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from open_webui.models.calendar import CalendarEventModel
from open_webui.utils import push_notify, reminders, webpush

NS = 1_000_000_000
MIN = 60 * NS


def ns(text: str, tz: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(tz)).timestamp()) * NS


def event(start_at: int, rrule=None, alert=None, user_id='u1') -> CalendarEventModel:
    meta = {} if alert is None else {'alert_minutes': alert}
    return CalendarEventModel(
        id=str(uuid.uuid4()),
        calendar_id='c1',
        user_id=user_id,
        title='Take medicine',
        start_at=start_at,
        rrule=rrule,
        meta=meta,
        created_at=0,
        updated_at=0,
    )


# When an occurrence is due


def test_one_time_due_from_alert_until_grace_ends():
    now = ns('2026-12-08 09:00', 'UTC')
    assert reminders.due_occurrences(event(now + 5 * MIN, alert=10), None, now) == [now + 5 * MIN]
    assert reminders.due_occurrences(event(now + 20 * MIN, alert=10), None, now) == []
    assert reminders.due_occurrences(event(now - 10 * MIN, alert=0), None, now) == [now - 10 * MIN]
    assert reminders.due_occurrences(event(now - 20 * MIN, alert=0), None, now) == []


def test_default_alert_is_ten_minutes_and_negative_means_none():
    now = ns('2026-12-08 09:00', 'UTC')
    assert reminders.due_occurrences(event(now + 9 * MIN), None, now) == [now + 9 * MIN]
    assert reminders.due_occurrences(event(now + 1 * MIN, alert=-1), None, now) == []


def test_daily_repeat_fires_on_later_days_in_the_users_time_zone():
    first = ns('2026-12-01 09:00', 'Asia/Tehran')
    now = ns('2026-12-08 08:55', 'Asia/Tehran')
    due = reminders.due_occurrences(event(first, rrule='FREQ=DAILY', alert=10), 'Asia/Tehran', now)
    assert due == [ns('2026-12-08 09:00', 'Asia/Tehran')]


def test_weekly_repeat_is_not_due_on_other_days():
    first = ns('2026-12-07 18:00', 'America/Toronto')  # a Monday
    now = ns('2026-12-08 17:55', 'America/Toronto')  # Tuesday
    assert reminders.due_occurrences(event(first, rrule='FREQ=WEEKLY;BYDAY=MO', alert=10), 'America/Toronto', now) == []


def test_repeat_keeps_local_time_across_daylight_saving():
    first = ns('2027-03-10 09:00', 'America/Toronto')  # before DST starts on 2027-03-14
    now = ns('2027-03-15 08:55', 'America/Toronto')
    due = reminders.due_occurrences(event(first, rrule='FREQ=DAILY', alert=10), 'America/Toronto', now)
    assert due == [ns('2027-03-15 09:00', 'America/Toronto')]


def test_count_limit_ends_the_repeat():
    first = ns('2026-12-01 09:00', 'UTC')
    now = ns('2026-12-08 08:55', 'UTC')
    assert reminders.due_occurrences(event(first, rrule='FREQ=DAILY;COUNT=3', alert=10), 'UTC', now) == []


# Text


def test_persian_notification_text_uses_persian_digits():
    title, body = push_notify.reminder_text('دارو', datetime(2026, 12, 8, 9, 5, tzinfo=ZoneInfo('Asia/Tehran')), 'fa')
    assert title == 'دارو' and body == 'یادآوری · ساعت ۰۹:۰۵'


# Once-only delivery against the real tables


class FakeUser:
    def __init__(self, user_id):
        self.id = user_id
        self.settings = None


@pytest.fixture
def push_server(monkeypatch):
    sent = []

    async def fake_send(subscription, payload, **kwargs):
        sent.append((subscription['endpoint'], json.loads(payload)))
        if subscription['endpoint'].endswith('/gone'):
            return webpush.PushResult(False, 410, 'Push service answered 410: expired', gone=True)
        if subscription['endpoint'].endswith('/down'):
            return webpush.PushResult(False, 500, 'Push service answered 500')
        return webpush.PushResult(True, 201)

    monkeypatch.setattr(webpush, 'send', fake_send)
    monkeypatch.setattr(webpush, 'get_vapid_config', lambda: ('key', 'mailto:a@example.com'))
    return sent


P256DH = 'BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4'


async def subscribe(user_id, endpoint):
    from open_webui.models.push import PushSubscriptions

    await PushSubscriptions.upsert(user_id, endpoint, P256DH, 'BTBZMqHH6r4Tts7J_aSIgg', 'Test phone')


def test_each_occurrence_is_delivered_once(push_server):
    async def run():
        user = FakeUser(f'user-{uuid.uuid4()}')
        await subscribe(user.id, f'https://push.example/{uuid.uuid4()}')
        args = dict(kind='reminder', dedupe_key=f'reminder:e1:{uuid.uuid4()}', title='t', body='b')
        first = await push_notify.notify_user(user, **args)
        again = await push_notify.notify_user(user, **args)
        return first, again

    first, again = asyncio.run(run())
    assert first == {'status': 'sent', 'sent': 1, 'failed': 0}
    assert again is None
    assert len(push_server) == 1


def test_failures_are_logged_for_the_user_and_expired_devices_removed(push_server):
    from open_webui.models.push import PushDeliveries, PushSubscriptions

    async def run():
        user = FakeUser(f'user-{uuid.uuid4()}')
        await subscribe(user.id, 'https://push.example/x/gone')
        await subscribe(user.id, 'https://push.example/x/down')
        result = await push_notify.notify_user(user, kind='test', dedupe_key=f'test:{uuid.uuid4()}', title='t', body='b')
        return user, result, await PushDeliveries.get_by_user(user.id), await PushSubscriptions.get_by_user(user.id)

    user, result, deliveries, devices = asyncio.run(run())
    assert result == {'status': 'failed', 'sent': 0, 'failed': 2}
    assert deliveries[0].status == 'failed' and '410' in deliveries[0].error and '500' in deliveries[0].error
    assert [d.endpoint for d in devices] == ['https://push.example/x/down']


def test_no_device_is_recorded(push_server):
    from open_webui.models.push import PushDeliveries

    async def run():
        user = FakeUser(f'user-{uuid.uuid4()}')
        result = await push_notify.notify_user(user, kind='test', dedupe_key=f'test:{uuid.uuid4()}', title='t', body='b')
        return result, await PushDeliveries.get_by_user(user.id)

    result, deliveries = asyncio.run(run())
    assert result['status'] == 'no_device' and deliveries[0].status == 'no_device'


def test_users_only_see_their_own_devices_and_deliveries(push_server):
    from open_webui.models.push import PushDeliveries, PushSubscriptions

    async def run():
        a, b = FakeUser(f'a-{uuid.uuid4()}'), FakeUser(f'b-{uuid.uuid4()}')
        await subscribe(a.id, f'https://push.example/{uuid.uuid4()}')
        await push_notify.notify_user(a, kind='test', dedupe_key=f'test:{uuid.uuid4()}', title='t', body='b')
        removed_by_other = await PushSubscriptions.delete_by_endpoint(b.id, (await PushSubscriptions.get_by_user(a.id))[0].endpoint)
        return (
            await PushSubscriptions.get_by_user(b.id),
            await PushDeliveries.get_by_user(b.id),
            removed_by_other,
            len(await PushSubscriptions.get_by_user(a.id)),
        )

    devices, deliveries, removed_by_other, a_devices = asyncio.run(run())
    assert devices == [] and deliveries == [] and removed_by_other is False and a_devices == 1


# Confirm before save


def test_create_reminder_needs_a_confirmed_summary(monkeypatch):
    from open_webui.models.calendar import CalendarEvents, Calendars
    from open_webui.tools import builtin

    saved = []

    class Cal:
        id, user_id, is_default = 'cal-1', 'u1', True
        data = None

    async def calendars(user_id):
        return [Cal()]

    async def calendar(calendar_id):
        return Cal()

    async def insert(user_id, form):
        saved.append(form)
        return event(form.start_at, rrule=form.rrule, alert=form.meta['alert_minutes'])

    monkeypatch.setattr(Calendars, 'get_calendars_by_user', calendars)
    monkeypatch.setattr(Calendars, 'get_calendar_by_id', calendar)
    monkeypatch.setattr(CalendarEvents, 'insert_new_event', insert)
    user = {'id': 'u1', 'role': 'user', 'timezone': 'Asia/Tehran'}
    args = dict(title='دارو', start='2026-12-09 09:00', reminder_minutes=0, rrule='FREQ=DAILY')

    async def call(**extra):
        return json.loads(
            await builtin.manage_calendar_event('create', event=args, **extra, __request__=object(), __user__=user)
        )

    preview = asyncio.run(call())
    assert preview['status'] == 'needs_confirmation' and saved == []
    assert preview['summary']['time_zone'] == 'Asia/Tehran'
    assert preview['summary']['next_occurrences'] == ['2026-12-09 09:00', '2026-12-10 09:00', '2026-12-11 09:00']
    assert preview['summary']['repeat'] == 'FREQ=DAILY' and preview['summary']['notify'] == 'at the time'

    assert asyncio.run(call(confirmation_token='0000000000000000'))['status'] == 'needs_confirmation'
    assert saved == []

    args['start'] = '2026-12-09 10:00'  # changed after the summary: the old token no longer fits
    assert asyncio.run(call(confirmation_token=preview['confirmation_token']))['status'] == 'needs_confirmation'
    args['start'] = '2026-12-09 09:00'

    done = asyncio.run(call(confirmation_token=preview['confirmation_token']))
    assert done['status'] == 'success' and len(saved) == 1 and saved[0].rrule == 'FREQ=DAILY'


def test_too_frequent_repeat_is_refused():
    from open_webui.tools import builtin

    async def call():
        return json.loads(
            await builtin.manage_calendar_event(
                'create', event=dict(title='x', start='2026-12-09 09:00', rrule='FREQ=HOURLY'), __request__=object(),
                __user__={'id': 'u1', 'role': 'user', 'timezone': 'UTC'},
            )
        )

    from open_webui.models.calendar import Calendars

    class Cal:
        id, user_id, is_default = 'cal-1', 'u1', True
        data = None

    async def calendars(user_id):
        return [Cal()]

    async def calendar(calendar_id):
        return Cal()

    Calendars.get_calendars_by_user, original = calendars, Calendars.get_calendars_by_user
    Calendars.get_calendar_by_id, original_by_id = calendar, Calendars.get_calendar_by_id
    try:
        result = asyncio.run(call())
    finally:
        Calendars.get_calendars_by_user, Calendars.get_calendar_by_id = original, original_by_id
    assert 'Invalid repeat rule' in result['error']
