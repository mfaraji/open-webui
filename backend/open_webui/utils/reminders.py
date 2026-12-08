"""Phone (Web Push) delivery of calendar reminders, run from the scheduler loop.

Upstream's in-app calendar alert (`_check_calendar_alerts`) marks an event alerted by its first start time, so a
repeating event only ever alerts once. This pass is separate and per occurrence: every occurrence of every event
gets one push at `start - alert_minutes`, at most once (a unique delivery key in the database, so restarts and
extra workers cannot repeat it), and still goes out after a restart if the server was down at alert time but
returns within LATE_GRACE of the occurrence.
"""

import asyncio
import datetime as dt
import logging
import time
from typing import Optional

from open_webui.internal.db import get_async_db
from open_webui.models.calendar import CalendarEvent, CalendarEventModel
from open_webui.models.push import PushDeliveries
from open_webui.models.users import User as UserRow
from open_webui.models.users import Users
from open_webui.utils import webpush
from open_webui.utils.push_notify import notify_user, reminder_text, user_language
from open_webui.utils.recurrence import _resolve_tz
from sqlalchemy import and_, or_, select

log = logging.getLogger(__name__)

NS = 1_000_000_000
DEFAULT_ALERT_MINUTES = 10
MAX_ALERT_MINUTES = 7 * 24 * 60
# How late an occurrence's push may still go out (server down or busy at alert time).
LATE_GRACE_NS = 15 * 60 * NS

_last_housekeeping = 0.0
_running: Optional[asyncio.Task] = None


def alert_minutes_of(event: CalendarEventModel) -> Optional[int]:
    """Minutes before the occurrence to notify, or None for no notification (meta.alert_minutes < 0)."""
    value = (event.meta or {}).get('alert_minutes')
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return DEFAULT_ALERT_MINUTES
    if value < 0:
        return None
    return int(min(value, MAX_ALERT_MINUTES))


def due_occurrences(event: CalendarEventModel, tz: Optional[str], now_ns: int) -> list[int]:
    """Start times (ns) of this event's occurrences whose push is due now and not yet too late."""
    alert = alert_minutes_of(event)
    if alert is None:
        return []
    alert_ns = alert * 60 * NS
    # An occurrence is due when now is within [start - alert, start + LATE_GRACE].
    window_start, window_end = now_ns - LATE_GRACE_NS, now_ns + alert_ns + 1
    if event.rrule:
        from open_webui.utils.calendar import expand_recurring_event

        starts = [
            instance['start_at']
            for instance in expand_recurring_event(event.model_dump(), window_start, window_end, tz=tz, max_instances=50)
        ]
    else:
        starts = [event.start_at]
    return [start for start in starts if start - alert_ns <= now_ns <= start + LATE_GRACE_NS]


async def candidate_events(now_ns: int) -> list[tuple[CalendarEventModel, Optional[str]]]:
    upper = now_ns + MAX_ALERT_MINUTES * 60 * NS
    async with get_async_db() as db:
        rows = (
            await db.execute(
                select(CalendarEvent, UserRow.timezone)
                .outerjoin(UserRow, UserRow.id == CalendarEvent.user_id)
                .where(
                    CalendarEvent.is_cancelled == False,  # noqa: E712
                    or_(
                        and_(
                            or_(CalendarEvent.rrule.is_(None), CalendarEvent.rrule == ''),
                            CalendarEvent.start_at >= now_ns - LATE_GRACE_NS,
                            CalendarEvent.start_at <= upper,
                        ),
                        and_(CalendarEvent.rrule.is_not(None), CalendarEvent.rrule != '', CalendarEvent.start_at <= upper),
                    ),
                )
            )
        ).all()
    return [(CalendarEventModel.model_validate(event), tz) for event, tz in rows]


async def deliver_due_reminder_pushes(now_ns: Optional[int] = None) -> int:
    """Push every due reminder occurrence once. Returns how many deliveries were attempted."""
    global _last_housekeeping
    if not webpush.get_vapid_config():
        return 0
    now_ns = now_ns or time.time_ns()

    if time.monotonic() - _last_housekeeping > 300:
        _last_housekeeping = time.monotonic()
        await PushDeliveries.fail_stale()
        await PushDeliveries.prune()

    attempted = 0
    users = {}
    for event, tz in await candidate_events(now_ns):
        try:
            starts = due_occurrences(event, tz, now_ns)
        except Exception:
            log.exception('Reminder push: could not expand event %s', event.id)
            continue
        for start in starts:
            if event.user_id not in users:
                users[event.user_id] = await Users.get_user_by_id(event.user_id)
            user = users[event.user_id]
            if not user or user.role not in ('user', 'admin'):
                continue
            local = dt.datetime.fromtimestamp(start / NS, tz=_resolve_tz(tz))
            title, body = reminder_text(event.title, local, user_language(user), event.description)
            result = await notify_user(
                user,
                kind='reminder',
                dedupe_key=f'reminder:{event.id}:{start}',
                title=title,
                body=body,
                url='/calendar',
                tag=f'reminder-{event.id}',
                event_id=event.id,
                occurrence_at=start,
                log_title=event.title,
            )
            if result is not None:
                attempted += 1
    return attempted


def start_reminder_pushes() -> None:
    """Run one delivery pass in the background, unless the previous pass is still sending."""
    global _running
    if _running is not None and not _running.done():
        return

    async def run():
        try:
            await deliver_due_reminder_pushes()
        except Exception:
            log.exception('Scheduler: reminder push error')

    _running = asyncio.create_task(run())
