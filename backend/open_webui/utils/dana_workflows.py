"""The agent's workflows: made and changed by talking to the agent, run by the existing scheduler.

An agent workflow is an ordinary automation with `meta.dana_scope='agent'` (see dana_scope.py), running on
the 'dana' engine. This module is the one place that makes and changes them, for the agent's chat tools
(tools/dana_workflow_tools.py) and for the person's Ongoing work page (routers/dana.py):

- schedules are described in plain fields ("daily at 08:00", "Saturdays and Tuesdays") and turned into an
  RRULE here, in the person's time zone, so nobody writes RRULEs;
- a workflow that already does the same thing is reported instead of being made twice;
- "stop" ends a workflow but keeps it, with its history, under Ended;
- after every run, `after_run` posts a short result card into the agent's main conversation and sends a
  phone notification, and records how that went apart from whether the run itself worked.
"""

from __future__ import annotations

import asyncio
import difflib
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import uuid4
from zoneinfo import ZoneInfo

from open_webui.utils.dana_scope import AGENT, DANA_MODEL_ID, SCOPE_KEY, scope_of

log = logging.getLogger(__name__)

META_KEY = 'dana_workflow'
DAYS = {'sa': 'SA', 'su': 'SU', 'mo': 'MO', 'tu': 'TU', 'we': 'WE', 'th': 'TH', 'fr': 'FR'}
DAY_NAMES = {'SA': 'Sat', 'SU': 'Sun', 'MO': 'Mon', 'TU': 'Tue', 'WE': 'Wed', 'TH': 'Thu', 'FR': 'Fri'}
SCHEDULE_TYPES = ('once', 'hourly', 'daily', 'weekly', 'monthly')
SUMMARY_CHARS = 600
PRIMARY_WAIT_SECONDS = 600


class WorkflowError(ValueError):
    """A request the person (or the agent on their behalf) has to change; the message says how."""


# Schedules


def _tz(tz: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo(tz or 'UTC')
    except Exception:
        return ZoneInfo('UTC')


def _clock(at: Optional[str]) -> tuple[int, int]:
    match = re.fullmatch(r'\s*(\d{1,2})(?::(\d{2}))?\s*', str(at or '09:00'))
    if not match:
        raise WorkflowError('Give the time as HH:MM, for example 08:30')
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    if hour > 23 or minute > 59:
        raise WorkflowError('Give the time as HH:MM, for example 08:30')
    return hour, minute


def _date(value: Optional[str], field: str):
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip()[:10], '%Y-%m-%d').date()
    except ValueError:
        raise WorkflowError(f'Give {field} as a Gregorian date, YYYY-MM-DD')


def clean_schedule(schedule: Optional[dict]) -> dict:
    """The schedule fields this module understands, checked; raises WorkflowError when unusable."""
    if not isinstance(schedule, dict) or schedule.get('type') not in SCHEDULE_TYPES:
        raise WorkflowError(f'schedule.type must be one of {", ".join(SCHEDULE_TYPES)}')
    kind = schedule['type']
    out: dict[str, Any] = {'type': kind}
    if kind != 'hourly':
        hour, minute = _clock(schedule.get('at'))
        out['at'] = f'{hour:02d}:{minute:02d}'
    interval = schedule.get('interval')
    if interval not in (None, '', 1, '1'):
        try:
            interval = int(interval)
        except (TypeError, ValueError):
            raise WorkflowError('schedule.interval must be a whole number')
        if interval < 1 or interval > 365:
            raise WorkflowError('schedule.interval must be between 1 and 365')
        out['interval'] = interval
    if kind == 'weekly':
        days = [str(day).strip().lower()[:2] for day in (schedule.get('days') or [])]
        if not days or any(day not in DAYS for day in days):
            raise WorkflowError('A weekly schedule needs days, e.g. ["sa", "tu"] (sa su mo tu we th fr)')
        out['days'] = list(dict.fromkeys(days))
    if kind == 'monthly':
        try:
            day = int(schedule.get('day_of_month') or 0)
        except (TypeError, ValueError):
            day = 0
        if not 1 <= day <= 31:
            raise WorkflowError('A monthly schedule needs day_of_month between 1 and 31')
        out['day_of_month'] = day
    start = _date(schedule.get('start_date'), 'start_date')
    end = _date(schedule.get('end_date'), 'end_date')
    if start:
        out['start_date'] = start.isoformat()
    if end:
        out['end_date'] = end.isoformat()
    if schedule.get('count') not in (None, ''):
        try:
            count = int(schedule['count'])
        except (TypeError, ValueError):
            raise WorkflowError('schedule.count must be a whole number')
        if count < 1:
            raise WorkflowError('schedule.count must be at least 1')
        out['count'] = count
    return out


