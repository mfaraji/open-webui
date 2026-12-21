"""The agent's workflows: made and changed by talking to the agent, run by the existing scheduler.

An agent workflow is an ordinary automation with `meta.dana_scope='agent'` (see dana_scope.py), running on
the 'dana' engine. This module is the one place that makes and changes them, for the agent's chat tools
(tools/dana_workflow_tools.py) and for the person's Ongoing work page (routers/dana.py):

- schedules are described in plain fields ("daily at 08:00", "Saturdays and Tuesdays") and turned into an
  RRULE here, in the person's time zone, so nobody writes RRULEs;
- a workflow that already does the same thing is reported instead of being made twice;
- "stop" ends a workflow but keeps it, with its history, under Ended;
- each run is claimed atomically, so a workflow never runs twice at once (scheduled, manual, retried);
- a run may use only the tools and integrations its workflow lists and the person may still use, and an
  integration call that would change something waits for the person's approval;
- after every run, `after_run` writes its delivery as pending, then posts a short result card and sends a
  phone notification as the workflow's destination asks, once, even across restarts (`recover`), and
  records how that went apart from whether the run itself worked.
"""

from __future__ import annotations

import asyncio
import difflib
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any, Optional
from contextvars import ContextVar
from uuid import NAMESPACE_URL, uuid4, uuid5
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


async def _channel_names(user_id: str) -> dict:
    from open_webui.models.dana import DanaChannels

    return {row.id: {'id': row.id, 'name': row.name, 'chat_id': row.chat_id} for row in await DanaChannels.list(user_id)}


async def channel_of(automation):
    """The workflow's channel, or None (the main conversation): also None once that channel is gone."""
    from open_webui.models.dana import DanaChannels

    channel_id = workflow_meta(automation).get('channel_id')
    return await DanaChannels.get(automation.user_id, channel_id) if channel_id else None


async def _channel_for(user_id: str, ref: Optional[str], chat_id: Optional[str]) -> Optional[str]:
    """The channel id to store: `ref` names one ("main" for none); without it, the channel of the
    conversation the workflow is being set up in, if that is a channel."""
    from open_webui.utils import dana_channels

    if ref is not None and str(ref).strip():
        try:
            row = await dana_channels.resolve(user_id, ref)
        except LookupError as e:
            raise WorkflowError(str(e))
        return row.id if row else None
    row = await dana_channels.of_chat(user_id, chat_id)
    return row.id if row else None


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


APPROVAL_RUNS_LOOKBACK = 20


async def _approvals_waiting(rows) -> dict[str, list[str]]:
    """Per workflow id, the ids of proposals still waiting for the person that one of its recent runs made
    (a run's proposals live on the run's chat). A workflow with one is not "done", whatever its run says."""
    from open_webui.models.automations import AutomationRuns
    from open_webui.models.dana import DanaProposals

    if not rows:
        return {}
    pending = await DanaProposals.get_by_user(rows[0].user_id, status='pending', limit=200)
    by_chat: dict[str, list[str]] = {}
    for proposal in pending:
        if proposal.chat_id:
            by_chat.setdefault(proposal.chat_id, []).append(proposal.id)
    if not by_chat:
        return {}
    waiting: dict[str, list[str]] = {}
    for row in rows:
        runs = await AutomationRuns.get_by_automation(row.id, limit=APPROVAL_RUNS_LOOKBACK)
        found = [pid for run in runs if run.chat_id for pid in by_chat.get(run.chat_id, [])]
        if found:
            waiting[row.id] = found
    return waiting


def run_outcome(statuses: list[str]) -> Optional[str]:
    """What became of the approvals a run asked for, from the proposals' CURRENT statuses (never from the
    summary text, which was written when the run finished): awaiting_approval, failed, rejected, expired,
    approved, or None when the run asked for nothing. The most pressing state wins."""
    states = set(statuses)
    if not states:
        return None
    if states & {'pending', 'applying'}:
        return 'awaiting_approval'
    if 'partial' in states or 'failed' in states:
        return 'failed'
    if 'expired' in states:
        return 'expired'
    if 'rejected' in states:
        return 'rejected'
    return 'approved'


async def _attach_outcomes(user_id: str, run_views: list[dict]) -> None:
    """Gives each run view an `outcome`. The stored summary of a run that asked for approval describes the
    moment it was written ("waiting for approval"), so it is dropped once the proposals say otherwise."""
    from open_webui.models.dana import DanaProposals

    for view_ in run_views:
        chat_id = view_.get('chat_id')
        view_['outcome'] = None
        if not chat_id or chat_id.startswith('channel:'):
            continue
        proposals = await DanaProposals.get_by_chat(user_id, chat_id)
        view_['outcome'] = run_outcome([p.status for p in proposals])
        if view_['outcome'] and view_.get('status') == 'success':
            view_['summary'] = ''


async def views(rows, tz: Optional[str] = None) -> list[dict]:
    from open_webui.models.automations import AutomationRuns

    from open_webui.models.dana import DanaWorkflowExecutions

    awaiting = await _approvals_waiting(rows)
    latest = await AutomationRuns.get_latest_batch([row.id for row in rows])
    channel_names = await _channel_names(rows[0].user_id) if rows else {}
    running = {row.id: await DanaWorkflowExecutions.get_running(row.id) for row in rows}
    latest_views = await _run_views(list(latest.values()))
    if rows:
        await _attach_outcomes(rows[0].user_id, latest_views)
    run_by_id = {run.id: view for run, view in zip(latest.values(), latest_views)}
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
                'rrule': schedule_of(row.data),
                'next_run_at': _seconds(row.next_run_at) if row.is_active else None,
                'next_run_local': _local_iso(row.next_run_at, tz) if row.is_active else None,
                'tools': meta.get('tools') or [],
                'channel': channel_names.get(meta.get('channel_id')),
                'deliver': destination_of(row),
                'deliver_text': DESTINATION_TEXT[destination_of(row)],
                'running': bool(running.get(row.id)),
                'approvals_waiting': len(awaiting.get(row.id, [])),
                'approval_proposal_ids': awaiting.get(row.id, []),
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


