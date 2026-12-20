"""Needs attention: snooze, dismiss and restore.

The items live where they always did (proposals, workflow runs, inbox notices). This only remembers what
the person did with one, per item key `<kind>:<id>`:

- approvals: may be snoozed, never dismissed. An approval that is still pending always comes back;
- failed workflow runs (`workflow:<workflow id>:<run id>`) and notices (`notice:<id>`): may be snoozed or
  dismissed. A dismissal can be undone for RESTORE_DAYS, after which it is forgotten.
Snoozing uses presets, resolved here in the person's own time zone, so "tomorrow morning" is theirs.
"""

import logging
import time
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from open_webui.models.dana import DanaAttentionStateModel, DanaAttentionStates, DanaProposals

log = logging.getLogger(__name__)

NS = 1_000_000_000
RESTORE_DAYS = 30
SNOOZE_PRESETS = ('later_today', 'tomorrow_morning', 'next_week')
KINDS = ('approval', 'workflow', 'notice')
DISMISSIBLE = ('workflow', 'notice')
MORNING_HOUR = 8
LATER_TODAY_HOURS = 3
MAX_KEY = 200
FINISHED_SNOOZE_KEPT = 7 * 24 * 3600 * NS


class AttentionError(ValueError):
    """Something the person can fix; the message is returned as a 400."""


def _tz(name: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo(name) if name else ZoneInfo('UTC')
    except Exception:
        return ZoneInfo('UTC')


def parse_key(key: str) -> tuple[str, str]:
    key = str(key or '')
    kind, _, rest = key.partition(':')
    if len(key) > MAX_KEY or kind not in KINDS or not rest.strip():
        raise AttentionError('Unknown item')
    return kind, rest


def snooze_until(preset: str, timezone: Optional[str], now_ns: Optional[int] = None) -> int:
    """When a preset ends, as ns since the epoch. Later today: a few hours on. Tomorrow morning: 08:00 the next
    day. Next week: 08:00 on the coming Monday (a week out if today is Monday)."""
    if preset not in SNOOZE_PRESETS:
        raise AttentionError(f'preset must be one of {", ".join(SNOOZE_PRESETS)}')
    tz = _tz(timezone)
    now = datetime.fromtimestamp((now_ns if now_ns is not None else time.time_ns()) / NS, tz)
    if preset == 'later_today':
        end = now + timedelta(hours=LATER_TODAY_HOURS)
    elif preset == 'tomorrow_morning':
        end = (now + timedelta(days=1)).replace(hour=MORNING_HOUR, minute=0, second=0, microsecond=0)
    else:
        days = (7 - now.weekday()) % 7 or 7
        end = (now + timedelta(days=days)).replace(hour=MORNING_HOUR, minute=0, second=0, microsecond=0)
    return int(end.timestamp() * NS)


async def _check_owned(user_id: str, kind: str, rest: str) -> None:
    """An item the person does not own is the same as a missing one."""
    if kind == 'approval':
        if await DanaProposals.get_by_id_and_user(rest, user_id) is None:
            raise LookupError('Not found')
    elif kind == 'workflow':
        from open_webui.utils import dana_workflows

        workflow_id = rest.split(':', 1)[0]
        if await dana_workflows.get_workflow(user_id, workflow_id) is None:
            raise LookupError('Not found')


async def snooze(user_id: str, key: str, preset: str, timezone: Optional[str]) -> DanaAttentionStateModel:
    kind, rest = parse_key(key)
    await _check_owned(user_id, kind, rest)
    return await DanaAttentionStates.put(user_id, key, 'snoozed', snooze_until(preset, timezone))


async def dismiss(user_id: str, key: str) -> DanaAttentionStateModel:
    kind, rest = parse_key(key)
    if kind not in DISMISSIBLE:
        raise AttentionError('This waits for your decision, so it cannot be dismissed. Snooze it instead.')
    await _check_owned(user_id, kind, rest)
    return await DanaAttentionStates.put(user_id, key, 'dismissed', None)


async def restore(user_id: str, key: str) -> bool:
    parse_key(key)
    return await DanaAttentionStates.clear(user_id, key)


async def states(user_id: str, now_ns: Optional[int] = None) -> list[dict]:
    """The person's snoozes still running and dismissals still restorable; older ones are forgotten."""
    now = now_ns if now_ns is not None else time.time_ns()
    try:
        await DanaAttentionStates.purge(
            user_id,
            dismissed_before=now - RESTORE_DAYS * 24 * 3600 * NS,
            snoozed_before=now - FINISHED_SNOOZE_KEPT,
        )
    except Exception:
        log.exception('Could not forget old attention states')
    rows = await DanaAttentionStates.list(user_id)
    return [
        {'item_key': row.item_key, 'state': row.state, 'until': row.until, 'updated_at': row.updated_at}
        for row in rows
        if row.state == 'dismissed' or (row.until or 0) > now
    ]