def schedule_to_rrule(schedule: dict, tz: Optional[str], now: Optional[datetime] = None) -> str:
    """An RRULE in the person's local clock (the scheduler reads it in their time zone)."""
    schedule = clean_schedule(schedule)
    kind = schedule['type']
    local_now = (now or datetime.now(_tz(tz))).replace(tzinfo=None)
    parts = []
    if kind == 'hourly':
        parts = ['FREQ=HOURLY', f'INTERVAL={schedule.get("interval", 1)}']
        dtstart = None
        start = _date(schedule.get('start_date'), 'start_date')
        if start:
            dtstart = datetime.combine(start, datetime.min.time())
    else:
        hour, minute = _clock(schedule['at'])
        start = _date(schedule.get('start_date'), 'start_date') or local_now.date()
        dtstart = datetime.combine(start, datetime.min.time()).replace(hour=hour, minute=minute)
        if kind == 'once':
            if dtstart <= local_now:
                if schedule.get('start_date'):
                    raise WorkflowError('That time has already passed')
                dtstart += timedelta(days=1)
            parts = ['FREQ=DAILY', 'COUNT=1']
        elif kind == 'daily':
            parts = ['FREQ=DAILY']
        elif kind == 'weekly':
            parts = ['FREQ=WEEKLY', 'BYDAY=' + ','.join(DAYS[day] for day in schedule['days'])]
        elif kind == 'monthly':
            parts = ['FREQ=MONTHLY', f'BYMONTHDAY={schedule["day_of_month"]}']
        if schedule.get('interval') and kind != 'once':
            parts.append(f'INTERVAL={schedule["interval"]}')
    if kind != 'once':
        if schedule.get('count'):
            parts.append(f'COUNT={schedule["count"]}')
        elif schedule.get('end_date'):
            parts.append('UNTIL=' + _date(schedule['end_date'], 'end_date').strftime('%Y%m%dT235959'))
    rule = 'RRULE:' + ';'.join(parts)
    if dtstart is None:
        return rule
    return f'DTSTART:{dtstart.strftime("%Y%m%dT%H%M00")}\n{rule}'


def schedule_text(schedule: Optional[dict]) -> str:
    """Plain English, for the agent to restate in the person's language."""
    if not schedule:
        return 'custom schedule'
    kind = schedule.get('type')
    every = schedule.get('interval') or 1
    at = schedule.get('at')
    if kind == 'once':
        text = f'once on {schedule.get("start_date") or "the next"} at {at}'
    elif kind == 'hourly':
        text = 'every hour' if every == 1 else f'every {every} hours'
    elif kind == 'daily':
        text = ('every day' if every == 1 else f'every {every} days') + f' at {at}'
    elif kind == 'weekly':
        days = ', '.join(DAY_NAMES[DAYS[day]] for day in schedule.get('days') or [])
        text = ('every week' if every == 1 else f'every {every} weeks') + f' on {days} at {at}'
    elif kind == 'monthly':
        text = ('every month' if every == 1 else f'every {every} months') + f' on day {schedule.get("day_of_month")} at {at}'
    else:
        return 'custom schedule'
    if schedule.get('count') and kind != 'once':
        text += f', {schedule["count"]} times'
    elif schedule.get('end_date'):
        text += f', until {schedule["end_date"]}'
    return text