def schedule_of(data: Optional[dict]) -> str:
    """The repeat rule of a stored automation: its first schedule trigger (v0.14 keeps triggers beside the action)."""
    for trigger in (data or {}).get('triggers') or []:
        if trigger.get('type') == 'schedule' and trigger.get('rrule'):
            return trigger['rrule']
    return ''


def _automation_data(prompt: str, rrule: str):
    from open_webui.models.automations import AutomationData

    return AutomationData(
        triggers=[{'type': 'schedule', 'rrule': rrule}] if rrule else [],
        action={'type': 'prompt', 'prompt': prompt, 'model_id': DANA_MODEL_ID},
    )


def _strip_dtstart(rrule: str) -> str:
    return '\n'.join(part for part in (rrule or '').split('\n') if not part.upper().startswith('DTSTART'))


async def find_duplicate(user_id: str, name: str, objective: str, rrule: str, exclude_id: Optional[str] = None):
    for row in await list_rows(user_id):
        if row.id == exclude_id or status_of(row) == 'ended':
            continue
        if _norm(row.name) == _norm(name):
            return row
        same_schedule = _strip_dtstart(schedule_of(row.data)) == _strip_dtstart(rrule)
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
    channel: Optional[str] = None,
) -> dict:
    """Make an agent workflow; only the agent itself may (it must be acting in this request). It belongs to
    `channel` if named, else to the channel it is set up in, else to the main conversation."""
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
    tools = await check_tools(user, tools)
    deliver = clean_destination(deliver)
    channel_id = await _channel_for(user_id, channel, chat_id)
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
            'tools': tools,
            'deliver': deliver,
            'created_in_chat': chat_id,
            'channel_id': channel_id,
        },
    }
    form = AutomationForm(
        name=name,
        data=_automation_data(build_prompt(name, objective, instructions), rrule),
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

    stored = dict(automation.data or {})
    old_prompt = (stored.get('action') or {}).get('prompt') or ''
    data = _automation_data(prompt if prompt is not None else old_prompt, rrule if rrule is not None else schedule_of(stored))
    active = automation.is_active if is_active is None else is_active
    form = AutomationForm(
        name=name or automation.name,
        folder_id=automation.folder_id,
        data=data,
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
    deliver: Optional[str] = None,
    channel: Optional[str] = None,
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
        wf['tools'] = await check_tools(user, tools)
    if deliver is not None:
        wf['deliver'] = clean_destination(deliver)
    if channel is not None and str(channel).strip():
        wf['channel_id'] = await _channel_for(user_id, channel, None)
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
        rrule = schedule_of(automation.data)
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


async def set_channel(user_id: str, id: str, channel_id: Optional[str]) -> None:
    """Point a workflow at a channel (None: the main conversation); nothing else changes."""
    automation = await _require(user_id, id)
    meta = dict(automation.meta or {})
    wf = workflow_meta(automation)
    wf['channel_id'] = channel_id
    meta[META_KEY] = wf
    await _save(automation, meta=meta, tz=(await _user(user_id)).timezone)
    await _emit(user_id)


async def run_now(app, user_id: str, id: str, key: Optional[str] = None) -> dict:
    """Start one run now, unless the workflow is already running. `key` makes the request idempotent: the
    same key (a second tap, a retried request or tool call) names the same execution and never starts
    another one."""
    from open_webui.models.automations import Automations
    from open_webui.models.dana import DanaWorkflowExecutions

    automation = await _require(user_id, id)
    user = await _user(user_id)
    if status_of(automation) == 'ended':
        raise WorkflowError('This workflow was stopped; resume it first')
    full_key = f'manual:{automation.id}:{key}' if key else f'manual:{automation.id}:{uuid4()}'
    claimed, existing = await DanaWorkflowExecutions.claim(automation.id, user_id, 'manual', full_key)
    described = await describe(automation, user.timezone)
    if claimed is None:
        if existing is not None and existing.key == full_key:
            return {**described, 'run_started': False, 'duplicate_request': True, 'execution': execution_view(existing)}
        return {
            **described,
            'run_started': False,
            'already_running': True,
            'execution': execution_view(existing) if existing else None,
        }
    automation = await Automations.update_last_run_at(automation.id) or automation
    _spawn(run_claimed(app, automation, claimed.id))
    return {**described, 'run_started': True, 'execution': execution_view(claimed)}


# History and diagnosis, for the agent to explain what happened


def _tool_activity(message: Optional[dict]) -> list[dict]:
    """The tool calls of a run's reply: name, outcome and, for a failed one, the start of its error."""
    out: dict[str, dict] = {}
    for item in (message or {}).get('output') or []:
        if not isinstance(item, dict):
            continue
        call_id = item.get('call_id') or item.get('id')
        if item.get('type') == 'function_call':
            out[call_id] = {'tool': item.get('name'), 'status': item.get('status') or 'completed'}
        elif item.get('type') == 'function_call_output' and call_id in out:
            text = item.get('output')
            if isinstance(text, list):
                text = ' '.join(str(part.get('text', '')) for part in text if isinstance(part, dict))
            text = str(text or '')
            if 'awaiting_approval' in text:
                out[call_id]['status'] = 'awaiting_approval'
            elif out[call_id]['status'] == 'failed' or re.search(r'"error"|^Error', text):
                out[call_id]['status'] = 'failed'
                out[call_id]['error'] = text[:300]
    return list(out.values())


def _diagnose(automation, runs: list[dict], executions: list, refused: list[str]) -> list[str]:
    notes = []
    errors = [run for run in runs if run['status'] == 'error']
    if runs and len(errors) == len(runs) and len(runs) > 1:
        notes.append(f'All of the last {len(runs)} runs failed; the latest error: {errors[0]["error"]}')
    elif errors:
        notes.append(f'{len(errors)} of the last {len(runs)} runs failed; the latest error: {errors[0]["error"]}')
    if any(INTERRUPTED_ERROR in (run.get('error') or '') for run in runs):
        notes.append('A run was cut off by a server restart; it was not retried automatically.')
    if any(e.status == 'skipped' for e in executions):
        notes.append('Some scheduled runs were skipped because the previous run was still going.')
    for run in runs:
        failed = [t for t in run.get('tools') or [] if t['status'] == 'failed']
        if failed:
            notes.append(f'Run {run["id"][:8]}: the tool {failed[0]["tool"]} failed: {failed[0].get("error", "")[:200]}')
            break
    if any(t['status'] == 'awaiting_approval' for run in runs for t in run.get('tools') or []):
        notes.append('A run is waiting for the person to approve a change on an approval card.')
    if refused:
        notes.append('It lists tools this account may no longer use, so runs go without them: ' + ', '.join(refused))
    delivery_failed = [r for r in runs if (r.get('delivery') or {}).get('card_status') == 'failed']
    if delivery_failed:
        notes.append('A result card could not be posted (the run itself may have worked).')
    if any((r.get('delivery') or {}).get('push_status') == 'no_device' for r in runs):
        notes.append('Phone notifications are not turned on for any device, so results only show in the app.')
    if status_of(automation) != 'active':
        notes.append(f'The workflow is {status_of(automation)}, so it does not run on its schedule.')
    return notes or ['Nothing looks wrong.']


async def history(user_id: str, id: str, limit: int = 5) -> dict:
    """The workflow, its recent runs in detail (trigger, outcome, error, tools used, approvals waiting,
    how the result was delivered), skipped and interrupted runs, and a short diagnosis."""
    from open_webui.models.automations import AutomationRuns
    from open_webui.models.chats import Chats
    from open_webui.models.dana import DanaProposals, DanaWorkflowExecutions

    automation = await _require(user_id, id)
    user = await _user(user_id)
    limit = max(1, min(int(limit or 5), 20))
    runs = await AutomationRuns.get_by_automation(automation.id, limit=limit)
    run_list = await _run_views(runs)
    by_run = await DanaWorkflowExecutions.get_by_run_ids([run.id for run in runs])
    for view_, run in zip(run_list, runs):
        execution = by_run.get(run.id)
        view_['trigger'] = execution.trigger if execution else None
        view_['started_local'] = (
            datetime.fromtimestamp(execution.started_at, _tz(user.timezone)).isoformat(timespec='minutes')
            if execution
            else _local_iso(run.created_at, user.timezone)
        )
        view_['duration_seconds'] = (
            execution.finished_at - execution.started_at if execution and execution.finished_at else None
        )
        view_['tools'] = []
        view_['approvals_waiting'] = 0
        if run.chat_id and not run.chat_id.startswith('channel:'):
            row = await Chats.get_chat_metadata_by_id(run.chat_id)
            if row and row.user_id == user_id and row.current_message_id:
                message = await Chats.get_message_by_id_and_message_id(run.chat_id, row.current_message_id)
                view_['tools'] = _tool_activity(message)
            proposals = await DanaProposals.get_by_chat(user_id, run.chat_id)
            view_['approvals_waiting'] = sum(1 for p in proposals if p.status == 'pending')
    executions = await DanaWorkflowExecutions.list_for(automation.id, limit=limit * 2)
    _, _, refused = await allowed_tools(user, workflow_meta(automation).get('tools') or [])
    return {
        'workflow': await describe(automation, user.timezone),
        'running_now': execution_view(next((e for e in executions if e.status == 'running'), None)),
        'runs': run_list,
        'skipped_or_interrupted': [
            execution_view(e) for e in executions if e.status in ('skipped', 'interrupted')
        ],
        'diagnosis': _diagnose(automation, run_list, executions, refused),
    }


# Running: one execution at a time, claimed atomically

HEARTBEAT_SECONDS = 30
STALE_SECONDS = 5 * 60  # no heartbeat for this long: the process running it is gone
INTERRUPTED_ERROR = 'Interrupted: the server restarted while this ran'

_execution: ContextVar[Optional[str]] = ContextVar('dana_workflow_execution', default=None)
_background: set = set()


def _spawn(coro) -> None:
    """Run in the background, keeping a reference so the task is not collected half-way."""
    task = asyncio.get_running_loop().create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


def execution_view(execution) -> Optional[dict]:
    if execution is None:
        return None
    return {
        'id': execution.id,
        'trigger': execution.trigger,
        'status': execution.status,
        'started_at': execution.started_at,
        'finished_at': execution.finished_at,
        'run_id': execution.run_id,
        'chat_id': execution.chat_id,
        'detail': execution.detail,
    }


async def _heartbeat(execution_id: str) -> None:
    from open_webui.models.dana import DanaWorkflowExecutions

    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        try:
            if not await DanaWorkflowExecutions.beat(execution_id):
                return
        except Exception:
            log.debug('Workflow heartbeat failed', exc_info=True)


async def run_claimed(app, automation, execution_id: str, variables: Optional[dict] = None) -> None:
    """Run a claimed execution through the ordinary automation runner, beating its heartbeat, and close it."""
    from open_webui.models.dana import DanaWorkflowExecutions
    from open_webui.utils.automations import execute_automation

    token = _execution.set(execution_id)
    beat = asyncio.get_running_loop().create_task(_heartbeat(execution_id))
    try:
        await execute_automation(app, automation, variables)
    finally:
        beat.cancel()
        _execution.reset(token)
        # after_run closes it with the run's outcome; this only catches a run that ended without one.
        await DanaWorkflowExecutions.finish(execution_id, 'error', detail='The run ended without a recorded result')


async def claim_scheduled(app, automation, variables: Optional[dict] = None) -> bool:
    """Hook at the top of `execute_automation`. True when this call was handled here (an agent workflow that
    the scheduler fired: run under a claim, or skipped because it is already running); False to go on."""
    if not is_agent_workflow(automation) or _execution.get() is not None:
        return False
    from open_webui.models.dana import DanaWorkflowExecutions

    key = f'schedule:{automation.id}:{automation.last_run_at or automation.next_run_at or uuid4()}'
    claimed, existing = await DanaWorkflowExecutions.claim(automation.id, automation.user_id, 'schedule', key)
    if claimed is None:
        if existing is not None and existing.status == 'running' and existing.key != key:
            log.info('Workflow %s is still running (%s); its scheduled run is skipped', automation.id, existing.id)
            await DanaWorkflowExecutions.record_skip(
                automation.id,
                automation.user_id,
                'schedule',
                f'{key}:skipped',
                f'Skipped: the {existing.trigger} run started at {existing.started_at} was still going',
            )
        return True
    await run_claimed(app, automation, claimed.id, variables)
    return True


async def attach_chat(automation_id: str, chat_id: str) -> None:
    """Hook in the runner once the run's chat exists: tie the claimed execution to it, which is what lets
    dana_context verify the model call in that chat as this run."""
    execution_id = _execution.get()
    if not execution_id:
        return
    from open_webui.models.dana import DanaWorkflowExecutions

    execution = await DanaWorkflowExecutions.get_by_id(execution_id)
    if execution and execution.automation_id == automation_id and execution.status == 'running':
        await DanaWorkflowExecutions.update(execution_id, chat_id=chat_id)


# What a run may use: its tools, checked against the person's permissions at creation and at every run

# Always there in a run: time, reading the person's tasks and workflows, and proposing changes (which only
# ever become approval cards). Everything else must be listed on the workflow.
RUN_BASE_TOOLS = {
    'get_current_timestamp',
    'calculate_timestamp',
    'propose_actions',
    'list_my_tasks',
    'find_workflows',
    'get_workflow_history',
}
CAPABILITIES: dict[str, dict] = {
    'web_search': {
        'builtins': {'search_web', 'fetch_url'},
        'permission': 'features.web_search',
        'config': 'web.search.enable',
        'feature': 'web_search',
        'label': 'web search',
    },
    'calendar': {
        'builtins': {'search_calendar_events', 'find_free_slots'},
        'permission': 'features.calendar',
        'config': 'calendar.enable',
        'label': 'calendar (changes need approval)',
    },
    'tasks': {
        'builtins': {'list_my_tasks', 'update_my_task'},
        'permission': None,
        'config': None,
        'label': 'task list',
    },
    'memory': {
        'builtins': {'search_memories', 'list_memory_paths', 'read_memory_path', 'list_memories'},
        'permission': 'features.memories',
        'config': 'memories.enable',
        'label': 'memory (read only)',
    },
    'browser': {
        # The sandbox's browser tools (utils/dana_browser.py); available when the person may use its machine.
        'builtins': {'browser_tabs', 'browser_snapshot', 'browser_screenshot', 'browser_action'},
        'permission': None,
        'config': 'dana.browser',
        'label': 'web browser (opens and navigates websites; never submits anything unattended)',
    },
    'notes': {
        'builtins': {'search_notes', 'view_note'},
        'permission': 'features.notes',
        'config': 'notes.enable',
        'label': 'notes (read only)',
    },
}
ALIASES = {
    'search': 'web_search',
    'web': 'web_search',
    'internet': 'web_search',
    'todo': 'tasks',
    'memories': 'memory',
    'browse': 'browser',
    'website': 'browser',
    'websites': 'browser',
}
INTEGRATION_PREFIX = 'integration:'


async def _integrations() -> list[dict]:
    from open_webui.models.config import Config

    out = []
    for connection in await Config.get('tool_server.connections', []) or []:
        info = connection.get('info') or {}
        if connection.get('type') == 'mcp' and info.get('id'):
            out.append(connection)
    return out


async def _may(user, permission: Optional[str], config_key: Optional[str]) -> bool:
    from open_webui.models.config import Config
    from open_webui.utils.access_control import has_permission

    if config_key == 'dana.browser':
        from open_webui.utils import dana_browser

        return await dana_browser.available(user)
    if config_key and not await Config.get(config_key):
        return False
    if not permission or user.role == 'admin':
        return True
    return await has_permission(user.id, permission, await Config.get('user.permissions'))


async def _integration_allowed(user, connection: dict) -> bool:
    from open_webui.utils.access_control import has_connection_access

    if not (connection.get('config') or {}).get('enable'):
        return False
    try:
        return bool(await has_connection_access(user, connection))
    except Exception:
        return False


def _integration_name(connection: dict) -> str:
    info = connection.get('info') or {}
    return info.get('name') or info.get('id')


async def check_tools(user, tools: Optional[list]) -> list[str]:
    """The workflow's tools as stored names ("web_search", "integration:telegram-mcp"), refusing any the
    person may not use or that does not exist, with a message that lists what is available."""
    wanted = [str(tool).strip() for tool in (tools or []) if str(tool).strip()][:20]
    if not wanted:
        return []
    integrations = await _integrations()
    out, problems = [], []
    for raw in wanted:
        key = raw.casefold()
        key = ALIASES.get(key, key)
        if key in CAPABILITIES:
            spec = CAPABILITIES[key]
            if await _may(user, spec['permission'], spec['config']):
                out.append(key)
            else:
                problems.append(f'{raw}: not allowed for this account')
            continue
        bare = key.removeprefix(INTEGRATION_PREFIX).removeprefix('server:mcp:')
        match = next(
            (
                c
                for c in integrations
                if bare in ((c.get('info') or {}).get('id', '').casefold(), _integration_name(c).casefold())
            ),
            None,
        )
        if match is None:
            problems.append(f'{raw}: no such tool or integration')
        elif not await _integration_allowed(user, match):
            problems.append(f'{raw}: this account cannot use that integration')
        else:
            out.append(INTEGRATION_PREFIX + match['info']['id'])
    if problems:
        available = [k for k in sorted(CAPABILITIES) if await _may(user, CAPABILITIES[k]['permission'], CAPABILITIES[k]['config'])] + [
            INTEGRATION_PREFIX + c['info']['id'] for c in integrations if await _integration_allowed(user, c)
        ]
        raise WorkflowError('; '.join(problems) + '. Available: ' + ', '.join(available))
    return list(dict.fromkeys(out))


async def allowed_tools(user, stored: list) -> tuple[set[str], dict[str, dict], list[str]]:
    """At run time, the workflow's tools the person may still use: (builtin names, integrations by server id,
    refused names). Something revoked since the workflow was made is refused, not used."""
    builtins = set(RUN_BASE_TOOLS)
    integrations: dict[str, dict] = {}
    refused: list[str] = []
    connections = {c['info']['id']: c for c in await _integrations()}
    for name in stored or []:
        if name in CAPABILITIES:
            spec = CAPABILITIES[name]
            if await _may(user, spec['permission'], spec['config']):
                builtins |= spec['builtins']
            else:
                refused.append(name)
        elif name.startswith(INTEGRATION_PREFIX):
            server_id = name[len(INTEGRATION_PREFIX) :]
            connection = connections.get(server_id)
            if connection is not None and await _integration_allowed(user, connection):
                integrations[server_id] = connection
            else:
                refused.append(name)
        else:
            refused.append(name)
    return builtins, integrations, refused


RUN_PLAN_ERROR = 'This workflow run has no valid tool permission plan, so it did not run'


class RunPlanError(Exception):
    pass


def stored_tools(automation) -> list[str]:
    """The workflow's tool list as stored, or RunPlanError: a run never guesses its permissions."""
    if automation is None:
        raise RunPlanError('the workflow no longer exists')
    meta = workflow_meta(automation)
    if not isinstance(meta, dict) or 'tools' not in meta:
        raise RunPlanError('the workflow has no stored tool list')
    tools = meta.get('tools')
    if not isinstance(tools, list) or not all(isinstance(name, str) and name for name in tools):
        raise RunPlanError('the stored tool list is malformed')
    return tools


async def prepare_run(run_, metadata: dict, form_data: Optional[dict]) -> None:
    """Called by dana_context.bind for a verified run, before the pipeline picks tools: turn on exactly the
    features and integrations the workflow lists (and may still use), and note them for `guard_run_tools`.
    Fails closed: any problem raises, and the caller refuses the run."""
    from open_webui.models.automations import Automations

    if not isinstance(metadata, dict) or not isinstance(form_data, dict):
        raise RunPlanError('no request to prepare')
    automation = await Automations.get_by_id(run_.automation_id)
    tools = stored_tools(automation)
    if automation.user_id != run_.user_id:
        raise RunPlanError('the workflow belongs to someone else')
    user = await _user(run_.user_id)
    builtins, integrations, refused = await allowed_tools(user, tools)
    tool_ids = [f'server:mcp:{server_id}' for server_id in integrations]
    for holder in (metadata, form_data):
        if not isinstance(holder, dict):
            continue
        features = dict(holder.get('features') or {})
        for spec in CAPABILITIES.values():
            if spec.get('feature'):
                features[spec['feature']] = bool(spec['builtins'] & builtins)
        for other in ('image_generation', 'code_interpreter', 'video_generation'):
            features[other] = False
        holder['features'] = features
        holder['tool_ids'] = list(tool_ids)
    metadata['dana_run'] = {
        'automation_id': run_.automation_id,
        'name': automation.name,
        'builtins': sorted(builtins),
        'integrations': sorted(integrations),
        'refused': refused,
    }
    if refused:
        log.warning('Workflow %s run without tools it may no longer use: %s', run_.automation_id, refused)


def _mcp_server_of(name: str, server_ids) -> Optional[str]:
    for server_id in sorted(server_ids, key=len, reverse=True):
        if name.startswith(re.sub(r'[^a-zA-Z0-9_-]', '_', f'{server_id}_')):
            return server_id
    return None


def _mcp_tool_name(client, name: str, server_id: str) -> Optional[str]:
    for raw in (getattr(client, 'tool_definitions', None) or {}):
        if re.sub(r'[^a-zA-Z0-9_-]', '_', f'{server_id}_{raw}') == name:
            return raw
    return None


def _read_only(client, raw: str) -> bool:
    definition = (getattr(client, 'tool_definitions', None) or {}).get(raw) or {}
    return (definition.get('annotations') or {}).get('readOnlyHint') is True


def _awaiting_approval(user, automation_id: str, name: str, server_id: str, connection: dict, raw: str, metadata: dict):
    async def call(**arguments):
        from open_webui.utils import dana_actions

        proposal = await dana_actions.create_integration_proposal(
            user.id,
            user.timezone,
            server_id=server_id,
            server_name=_integration_name(connection),
            tool=raw,
            arguments=arguments,
            workflow_name=name,
            chat_id=metadata.get('chat_id'),
            message_id=metadata.get('message_id'),
        )
        await dana_actions.after_create(proposal)
        return {
            'status': 'awaiting_approval',
            'proposal_id': proposal.id,
            'message': 'Not done: this would change something outside Dana, so it now waits for the person '
            'to approve it on a card. Say so in your result.',
        }

    return call


async def guard_run_tools(request, user, tools_dict: dict, metadata: dict) -> None:
    """Hook where the pipeline has resolved every tool of a call. In a workflow run, keep only what the
    workflow lists (and the run basics), and make any integration call that is not declared read-only wait
    for the person's approval instead of running unattended. Outside a run it changes nothing."""
    from open_webui.utils import dana_context

    run_ = dana_context.run()
    if run_ is None:
        from open_webui.utils import dana_policy  # dana-hook: the agent's conversations follow the person's permissions

        await dana_policy.guard_agent_chat(user, tools_dict, metadata)
        return
    plan = (metadata or {}).get('dana_run')
    if not isinstance(plan, dict) or plan.get('automation_id') != run_.automation_id:
        # A verified run without its prepared plan never gets the default tools: it gets none, and stops.
        tools_dict.clear()
        raise RunPlanError('the run reached its tools without a prepared permission plan')
    builtins = set(plan.get('builtins') or [])
    connections = {c['info']['id']: c for c in await _integrations()}
    integrations = [server_id for server_id in plan.get('integrations') or [] if server_id in connections]
    from open_webui.utils import dana_policy  # dana-hook: what the person turned off applies to runs too

    try:
        policy = await dana_policy.load(user.id)
    except Exception:
        log.exception('Workflow %s: could not read the permissions, so it runs without integrations', run_.automation_id)
        policy, integrations = None, []
    for name, tool in list(tools_dict.items()):
        kind = tool.get('type')
        if kind == 'builtin':
            if name not in builtins or (policy is not None and name in dana_policy.WEB_TOOLS and dana_policy.web_mode(policy) == dana_policy.NEVER):
                tools_dict.pop(name)
            continue
        if kind == 'mcp':
            server_id = _mcp_server_of(name, integrations)
            raw = _mcp_tool_name(tool.get('client'), name, server_id) if server_id else None
            if server_id is None or raw is None:
                tools_dict.pop(name)
            elif (mode := dana_policy.resolve(policy, server_id, raw, dana_policy.classify(tool.get('client'), raw), unattended=True)) == dana_policy.NEVER:
                tools_dict.pop(name)
            elif mode == dana_policy.ASK:
                tools_dict[name] = {
                    **tool,
                    'callable': _awaiting_approval(
                        user, run_.automation_id, plan.get('name') or '', server_id, connections[server_id], raw, metadata
                    ),
                }
            continue
        if kind == 'terminal' and name in builtins and name in CAPABILITIES['browser']['builtins']:
            continue  # the browser, when the workflow lists it (the machine is the browser's: dana_browser)
        # Workspace tools, OpenAPI servers, other machine tools: not something a workflow can list.
        tools_dict.pop(name)


INTEGRATION_CALL_TIMEOUT = 120  # seconds; well inside the approval claim's lifetime


async def call_integration(user_id: str, server_id: str, tool: str, arguments: dict):
    """Make one approved integration call for the person, after checking again that they may."""
    from open_webui.main import app
    from open_webui.utils.automations import _build_request
    from open_webui.utils.tools import connect_mcp_server

    user = await _user(user_id)
    connection = next((c for c in await _integrations() if c['info']['id'] == server_id), None)
    if connection is None or not await _integration_allowed(user, connection):
        from open_webui.utils.dana_actions import ProposalError

        raise ProposalError('you can no longer use that integration')
    result = await connect_mcp_server(_build_request(app), server_id, user, {'__metadata__': {}})
    if result is None:
        from open_webui.utils.dana_actions import ProposalError

        raise ProposalError('the integration could not be reached')
    client, _ = result
    try:
        # Checked again right before the call: the action must still be offered by the integration.
        definitions = getattr(client, 'tool_definitions', None) or {}
        if definitions and tool not in definitions:
            from open_webui.utils.dana_actions import ProposalError

            raise ProposalError('that action is no longer offered by the integration; nothing was sent')
        from open_webui.utils import dana_policy  # dana-hook: turned off since the card was made

        await dana_policy.refuse_if_never(user_id, server_id, tool, client)
        # The raw answer (its isError flag, error text, ids and structured content), within a time limit:
        # a call that never answers is reported as unverified rather than left running.
        return await asyncio.wait_for(client.call_tool_raw(tool, arguments), timeout=INTEGRATION_CALL_TIMEOUT)
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


# After a run: the result card and the notification

DESTINATIONS = ('conversation', 'conversation_silent', 'origin', 'notification')
DESTINATION_TEXT = {
    'conversation': 'a result card in its channel (the main conversation if it has none), and a phone notification',
    'conversation_silent': 'a result card in its channel (the main conversation if it has none), without a notification',
    'origin': 'a result card in the conversation where it was set up, and a phone notification',
    'notification': 'a phone notification only; the full result stays in the run',
}
LEASE_SECONDS = 15 * 60  # covers waiting for a reply in the conversation to finish
MAX_ATTEMPTS = 5
RECOVER_EVERY = 60
_recovering = False
_last_recover = 0.0


def destination_of(automation) -> str:
    value = workflow_meta(automation).get('deliver') or 'conversation'
    return value if value in DESTINATIONS else 'conversation'


def clean_destination(value: Optional[str]) -> str:
    value = (value or 'conversation').strip().casefold()
    value = {'chat': 'conversation', 'silent': 'conversation_silent', 'push': 'notification', 'here': 'origin'}.get(
        value, value
    )
    if value not in DESTINATIONS:
        raise WorkflowError('deliver must be one of: ' + ', '.join(DESTINATIONS))
    return value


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
    from open_webui.runs import has_active_runs

    redis = getattr(getattr(app, 'state', None), 'redis', None)
    deadline = time.monotonic() + PRIMARY_WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            if not await has_active_runs(redis, chat_id):
                return
        except Exception:
            return
        await asyncio.sleep(5)


def card_message_id(run_id: str) -> str:
    """The same id for the same run, every time: a retried delivery finds its card instead of adding one."""
    return str(uuid5(NAMESPACE_URL, f'dana-workflow-result:{run_id}'))


async def _card_chat(app, user, automation, destination: str) -> str:
    from open_webui.utils.dana_agent import ensure_primary
    from open_webui.utils.dana_context import is_agent_chat

    if destination == 'origin':
        origin = workflow_meta(automation).get('created_in_chat')
        if origin and await is_agent_chat(user.id, origin):
            return origin
    channel = await channel_of(automation)
    if channel is not None:
        return channel.chat_id
    return await ensure_primary(app, None, user)


async def post_card(app, user, automation, run, summary: str, chat_id: Optional[str] = None) -> tuple[str, str]:
    """Append the result card at the end of an agent conversation (its channel, else the main one), once per
    run; returns (chat_id, message_id)."""
    from open_webui.utils.dana_channels import post_note

    chat_id = chat_id or await _card_chat(app, user, automation, 'conversation')
    return await post_note(
        app,
        user,
        chat_id,
        card_message_id(run.id),
        summary,
        {
            'workflow_result': {
                'automation_id': automation.id,
                'name': automation.name,
                'run_id': run.id,
                'run_chat_id': run.chat_id,
                'status': run.status,
                'error': run.error,
            }
        },
    )


def _push_text(user, automation, run, summary: str) -> tuple[str, str]:
    from open_webui.utils.push_notify import user_language

    fa = user_language(user) == 'fa'
    if run.status == 'success':
        body = summary or ('انجام شد' if fa else 'Done')
    else:
        body = ('اجرا نشد: ' if fa else 'Did not work: ') + (run.error or '')
    return automation.name[:120], body[:240]


async def _get_run(run_id: str):
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.automations import AutomationRun, AutomationRunModel

    async with get_async_db_context() as db:
        row = await db.get(AutomationRun, run_id)
        return AutomationRunModel.model_validate(row) if row else None


async def _earlier_push_status(user_id: str, dedupe_key: str) -> str:
    """The notification was claimed by an earlier attempt: report what became of it, never send it again."""
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.push import PushDelivery
    from sqlalchemy import select

    async with get_async_db_context() as db:
        status = await db.scalar(
            select(PushDelivery.status).where(PushDelivery.user_id == user_id, PushDelivery.dedupe_key == dedupe_key)
        )
    return 'failed' if status in (None, 'pending') else status


async def deliver(app, delivery_id: str) -> Optional[dict]:
    """Finish one delivery: post the card and send the notification as its destination asks. Safe to call
    any number of times, from any worker, before or after a restart: the lease lets one at a time through,
    the card is found by its id if it is already there, and the notification is claimed once per run."""
    from open_webui.models.automations import Automations
    from open_webui.models.dana import DanaWorkflowDeliveries
    from open_webui.utils.push_notify import notify_user

    delivery = await DanaWorkflowDeliveries.lease(delivery_id, LEASE_SECONDS)
    if delivery is None:
        return None
    fields: dict[str, Any] = {'lease_until': None}
    try:
        automation = await Automations.get_by_id(delivery.automation_id)
        run = await _get_run(delivery.run_id)
        if automation is None or run is None:
            fields.update(card_status='skipped', push_status='skipped', error='The workflow or its run is gone')
            return None
        user = await _user(automation.user_id)
        destination = delivery.destination or destination_of(automation)
        summary = delivery.summary
        if summary is None:
            summary = summarise(await _run_reply(run.chat_id)) if run.status == 'success' else (run.error or 'Failed')
            fields['summary'] = summary
        last_try = delivery.attempts >= MAX_ATTEMPTS
        card_chat_id = delivery.card_chat_id

        if delivery.card_status == 'pending':
            if destination == 'notification':
                fields['card_status'] = 'skipped'
            else:
                try:
                    target = await _card_chat(app, user, automation, destination)
                    card_chat_id, message_id = await post_card(app, user, automation, run, summary, target)
                    fields.update(card_status='posted', card_chat_id=card_chat_id, card_message_id=message_id)
                except Exception as e:
                    log.exception('Could not post the result of workflow %s', automation.id)
                    fields['error'] = str(e)[:500]
                    if last_try:
                        fields['card_status'] = 'failed'

        if delivery.push_status == 'pending':
            if destination == 'conversation_silent':
                fields['push_status'] = 'skipped'
            else:
                dedupe_key = f'workflow:{run.id}'
                try:
                    title, body = _push_text(user, automation, run, summary)
                    if card_chat_id and destination != 'notification':
                        url = f'/c/{card_chat_id}'
                    elif run.chat_id and not run.chat_id.startswith('channel:'):
                        url = f'/c/{run.chat_id}'
                    else:
                        url = '/agent/work'
                    result = await notify_user(
                        user,
                        kind='workflow',
                        dedupe_key=dedupe_key,
                        title=title,
                        body=body,
                        url=url,
                        tag=f'workflow:{automation.id}',
                    )
                    fields['push_status'] = (
                        (result or {}).get('status') or 'skipped'
                        if result is not None
                        else await _earlier_push_status(user.id, dedupe_key)
                    )
                except Exception as e:
                    log.exception('Could not notify about workflow %s', automation.id)
                    fields['error'] = (fields.get('error') or str(e))[:500]
                    # The notification may have been claimed before the failure: it is never sent twice, so
                    # whatever happened to it is final.
                    fields['push_status'] = await _earlier_push_status(user.id, dedupe_key)
        return fields
    finally:
        saved = await DanaWorkflowDeliveries.update(delivery.id, **fields)
        try:
            await _emit(delivery.user_id)
        except Exception:
            pass
        if saved is not None:
            fields['_saved'] = saved.model_dump()


async def after_run(app, automation_id: str, run) -> None:
    """Called (awaited) right after every run is recorded; does nothing for Chat automations. Closes the
    run's execution and writes its delivery as pending before anything is sent, so a restart from here on
    leaves a row that `recover` finishes; the sending itself happens in the background."""
    try:
        from open_webui.models.automations import Automations
        from open_webui.models.dana import DanaWorkflowDeliveries, DanaWorkflowExecutions

        if run is None:
            return
        automation = await Automations.get_by_id(automation_id)
        if not is_agent_workflow(automation):
            return
        execution_id = _execution.get()
        if execution_id:
            await DanaWorkflowExecutions.finish(
                execution_id,
                'done' if run.status == 'success' else 'error',
                run_id=run.id,
                chat_id=run.chat_id,
                detail=(run.error or '')[:500] or None,
            )
        delivery = await DanaWorkflowDeliveries.open(run.id, automation.id, automation.user_id, destination_of(automation))
        _spawn(_deliver_quietly(app, delivery.id))
    except Exception:
        log.exception('Could not record the delivery of workflow %s', automation_id)


async def _deliver_quietly(app, delivery_id: str) -> None:
    try:
        await deliver(app, delivery_id)
    except Exception:
        log.exception('Delivering workflow result %s failed', delivery_id)


async def _missing_deliveries(since_ns: int) -> list:
    """Recent runs of agent workflows that never got a delivery row (a crash right after the run was saved)."""
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.automations import Automation, AutomationRun, AutomationRunModel
    from open_webui.models.dana import DanaWorkflowDelivery
    from sqlalchemy import select

    async with get_async_db_context() as db:
        rows = (
            await db.execute(
                select(AutomationRun, Automation)
                .join(Automation, Automation.id == AutomationRun.automation_id)
                .outerjoin(DanaWorkflowDelivery, DanaWorkflowDelivery.run_id == AutomationRun.id)
                .where(
                    AutomationRun.created_at >= since_ns,
                    Automation.meta[SCOPE_KEY].as_string() == AGENT,
                    DanaWorkflowDelivery.id.is_(None),
                )
                .limit(50)
            )
        ).all()
        return [(AutomationRunModel.model_validate(run), automation) for run, automation in rows]


async def recover(app) -> dict:
    """Finish what a restart or crash left behind: runs whose process died (closed as interrupted, and the
    person told), deliveries never written or never finished. Safe to run on every worker at once."""
    from open_webui.models.automations import AutomationRuns
    from open_webui.models.dana import DanaWorkflowDeliveries, DanaWorkflowExecutions

    done = {'interrupted': 0, 'opened': 0, 'delivered': 0}
    now = int(time.time())
    for execution in await DanaWorkflowExecutions.get_stale(now - STALE_SECONDS):
        if not await DanaWorkflowExecutions.finish(execution.id, 'interrupted', detail=INTERRUPTED_ERROR):
            continue
        done['interrupted'] += 1
        run = await AutomationRuns.insert(execution.automation_id, 'error', chat_id=execution.chat_id, error=INTERRUPTED_ERROR)
        if run is not None:
            await DanaWorkflowExecutions.update(execution.id, run_id=run.id)
            await after_run(app, execution.automation_id, run)
    for run, automation in await _missing_deliveries((now - 24 * 3600) * 1_000_000_000):
        delivery = await DanaWorkflowDeliveries.open(run.id, automation.id, automation.user_id, destination_of(automation))
        done['opened'] += 1
        await _deliver_quietly(app, delivery.id)
    for delivery in await DanaWorkflowDeliveries.get_open():
        if await deliver(app, delivery.id) is not None:
            done['delivered'] += 1
    from open_webui.utils import dana_actions

    done['approvals'] = await dana_actions.settle_stale()
    return done


def maybe_recover(app) -> None:
    """Hook in the scheduler loop: run `recover` at start and then about once a minute, never twice at once."""
    global _recovering, _last_recover
    if _recovering or time.monotonic() - _last_recover < RECOVER_EVERY:
        return
    _recovering, _last_recover = True, time.monotonic()

    async def go():
        global _recovering
        try:
            result = await recover(app)
            if any(result.values()):
                log.info('Workflow recovery: %s', result)
        except Exception:
            log.exception('Workflow recovery failed')
        finally:
            _recovering = False

    try:
        _spawn(go())
    except RuntimeError:  # pragma: no cover - no loop
        _recovering = False