def _local_iso(ns: Optional[int], tz: Optional[str]) -> Optional[str]:
    if not ns:
        return None
    return datetime.fromtimestamp(ns / 1_000_000_000, _tz(tz)).isoformat(timespec='minutes')


def _seconds(ns: Optional[int]) -> Optional[int]:
    return int(ns // 1_000_000_000) if ns else None


# Reading


def workflow_meta(automation) -> dict:
    return dict((automation.meta or {}).get(META_KEY) or {})


def status_of(automation) -> str:
    if workflow_meta(automation).get('ended_at'):
        return 'ended'
    return 'active' if automation.is_active else 'paused'


def is_agent_workflow(automation, user_id: Optional[str] = None) -> bool:
    return bool(
        automation is not None
        and scope_of(automation.meta) == AGENT
        and (user_id is None or automation.user_id == user_id)
    )


async def get_workflow(user_id: str, id: str):
    from open_webui.models.automations import Automations

    automation = await Automations.get_by_id(id)
    return automation if is_agent_workflow(automation, user_id) else None


async def _require(user_id: str, id: str):
    automation = await get_workflow(user_id, id)
    if automation is None:
        raise LookupError('No such workflow')
    return automation


async def list_rows(user_id: str, status: str = 'all', query: str = '') -> list:
    from open_webui.models.automations import Automations

    result = await Automations.search_automations(user_id=user_id, query=query or None, limit=200, scope=AGENT)
    rows = [row for row in result.items if row.user_id == user_id]
    if status in ('active', 'paused', 'ended'):
        rows = [row for row in rows if status_of(row) == status]
    return rows


async def _run_views(runs) -> list[dict]:
    from open_webui.models.dana import DanaWorkflowDeliveries

    deliveries = await DanaWorkflowDeliveries.get_by_run_ids([run.id for run in runs])
    views = []
    for run in runs:
        delivery = deliveries.get(run.id)
        views.append(
            {
                'id': run.id,
                'status': run.status,
                'error': run.error,
                'chat_id': run.chat_id,
                'created_at': _seconds(run.created_at),
                'summary': (delivery.summary if delivery else None) or (run.error or ''),
                'delivery': {'card_status': delivery.card_status, 'push_status': delivery.push_status}
                if delivery
                else None,
            }
        )
    return views


async def run_views(automation_id: str, limit: int = 10) -> list[dict]:
    from open_webui.models.automations import AutomationRuns

    runs = await AutomationRuns.get_by_automation(automation_id, limit=max(1, min(limit, 50)))
    return await _run_views(runs)


async def views(rows, tz: Optional[str] = None) -> list[dict]:
    from open_webui.models.automations import AutomationRuns

    latest = await AutomationRuns.get_latest_batch([row.id for row in rows])
    run_by_id = {run.id: view for run, view in zip(latest.values(), await _run_views(list(latest.values())))}
    out = []
    for row in rows:
        meta = workflow_meta(row)
        last = latest.get(row.id)
        last_view = run_by_id.get(last.id) if last else None
        out.append(
            {
                'id': row.id,
                'name': row.name,
                'objective': meta.get('objective') or '',
                'status': status_of(row),
                'failing': bool(last and last.status == 'error'),
                'schedule': meta.get('schedule'),
                'schedule_text': schedule_text(meta.get('schedule')),
                'rrule': (row.data or {}).get('rrule') or '',
                'next_run_at': _seconds(row.next_run_at) if row.is_active else None,
                'next_run_local': _local_iso(row.next_run_at, tz) if row.is_active else None,
                'tools': meta.get('tools') or [],
                'last_run': last_view,
                'created_at': _seconds(row.created_at),
                'updated_at': _seconds(row.updated_at),
            }
        )
    return out


async def view(automation, tz: Optional[str] = None) -> dict:
    return (await views([automation], tz))[0]


# Making and changing


def _norm(text: str) -> str:
    return re.sub(r'[\W_]+', ' ', (text or '').casefold()).strip()


def _check_text(*values: Optional[str]) -> None:
    for value in values:
        if value and re.search(r'\{\{\s*[^}]+\}\}', value):
            raise WorkflowError(
                'Workflows cannot contain {{placeholders}}; ask the person for the value now and write it in'
            )


def build_prompt(name: str, objective: str, instructions: str) -> str:
    instructions = (instructions or '').strip()
    return (
        f'This is a scheduled run of the workflow "{name}" that the person asked you to do.\n'
        f'Objective: {objective.strip()}\n'
        + (f'Instructions: {instructions}\n' if instructions else '')
        + 'Do the work now with your tools and reply with the result for the person, short and in their language. '
        'Anything that changes their accounts must go through an approval card.'
    )


def _strip_dtstart(rrule: str) -> str:
    return '\n'.join(part for part in (rrule or '').split('\n') if not part.upper().startswith('DTSTART'))


async def find_duplicate(user_id: str, name: str, objective: str, rrule: str, exclude_id: Optional[str] = None):
    for row in await list_rows(user_id):
        if row.id == exclude_id or status_of(row) == 'ended':
            continue
        if _norm(row.name) == _norm(name):
            return row
        same_schedule = _strip_dtstart((row.data or {}).get('rrule')) == _strip_dtstart(rrule)
        similar = difflib.SequenceMatcher(None, _norm(workflow_meta(row).get('objective')), _norm(objective)).ratio()
        if same_schedule and similar >= 0.8:
            return row
    return None


async def _user(user_id: str):
    from open_webui.models.users import Users

    user = await Users.get_user_by_id(user_id)
    if not user:
        raise LookupError('User not found')
    return user


async def _check_limits(user, rrule: str, is_create: bool = False, request=None) -> None:
    from open_webui.routers.automations import check_automation_limits

    try:
        await check_automation_limits(request, user, rrule, None, is_create=is_create)
    except Exception as e:
        raise WorkflowError(getattr(e, 'detail', None) or str(e))


async def _emit(user_id: str) -> None:
    from open_webui.utils import dana_actions

    await dana_actions.emit(user_id, 'dana:workflows:changed')


async def create(
    request,
    user_id: str,
    *,
    name: str,
    objective: str,
    instructions: str = '',
    schedule: dict,
    tools: Optional[list] = None,
    deliver: str = 'conversation',
    confirm_new: bool = False,
    chat_id: Optional[str] = None,
) -> dict:
    """Make an agent workflow; only the agent itself may (it must be acting in this request)."""
    from open_webui.models.automations import AutomationData, AutomationForm, Automations
    from open_webui.utils.automations import schedule_next_run
    from open_webui.utils.dana_context import AGENT as AGENT_ACTOR, actor
    from open_webui.utils.recurrence import validate_rrule

    if actor() != AGENT_ACTOR:
        raise PermissionError('Only the personal agent creates its workflows')
    name, objective = (name or '').strip()[:120], (objective or '').strip()
    if not name or not objective:
        raise WorkflowError('A workflow needs a short name and an objective')
    _check_text(name, objective, instructions)
    user = await _user(user_id)
    schedule = clean_schedule(schedule)
    rrule = schedule_to_rrule(schedule, user.timezone)
    await validate_rrule(rrule, tz=user.timezone)
    if not confirm_new:
        duplicate = await find_duplicate(user_id, name, objective, rrule)
        if duplicate is not None:
            return {'duplicate_of': await view(duplicate, user.timezone)}
    await _check_limits(user, rrule, is_create=True, request=request)

    meta = {
        SCOPE_KEY: AGENT,
        META_KEY: {
            'objective': objective,
            'instructions': (instructions or '').strip(),
            'schedule': schedule,
            'tools': [str(tool)[:60] for tool in (tools or [])][:20],
            'deliver': 'conversation' if deliver != 'notification' else 'notification',
            'created_in_chat': chat_id,
        },
    }
    form = AutomationForm(
        name=name,
        data=AutomationData(prompt=build_prompt(name, objective, instructions), model_id=DANA_MODEL_ID, rrule=rrule),
        meta=meta,
        is_active=True,
    )
    next_run_at = await schedule_next_run(form.data.model_dump(), tz=user.timezone)
    automation = await Automations.insert(user_id, form, next_run_at)
    await _emit(user_id)
    return await describe(automation, user.timezone)


async def describe(automation, tz: Optional[str]) -> dict:
    """What the agent tells the person, read back from the stored workflow."""
    from open_webui.utils.automations import schedule_next_runs

    stored = await view(automation, tz)
    try:
        upcoming = await schedule_next_runs(automation.data, tz=tz) if automation.is_active else []
    except Exception:
        upcoming = []
    return {
        **stored,
        'next_runs_local': [_local_iso(ns, tz) for ns in upcoming[:3]],
        'timezone': tz,
    }


async def _save(automation, *, name=None, prompt=None, rrule=None, meta=None, is_active=None, tz=None):
    from open_webui.models.automations import AutomationData, AutomationForm, Automations
    from open_webui.utils.automations import schedule_next_run

    data = dict(automation.data or {})
    if prompt is not None:
        data['prompt'] = prompt
    if rrule is not None:
        data['rrule'] = rrule
    data['model_id'] = DANA_MODEL_ID
    active = automation.is_active if is_active is None else is_active
    form = AutomationForm(
        name=name or automation.name,
        folder_id=automation.folder_id,
        data=AutomationData(**data),
        meta=meta if meta is not None else automation.meta,
        is_active=active,
    )
    next_run_at = await schedule_next_run(form.data.model_dump(), tz=tz) if active else None
    return await Automations.update_by_id(automation.id, form, next_run_at)


async def update(
    user_id: str,
    id: str,
    *,
    name: Optional[str] = None,
    objective: Optional[str] = None,
    instructions: Optional[str] = None,
    schedule: Optional[dict] = None,
    tools: Optional[list] = None,
) -> dict:
    from open_webui.utils.recurrence import validate_rrule

    automation = await _require(user_id, id)
    user = await _user(user_id)
    meta = dict(automation.meta or {})
    wf = workflow_meta(automation)
    _check_text(name, objective, instructions)
    if objective is not None:
        wf['objective'] = objective.strip()
    if instructions is not None:
        wf['instructions'] = instructions.strip()
    if tools is not None:
        wf['tools'] = [str(tool)[:60] for tool in tools][:20]
    rrule = None
    if schedule is not None:
        wf['schedule'] = clean_schedule(schedule)
        rrule = schedule_to_rrule(wf['schedule'], user.timezone)
        await validate_rrule(rrule, tz=user.timezone)
        await _check_limits(user, rrule)
    name = (name or '').strip()[:120] or automation.name
    if name != automation.name:
        clash = await find_duplicate(user_id, name, '', '\x00', exclude_id=automation.id)
        if clash is not None:
            raise WorkflowError(f'Another workflow is already called "{clash.name}"')
    prompt = None
    if objective is not None or instructions is not None or name != automation.name:
        prompt = build_prompt(name, wf.get('objective') or '', wf.get('instructions') or '')
    meta[META_KEY] = wf
    saved = await _save(automation, name=name, prompt=prompt, rrule=rrule, meta=meta, tz=user.timezone)
    await _emit(user_id)
    return await describe(saved, user.timezone)


async def pause(user_id: str, id: str) -> dict:
    automation = await _require(user_id, id)
    user = await _user(user_id)
    if status_of(automation) == 'active':
        automation = await _save(automation, is_active=False, tz=user.timezone)
        await _emit(user_id)
    return await describe(automation, user.timezone)


async def resume(user_id: str, id: str) -> dict:
    from open_webui.utils.recurrence import validate_rrule

    automation = await _require(user_id, id)
    user = await _user(user_id)
    if status_of(automation) != 'active':
        rrule = (automation.data or {}).get('rrule')
        if rrule:
            try:
                await validate_rrule(rrule, tz=user.timezone)
            except ValueError:
                raise WorkflowError('Its schedule has no future runs; give it a new schedule')
        meta = dict(automation.meta or {})
        wf = workflow_meta(automation)
        wf.pop('ended_at', None)
        meta[META_KEY] = wf
        automation = await _save(automation, meta=meta, is_active=True, tz=user.timezone)
        await _emit(user_id)
    return await describe(automation, user.timezone)


async def stop(user_id: str, id: str) -> dict:
    automation = await _require(user_id, id)
    user = await _user(user_id)
    if status_of(automation) != 'ended':
        meta = dict(automation.meta or {})
        wf = workflow_meta(automation)
        wf['ended_at'] = int(time.time())
        meta[META_KEY] = wf
        automation = await _save(automation, meta=meta, is_active=False, tz=user.timezone)
        await _emit(user_id)
    return await describe(automation, user.timezone)


async def run_now(app, user_id: str, id: str) -> dict:
    from open_webui.models.automations import Automations
    from open_webui.utils.automations import execute_automation

    automation = await _require(user_id, id)
    user = await _user(user_id)
    if status_of(automation) == 'ended':
        raise WorkflowError('This workflow was stopped; resume it first')
    automation = await Automations.update_last_run_at(automation.id)
    asyncio.create_task(execute_automation(app, automation))
    return {**(await describe(automation, user.timezone)), 'run_started': True}


# After a run: the result card and the notification


def _reply_text(message: Optional[dict]) -> str:
    from open_webui.utils.misc import get_content_from_message

    if not message:
        return ''
    text = get_content_from_message(message) or message.get('content') or ''
    text = text if isinstance(text, str) else ''
    text = re.sub(r'<details[\s\S]*?</details>', '', text).strip()
    return text


def summarise(text: str) -> str:
    text = (text or '').strip()
    if len(text) <= SUMMARY_CHARS:
        return text
    cut = text[:SUMMARY_CHARS]
    end = max(cut.rfind('\n'), cut.rfind('. '), cut.rfind('۔'), cut.rfind('.'))
    return (cut[: end + 1] if end > SUMMARY_CHARS // 2 else cut).rstrip() + ' …'


async def _run_reply(chat_id: Optional[str]) -> str:
    from open_webui.models.chats import Chats

    if not chat_id or chat_id.startswith('channel:'):
        return ''
    row = await Chats.get_chat_metadata_by_id(chat_id)
    if not row or not row.current_message_id:
        return ''
    return _reply_text(await Chats.get_message_by_id_and_message_id(chat_id, row.current_message_id))


async def _wait_for_quiet(app, chat_id: str) -> None:
    """Do not slip a card into the conversation while a reply is being written there."""
    from open_webui.tasks import has_active_tasks

    redis = getattr(getattr(app, 'state', None), 'redis', None)
    deadline = time.monotonic() + PRIMARY_WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            if not await has_active_tasks(redis, chat_id):
                return
        except Exception:
            return
        await asyncio.sleep(5)


async def post_card(app, user, automation, run, summary: str) -> tuple[str, str]:
    """Append the result card to the end of the agent's main conversation; returns (chat_id, message_id)."""
    from open_webui.models.chat_messages import ChatMessages
    from open_webui.models.chats import Chats
    from open_webui.utils.dana_agent import ensure_primary
    from open_webui.utils.subagents import _parent_locks

    chat_id = await ensure_primary(app, None, user)
    await _wait_for_quiet(app, chat_id)
    message_id = str(uuid4())
    async with _parent_locks.setdefault(chat_id, asyncio.Lock()):
        async with Chats._chat_transaction(chat_id) as (session, chat):
            if not chat or chat.user_id != user.id:
                raise LookupError('The main conversation is gone')
            messages = await ChatMessages.get_messages_map_by_chat_id(chat_id, db=session) or {}
            current_id = chat.current_message_id
            parent_id = Chats._last_descendant_id(messages, current_id) if current_id in messages else None
            now = int(time.time())
            message = {
                'id': message_id,
                'parentId': parent_id,
                'childrenIds': [],
                'role': 'assistant',
                'content': summary,
                'done': True,
                'model': DANA_MODEL_ID,
                'timestamp': now,
                'meta': {
                    'dana': {
                        'workflow_result': {
                            'automation_id': automation.id,
                            'name': automation.name,
                            'run_id': run.id,
                            'run_chat_id': run.chat_id,
                            'status': run.status,
                            'error': run.error,
                        }
                    }
                },
            }
            chat.current_message_id = message_id
            chat.updated_at = now
            await ChatMessages.upsert_message(message_id, chat_id, user.id, message, db=session)
            if parent_id:
                parent = messages[parent_id]
                parent.setdefault('childrenIds', []).append(message_id)
                await ChatMessages.upsert_message(parent_id, chat_id, parent.get('user_id') or user.id, parent, db=session)
    try:
        from open_webui.socket.main import sio

        for event_type in ('chat:list', 'chat:reload'):
            await sio.emit(
                'events',
                {'chat_id': chat_id, 'message_id': message_id, 'data': {'type': event_type}},
                room=f'user:{user.id}',
            )
    except Exception:
        log.debug('Could not tell the app about the workflow result', exc_info=True)
    return chat_id, message_id


def _push_text(user, automation, run, summary: str) -> tuple[str, str]:
    from open_webui.utils.push_notify import user_language

    fa = user_language(user) == 'fa'
    if run.status == 'success':
        body = summary or ('انجام شد' if fa else 'Done')
    else:
        body = ('اجرا نشد: ' if fa else 'Did not work: ') + (run.error or '')
    return automation.name[:120], body[:240]


async def deliver(app, automation, run) -> Optional[dict]:
    """Post the card and send the notification for one run of an agent workflow, once."""
    from open_webui.models.dana import DanaWorkflowDeliveries
    from open_webui.utils.push_notify import notify_user

    if not is_agent_workflow(automation):
        return None
    delivery = await DanaWorkflowDeliveries.claim(run.id, automation.id, automation.user_id)
    if delivery is None:
        return None
    user = await _user(automation.user_id)
    summary = summarise(await _run_reply(run.chat_id)) if run.status == 'success' else (run.error or 'Failed')
    fields: dict[str, Any] = {'summary': summary}
    try:
        chat_id, message_id = await post_card(app, user, automation, run, summary)
        fields.update(card_status='posted', card_chat_id=chat_id, card_message_id=message_id)
    except Exception as e:
        log.exception('Could not post the result of workflow %s', automation.id)
        chat_id = None
        fields.update(card_status='failed', error=str(e)[:500])
    try:
        title, body = _push_text(user, automation, run, summary)
        result = await notify_user(
            user,
            kind='workflow',
            dedupe_key=f'workflow:{run.id}',
            title=title,
            body=body,
            url=f'/c/{chat_id}' if chat_id else '/agent/work',
            tag=f'workflow:{automation.id}',
        )
        fields['push_status'] = (result or {}).get('status') or 'skipped'
    except Exception as e:
        log.exception('Could not notify about workflow %s', automation.id)
        fields['push_status'] = 'failed'
        fields['error'] = (fields.get('error') or str(e))[:500]
    saved = await DanaWorkflowDeliveries.update(delivery.id, **fields)
    await _emit(automation.user_id)
    return saved.model_dump() if saved else None


def after_run(app, automation_id: str, run) -> None:
    """Called for every recorded run; does nothing for Chat automations. Delivery runs on its own task so the
    scheduler is never held up by it."""

    async def go():
        from open_webui.models.automations import Automations

        try:
            automation = await Automations.get_by_id(automation_id)
            if is_agent_workflow(automation):
                await deliver(app, automation, run)
        except Exception:
            log.exception('Delivering the result of workflow %s failed', automation_id)

    try:
        asyncio.get_running_loop().create_task(go())
    except RuntimeError:  # pragma: no cover - no loop
        pass
