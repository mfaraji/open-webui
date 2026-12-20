"""Dana proposals: check what Dana suggests, then apply only what the user approved.

Flow: the propose_actions tool calls `build_items` (nothing is written), stores a proposal and the chat shows
an approval card. The card calls `apply_proposal` with the item ids the user ticked. Every item records its own
outcome, so retrying a partly failed proposal re-runs only the failed items, and created tasks carry an
origin_key so even a crashed apply cannot create one twice.
"""

import json
import hashlib
import logging
import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Optional
from zoneinfo import ZoneInfo

from open_webui.models.dana import DanaProposalModel, DanaProposals, DanaTasks

log = logging.getLogger(__name__)

MAX_ITEMS = 30
NS = 1_000_000_000
KINDS = ('task', 'event_create', 'event_update', 'event_delete', 'channel_delete')
# Made only by the server (a workflow run asking to change something through an external integration), never
# by propose_actions: the model cannot hand the person an arbitrary integration call to approve.
INTEGRATION_CALL = 'integration_call'
# Item states:
#   proposed   waiting for the person
#   executing  saved just before the change is made; still there after a crash, it is never re-run blindly
#   done       confirmed: there is evidence (the id of what was made, or the integration's own success)
#   failed     known not to have happened (refused, or the integration reported an error): safe to retry
#   unverified the outcome is unknown (no answer, a timeout, an answer without confirmation): it may have
#              happened, so it is only re-sent when the person explicitly chooses to, after checking
#   skipped    not approved
RETRYABLE = ('proposed', 'failed')
# Changes made in Dana's own tables are idempotent per item (a second attempt finds the first one's
# result), so an interrupted one can simply be tried again; an external call cannot.
LOCAL_KINDS = ('task', 'event_create', 'event_update', 'event_delete', 'channel_delete')


class ProposalError(ValueError):
    """Refused or reported as failed: nothing was changed."""


class Uncertain(Exception):
    """The change may or may not have happened (no answer, a timeout, an answer that confirms nothing)."""

    def __init__(self, message: str, result=None):
        super().__init__(message)
        self.result = result


def user_tz(timezone: Optional[str]) -> ZoneInfo:
    if timezone:
        try:
            return ZoneInfo(timezone)
        except Exception:
            pass
    return ZoneInfo('UTC')


def parse_local(value: Any, tz: ZoneInfo, *, field: str, end_of_day: bool = False) -> int:
    """'2026-12-10 09:30', '2026-12-10T09:30' or '2026-12-10' in the user's zone -> ns."""
    text = str(value or '').strip()
    if not text:
        raise ProposalError(f'{field} is required')
    try:
        if len(text) == 10:
            day = date.fromisoformat(text)
            moment = datetime(day.year, day.month, day.day, 23, 59) if end_of_day else datetime(
                day.year, day.month, day.day
            )
        else:
            moment = datetime.fromisoformat(text.replace(' ', 'T', 1))
    except ValueError:
        raise ProposalError(f'{field} "{text}" is not a date like "2026-12-10 09:30"')
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=tz)
    return int(moment.timestamp()) * NS


def local_text(ns: Optional[int], tz: ZoneInfo, *, all_day: bool = False) -> Optional[str]:
    if ns is None:
        return None
    moment = datetime.fromtimestamp(ns / NS, tz=tz)
    return moment.strftime('%Y-%m-%d') if all_day else moment.strftime('%Y-%m-%d %H:%M')


def item_id(proposal_id: str, index: int) -> str:
    return hashlib.sha256(f'{proposal_id}:{index}'.encode()).hexdigest()[:12]


async def can_write_calendar(user_id: str, calendar) -> bool:
    """Owner, or a write grant. Unlike the generic tools there is no admin bypass: Dana acts for one person."""
    if calendar is None:
        return False
    if calendar.user_id == user_id:
        return True
    from open_webui.models.access_grants import AccessGrants
    from open_webui.models.groups import Groups

    groups = {g.id for g in await Groups.get_groups_by_member_id(user_id, include_inherited=True)}
    return await AccessGrants.has_access(
        user_id=user_id, resource_type='calendar', resource_id=calendar.id, permission='write', user_group_ids=groups
    )


async def default_calendar_id(user_id: str) -> Optional[str]:
    from open_webui.models.calendar import Calendars

    calendars = [c for c in await Calendars.get_calendars_by_user(user_id) if c.user_id == user_id]
    chosen = next((c for c in calendars if c.is_default), None) or (calendars[0] if calendars else None)
    return chosen.id if chosen else None


async def _owned_event(user_id: str, event_id: Any):
    from open_webui.models.calendar import CalendarEvents, Calendars

    event = await CalendarEvents.get_event_by_id(str(event_id or '').strip()) if event_id else None
    if not event or not await can_write_calendar(user_id, await Calendars.get_calendar_by_id(event.calendar_id)):
        # Same message whether it is missing or someone else's: ids must not leak across users.
        raise ProposalError(f'event "{event_id}" was not found in your calendar')
    return event


def _alert(value: Any, default: Optional[int]) -> Optional[int]:
    if value is None or value == '':
        return default
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ProposalError(f'reminder_minutes "{value}" must be a number')
    if minutes > 7 * 24 * 60:
        raise ProposalError('reminder_minutes can be at most 7 days')
    return minutes


async def _repeat(value: Any) -> Optional[str]:
    from open_webui.tools.builtin import _check_repeat

    try:
        return await _check_repeat(value)
    except ValueError as e:
        raise ProposalError(str(e))


async def _event_preview(start_ns: int, rrule: Optional[str], tz: ZoneInfo, all_day: bool) -> list[str]:
    if not rrule:
        return [local_text(start_ns, tz, all_day=all_day)]
    from open_webui.utils.calendar import expand_recurring_event

    instances = expand_recurring_event(
        {'id': 'preview', 'start_at': start_ns, 'end_at': None, 'rrule': rrule},
        start_ns,
        start_ns + 400 * 24 * 3600 * NS,
        tz=tz.key,
        max_instances=3,
    )
    return [local_text(i['start_at'], tz, all_day=all_day) for i in instances] or [local_text(start_ns, tz)]


async def build_item(raw: dict, user_id: str, tz: ZoneInfo, calendar_id: Optional[str]) -> dict:
    """Check one suggested change and turn it into a stored item: `apply` holds exact values, `show` local text."""
    if hasattr(raw, 'model_dump'):
        raw = raw.model_dump(exclude_none=True)
    if not isinstance(raw, dict):
        raise ProposalError('each item must be an object')
    kind = str(raw.get('kind') or '').strip()
    if kind not in KINDS:
        raise ProposalError(f'kind must be one of {", ".join(KINDS)}')
    title = str(raw.get('title') or '').strip()[:300]

    if kind == 'channel_delete':
        from open_webui.utils import dana_channels

        try:
            channel = await dana_channels.resolve(user_id, raw.get('channel') or title)
        except LookupError as e:
            raise ProposalError(str(e))
        if channel is None:
            raise ProposalError('the main conversation cannot be deleted')
        workflows = [w['name'] for w in await _channel_work(user_id, channel.id)]
        return {
            'kind': kind,
            'apply': {'channel_id': channel.id, 'chat_id': channel.chat_id},
            'show': {'title': channel.name, 'workflows': workflows},
        }

    if kind == 'task':
        if not title:
            raise ProposalError('a task needs a title')
        due = raw.get('due')
        due_ns = parse_local(due, tz, field='due', end_of_day=True) if due else None
        notes = str(raw.get('notes') or '').strip()[:4000] or None
        return {
            'kind': kind,
            'apply': {'title': title, 'notes': notes, 'due_at': due_ns},
            'show': {'title': title, 'notes': notes, 'due': local_text(due_ns, tz)},
        }

    if kind == 'event_create':
        if not title:
            raise ProposalError('an event needs a title')
        if not calendar_id:
            raise ProposalError('you have no calendar to add events to')
        all_day = str(raw.get('all_day')).lower() in ('true', '1', 'yes')
        start_ns = parse_local(raw.get('start'), tz, field='start')
        if raw.get('end'):
            end_ns = parse_local(raw.get('end'), tz, field='end')
            if end_ns <= start_ns:
                raise ProposalError('end must be after start')
        else:
            end_ns = None if all_day else start_ns + 3600 * NS
        rrule = await _repeat(raw.get('repeat'))
        alert = _alert(raw.get('reminder_minutes'), 10)
        values = {
            'calendar_id': calendar_id,
            'title': title,
            'description': (str(raw.get('description') or '').strip() or None),
            'location': (str(raw.get('location') or '').strip() or None),
            'start_at': start_ns,
            'end_at': end_ns,
            'all_day': all_day,
            'rrule': rrule,
            'alert_minutes': alert,
        }
        return {
            'kind': kind,
            'apply': values,
            'show': {
                'title': title,
                'start': local_text(start_ns, tz, all_day=all_day),
                'end': local_text(end_ns, tz, all_day=all_day),
                'all_day': all_day,
                'repeat': rrule,
                'next': await _event_preview(start_ns, rrule, tz, all_day),
                'reminder_minutes': alert,
                'location': values['location'],
            },
        }

    event = await _owned_event(user_id, raw.get('event_id'))
    before = {
        'title': event.title,
        'start': local_text(event.start_at, tz, all_day=event.all_day),
        'end': local_text(event.end_at, tz, all_day=event.all_day),
        'repeat': event.rrule or None,
    }
    if kind == 'event_delete':
        return {'kind': kind, 'apply': {'event_id': event.id}, 'show': {'title': event.title, 'before': before}}

    changes: dict[str, Any] = {}
    if title:
        changes['title'] = title
    if raw.get('start'):
        changes['start_at'] = parse_local(raw.get('start'), tz, field='start')
    if raw.get('end'):
        changes['end_at'] = parse_local(raw.get('end'), tz, field='end')
    elif 'start_at' in changes and event.end_at:
        # Moving an event keeps its length.
        changes['end_at'] = changes['start_at'] + (event.end_at - event.start_at)
    if changes.get('end_at') is not None and changes['end_at'] <= changes.get('start_at', event.start_at):
        raise ProposalError('end must be after start')
    if raw.get('repeat') is not None:
        changes['rrule'] = (await _repeat(raw.get('repeat'))) or ''
    if raw.get('reminder_minutes') is not None:
        changes['alert_minutes'] = _alert(raw.get('reminder_minutes'), None)
    for key in ('description', 'location'):
        if raw.get(key) is not None:
            changes[key] = str(raw.get(key)).strip()
    if not changes:
        raise ProposalError(f'nothing to change for event "{event.title}"')
    start_ns = changes.get('start_at', event.start_at)
    rrule = changes['rrule'] if 'rrule' in changes else (event.rrule or None)
    return {
        'kind': kind,
        'apply': {'event_id': event.id, **changes},
        'show': {
            'title': changes.get('title', event.title),
            'before': before,
            'start': local_text(start_ns, tz, all_day=event.all_day),
            'end': local_text(changes.get('end_at', event.end_at), tz, all_day=event.all_day),
            'repeat': rrule or None,
            'next': await _event_preview(start_ns, rrule or None, tz, event.all_day)
            if ('start_at' in changes or 'rrule' in changes)
            else None,
            'reminder_minutes': changes.get('alert_minutes'),
        },
    }


async def create_proposal(
    user_id: str,
    timezone: Optional[str],
    title: str,
    raw_items: list,
    *,
    chat_id: Optional[str] = None,
    message_id: Optional[str] = None,
) -> DanaProposalModel:
    """Check every item first; one bad item rejects the whole proposal so the model can fix and resend it."""
    from uuid import uuid4

    if not isinstance(raw_items, list) or not raw_items:
        raise ProposalError('items must be a non-empty list')
    if len(raw_items) > MAX_ITEMS:
        raise ProposalError(f'at most {MAX_ITEMS} items per proposal')
    tz = user_tz(timezone)
    calendar_id = None
    if any((getattr(r, 'kind', None) or (r.get('kind') if isinstance(r, dict) else None)) == 'event_create' for r in raw_items):
        calendar_id = await default_calendar_id(user_id)
    proposal_id = str(uuid4())
    items, errors = [], []
    for index, raw in enumerate(raw_items):
        try:
            item = await build_item(raw, user_id, tz, calendar_id)
        except ProposalError as e:
            errors.append(f'item {index + 1}: {e}')
            continue
        items.append({'id': item_id(proposal_id, index), **item, 'status': 'proposed', 'result': None, 'error': None})
    if errors:
        raise ProposalError('; '.join(errors))
    return await DanaProposals.create(
        user_id,
        (str(title or '').strip() or 'Proposed changes')[:200],
        items,
        chat_id=chat_id,
        message_id=message_id,
        time_zone=tz.key,
        id=proposal_id,
    )


# What an external call will do, in words the card can show before anything happens. Read only from the
# request itself (the tool's name and the arguments it will be called with); a tool this does not recognise
# gets no summary, and the card shows the exact request instead. Recipients are never guessed.

_MESSAGE_WORDS = ('mail', 'message', 'draft', 'reply', 'forward', 'email', 'post', 'chat')
_SEND_VERBS = (('forward', 'forward'), ('reply', 'reply'), ('send', 'send'), ('post', 'send'), ('draft', 'draft'))
_EVENT_VERBS = (('delete', 'delete'), ('cancel', 'delete'), ('respond', 'respond'), ('update', 'update'), ('create', 'create'))
_RECIPIENT_KEYS = ('to', 'cc', 'bcc', 'recipient', 'recipients', 'attendees', 'channel', 'channel_id', 'user', 'email')
_CONTENT_KEYS = ('subject', 'body', 'message', 'text', 'content', 'title', 'summary', 'description', 'attachments', 'files')
_EDITABLE_MESSAGE = ('subject', 'body', 'message', 'text', 'content')
_EDITABLE_EVENT = ('title', 'summary', 'description')
MAX_EDIT_CHARS = 20_000
PREVIEW_CHARS = 400


def _names_in(value: Any, limit: int = 20) -> list[str]:
    """Strings in an argument that may be one value, a list, or objects with an email/name."""
    found: list[str] = []
    if isinstance(value, str):
        found = [part.strip() for part in value.replace(';', ',').split(',') if part.strip()]
    elif isinstance(value, (list, tuple)):
        for entry in value:
            found.extend(_names_in(entry, limit))
    elif isinstance(value, dict):
        for key in ('email', 'address', 'name', 'id'):
            if isinstance(value.get(key), str) and value[key].strip():
                found.append(value[key].strip())
                break
    return found[:limit]


def effects_of(tool: str, arguments: Any) -> Optional[dict]:
    """{kind: message|calendar, verb, recipients, fields, editable} for a recognised call, else None."""
    if not isinstance(arguments, dict):
        return None
    words = [w for w in re.split(r'[^a-z]+', str(tool or '').lower()) if w]
    joined = ' '.join(words)
    if 'event' in words or 'calendar' in words:
        kind, verbs, editable_keys = 'calendar', _EVENT_VERBS, _EDITABLE_EVENT
    elif any(word in joined for word in _MESSAGE_WORDS):
        kind, verbs, editable_keys = 'message', _SEND_VERBS, _EDITABLE_MESSAGE
    else:
        return None
    verb = next((name for word, name in verbs if word in words), None)
    if verb is None:
        return None
    recipients: list[str] = []
    for key in _RECIPIENT_KEYS:
        if key in arguments:
            recipients.extend(_names_in(arguments[key]))
    fields = [key for key in _CONTENT_KEYS if arguments.get(key) not in (None, '', [], {})]
    editable = [key for key in editable_keys if isinstance(arguments.get(key), str)]
    preview = next((arguments[key] for key in ('body', 'message', 'text', 'content', 'description') if isinstance(arguments.get(key), str)), '')
    return {
        'kind': kind,
        'verb': verb,
        'recipients': list(dict.fromkeys(recipients))[:20],
        'fields': fields,
        'preview': preview[:PREVIEW_CHARS],
        'editable': editable,
    }


async def create_integration_proposal(
    user_id: str,
    timezone: Optional[str],
    *,
    server_id: str,
    server_name: str,
    tool: str,
    arguments: dict,
    workflow_name: str,
    chat_id: Optional[str] = None,
    message_id: Optional[str] = None,
) -> DanaProposalModel:
    """An approval card for one call that would change something through an external integration (send a
    message, edit a document...). Nothing is sent until the person approves it; the call is then made with
    exactly these arguments, after checking again that they may still use the integration."""
    from uuid import uuid4

    from open_webui.utils.json_codec import JSONCodec

    tz = user_tz(timezone)
    proposal_id = str(uuid4())
    shown = JSONCodec.dumps(arguments, ensure_ascii=False)
    item = {
        'id': item_id(proposal_id, 0),
        'kind': INTEGRATION_CALL,
        'apply': {'server_id': server_id, 'tool': tool, 'arguments': arguments},
        'show': {
            'title': f'{server_name}: {tool}',
            'integration': server_name,
            'tool': tool,
            'details': shown if len(shown) <= 2000 else shown[:2000] + ' …',
            'workflow': workflow_name,
            'effects': effects_of(tool, arguments),
        },
        'status': 'proposed',
        'result': None,
        'error': None,
    }
    return await DanaProposals.create(
        user_id,
        f'{workflow_name}: {server_name}'[:200],
        [item],
        chat_id=chat_id,
        message_id=message_id,
        time_zone=tz.key,
        id=proposal_id,
    )


def _result_payloads(result) -> list:
    """The structured parts of an MCP tool result: JSON objects found in its text parts, and dict parts
    (the raw result's structuredContent included)."""
    if isinstance(result, dict) and isinstance(result.get('content'), list):
        parts = list(result['content'])
        if isinstance(result.get('structuredContent'), dict):
            parts.append(result['structuredContent'])
    else:
        parts = result if isinstance(result, list) else [result]
    found = []
    for part in parts:
        if isinstance(part, dict) and part.get('type') == 'text':
            try:
                value = json.loads(part.get('text') or '')
            except (TypeError, ValueError):
                continue
            if isinstance(value, dict):
                found.append(value)
        elif isinstance(part, dict):
            found.append(part)
    return found


def _confirmation_token(result) -> Optional[str]:
    for payload in _result_payloads(result):
        token = payload.get('confirmation_token')
        if isinstance(token, str) and token and 'confirm' in json.dumps(payload).lower():
            return token
    return None


def _result_texts(result) -> list[str]:
    parts = result.get('content') if isinstance(result, dict) and isinstance(result.get('content'), list) else result
    parts = parts if isinstance(parts, list) else [parts]
    return [str(p.get('text') or '') for p in parts if isinstance(p, dict) and p.get('type') == 'text']


ID_KEYS = (
    'id', 'message_id', 'messageId', 'event_id', 'eventId', 'draft_id', 'draftId', 'thread_id', 'threadId',
    'invoice_id', 'invoiceId', 'timesheet_id', 'timesheetId', 'expense_id', 'expenseId', 'task_id', 'taskId',
    'uid', 'ts', 'file_id', 'fileId',
)
LINK_KEYS = ('url', 'link', 'htmlLink', 'web_url', 'webUrl', 'permalink')
SUCCESS_STATUSES = ('sent', 'success', 'succeeded', 'ok', 'created', 'updated', 'deleted', 'done', 'delivered', 'completed', 'scheduled')


def _evidence(result) -> Optional[dict]:
    """What shows the integration did it: an id or link of what it made or changed, or its own explicit
    success. None when the answer confirms nothing (a bare "ok" text is not evidence)."""
    found: dict = {}
    for payload in _result_payloads(result):
        for value in [payload] + [v for v in payload.values() if isinstance(v, dict)]:
            for key in ID_KEYS:
                if key in value and value[key] not in (None, '', [], {}) and 'id' not in found:
                    found['id'] = str(value[key])[:200]
            for key in LINK_KEYS:
                if isinstance(value.get(key), str) and value[key].startswith('http') and 'link' not in found:
                    found['link'] = value[key][:500]
        status = str(payload.get('status') or '').lower()
        if status in SUCCESS_STATUSES or payload.get('ok') is True or payload.get('success') is True:
            found.setdefault('status', status or 'ok')
    return found or None


def _result_error(result) -> Optional[str]:
    if isinstance(result, dict) and result.get('isError') is True:
        return ('\n'.join(t for t in _result_texts(result) if t) or 'the integration reported an error')[:300]
    for payload in _result_payloads(result):
        if payload.get('isError') is True or str(payload.get('status') or '').lower() in ('error', 'failed'):
            return str(payload.get('error') or payload.get('message') or payload.get('detail') or 'the integration reported an error')[:300]
        if payload.get('error') and not payload.get('ok', False):
            return str(payload.get('error'))[:300]
    return None


async def _apply_integration_call(user_id: str, values: dict) -> dict:
    """One approved call. Done only when the integration says it did it: an error, or a call that still
    waits for its own confirmation, is a failure (never shown as done). Some integrations ask to confirm
    with a token first; the person's approval on the card is that explicit yes for exactly these arguments,
    so the call is repeated once with the token."""
    from open_webui.utils import dana_workflows

    async def call(args: dict):
        try:
            return await dana_workflows.call_integration(user_id, values['server_id'], values['tool'], args)
        except ProposalError:
            raise  # refused before anything was sent
        except Exception as e:  # sent, but no answer: it may have happened
            raise Uncertain(f'No answer from the integration ({str(e)[:200] or type(e).__name__})')

    arguments = dict(values.get('arguments') or {})
    result = await call(arguments)
    token = _confirmation_token(result)
    if token and not arguments.get('confirmation_token'):
        result = await call({**arguments, 'confirmation_token': token})
        if _confirmation_token(result):
            raise ProposalError('The integration still asks for confirmation; nothing was done')
    error = _result_error(result)
    if error:
        raise ProposalError(error)
    output = _bounded(result)
    evidence = _evidence(result)
    if not evidence:
        raise Uncertain('The integration answered without confirming it (no id or success status)', {'output': output})
    return {'output': output, 'evidence': evidence}


def _bounded(result, limit: int = 4000):
    """The stored copy of an integration's answer, capped so a large answer cannot bloat the proposal."""
    text = json.dumps(result, default=str)
    return result if len(text) <= limit else {'truncated': text[:limit]}


async def _channel_work(user_id: str, channel_id: str) -> list[dict]:
    from open_webui.utils.dana_workflows import list_rows, status_of, workflow_meta

    return [
        {'id': w.id, 'name': w.name}
        for w in await list_rows(user_id, 'all')
        if workflow_meta(w).get('channel_id') == channel_id and status_of(w) != 'ended'
    ]


async def _apply_channel_delete(user_id: str, values: dict) -> dict:
    from open_webui.models.users import Users
    from open_webui.utils import dana_channels

    app = _app()
    user = await Users.get_user_by_id(user_id)
    try:
        return await dana_channels.delete(app, user, values['channel_id'])
    except LookupError:
        # Applied again after it already went through (a retry after a crash): the channel and its
        # conversation are both gone, which is exactly the outcome asked for.
        from open_webui.models.chats import Chats

        if values.get('chat_id') and await Chats.get_chat_by_id(values['chat_id']) is None:
            return {'deleted': True, 'already_deleted': True}
        raise ProposalError('This channel no longer exists')
    except dana_channels.ChannelError as e:
        raise ProposalError(str(e))


def _app():
    from open_webui.main import app

    return app


async def _apply_item(user_id: str, proposal: DanaProposalModel, item: dict) -> dict:
    if item['kind'] == INTEGRATION_CALL:
        return await _apply_integration_call(user_id, item['apply'])
    if item['kind'] == 'channel_delete':
        return await _apply_channel_delete(user_id, item['apply'])

    from open_webui.models.calendar import (
        CalendarEventForm,
        CalendarEventUpdateForm,
        CalendarEvents,
        Calendars,
    )

    values = item['apply']
    kind = item['kind']
    if kind == 'task':
        task = await DanaTasks.create(
            user_id,
            values['title'],
            notes=values.get('notes'),
            due_at=values.get('due_at'),
            source_chat_id=proposal.chat_id,
            proposal_id=proposal.id,
            origin_key=f'{proposal.id}:{item["id"]}',
        )
        if not task:
            raise ProposalError('the task could not be saved')
        return {'task_id': task.id}

    if kind == 'event_create':
        calendar = await Calendars.get_calendar_by_id(values['calendar_id'])
        if not await can_write_calendar(user_id, calendar):
            raise ProposalError('you can no longer write to that calendar')
        # A second attempt for the same item finds the first one's event instead of adding another.
        existing = await _event_made_for(user_id, proposal.id, item['id'])
        if existing:
            return {'event_id': existing}
        event = await CalendarEvents.insert_new_event(
            user_id,
            CalendarEventForm(
                calendar_id=values['calendar_id'],
                title=values['title'],
                description=values.get('description'),
                start_at=values['start_at'],
                end_at=values.get('end_at'),
                all_day=values.get('all_day', False),
                location=values.get('location'),
                rrule=values.get('rrule'),
                meta={
                    'alert_minutes': values.get('alert_minutes', 10),
                    'dana_proposal_id': proposal.id,
                    'dana_item_id': item['id'],
                },
            ),
        )
        if not event:
            raise ProposalError('the event could not be saved')
        return {'event_id': event.id}

    event = await _owned_event(user_id, values['event_id'])
    if kind == 'event_delete':
        if not await CalendarEvents.delete_event_by_id(event.id):
            raise ProposalError('the event could not be deleted')
        return {'event_id': event.id}

    fields = {k: v for k, v in values.items() if k in ('title', 'description', 'location', 'start_at', 'end_at', 'rrule')}
    if 'alert_minutes' in values:
        fields['meta'] = {**(event.meta or {}), 'alert_minutes': values['alert_minutes']}
    updated = await CalendarEvents.update_event_by_id(event.id, CalendarEventUpdateForm(**fields))
    if not updated:
        raise ProposalError('the event could not be updated')
    return {'event_id': event.id}


async def _event_made_for(user_id: str, proposal_id: str, item_id: str) -> Optional[str]:
    from sqlalchemy import select

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.calendar import CalendarEvent

    async with get_async_db_context() as db:
        rows = (
            await db.execute(
                select(CalendarEvent.id, CalendarEvent.meta).where(
                    CalendarEvent.user_id == user_id,
                    CalendarEvent.meta['dana_proposal_id'].as_string() == proposal_id,
                )
            )
        ).all()
    return next((row.id for row in rows if (row.meta or {}).get('dana_item_id') == item_id), None)


def proposal_status(items: list[dict]) -> str:
    states = {item['status'] for item in items}
    if 'executing' in states:
        return 'applying'
    if 'proposed' in states:
        return 'pending'
    if 'failed' in states or 'unverified' in states:
        return 'partial'
    if states == {'skipped'}:
        return 'rejected'
    return 'applied'


def summarize(proposal: DanaProposalModel) -> dict:
    counts: dict[str, int] = {}
    for item in proposal.items:
        counts[item['status']] = counts.get(item['status'], 0) + 1
    return {
        'done': counts.get('done', 0),
        'failed': counts.get('failed', 0),
        'unverified': counts.get('unverified', 0),
        'skipped': counts.get('skipped', 0),
    }


def _attempt(item: dict, status: str, error: Optional[str] = None, evidence: Optional[dict] = None) -> None:
    """Record one outcome of an item, keeping every earlier one (approval and execution history)."""
    now = time.time_ns()
    item['status'], item['error'] = status, error
    if evidence:
        item['evidence'] = evidence
    item['applied_at'] = now
    item.setdefault('attempts', []).append(
        {'at': now, 'status': status, **({'error': error} if error else {}), **({'evidence': evidence} if evidence else {})}
    )


async def _save_item(proposal_id: str, user_id: str, item: dict) -> Optional[DanaProposalModel]:
    """Save one item's state on its own, merged into what is stored, so an outcome is never lost to a
    crash later in the same approval (and another device's outcome for another item is kept)."""
    current = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
    if not current:
        return None
    items = [item if stored['id'] == item['id'] else stored for stored in current.items]
    # Still 'applying' (this approval holds the claim); each save also refreshes the claim's age.
    return await DanaProposals.save(proposal_id, user_id, items=items, status='applying')


def _evidence_of_local(result: dict) -> Optional[dict]:
    for key in ('task_id', 'event_id'):
        if result.get(key):
            return {'id': str(result[key])}
    if result.get('deleted'):
        return {'status': 'deleted'}
    return None


async def apply_proposal(user_id: str, proposal_id: str, selected: Optional[list[str]]) -> DanaProposalModel:
    """Apply the selected items (default: every item still waiting or known to have failed); the rest of
    the waiting ones are skipped. Each item is saved as 'executing' before its change is made and with
    its outcome right after, so a crash or a second device never makes the same change twice:
    - an item already done is never applied again, whatever is selected;
    - an item left 'executing' by an attempt that never finished is re-run only when that is harmless
      (Dana's own changes are idempotent per item); an external call becomes 'unverified' instead;
    - an 'unverified' item is re-sent only when the person selects it explicitly (after checking).
    """
    proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
    if not proposal:
        raise LookupError('Proposal not found')
    if proposal.status not in ('pending', 'partial', 'applying'):
        raise ProposalError(f'This proposal is already {proposal.status}')
    if not await DanaProposals.claim(proposal.id, user_id, ('pending', 'partial')):
        raise ProposalError('This proposal is being applied on another device')
    proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)

    items = [dict(item) for item in proposal.items]
    for item in items:
        if item['status'] == 'executing':
            if item['kind'] in LOCAL_KINDS:
                item['status'] = 'failed'  # tried again below: Dana's own changes find their first result
            else:
                _attempt(item, 'unverified', 'The last attempt stopped before its outcome was known')
                await _save_item(proposal.id, user_id, item)
    explicit = set(selected) if selected is not None else set()
    chosen = explicit or {i['id'] for i in items if i['status'] in RETRYABLE}
    try:
        for item in items:
            if item['status'] in ('done',) or item['status'] == 'skipped' and item['id'] not in chosen:
                continue
            if item['id'] not in chosen:
                if item['status'] == 'proposed':
                    item['status'] = 'skipped'
                continue
            if item['status'] == 'unverified' and item['id'] not in explicit:
                continue
            item.setdefault('approved_at', time.time_ns())
            item['status'] = 'executing'
            await _save_item(proposal.id, user_id, item)
            try:
                result = await _apply_item(user_id, proposal, item)
                item['result'] = result
                evidence = result.get('evidence') if item['kind'] == INTEGRATION_CALL else _evidence_of_local(result)
                if evidence:
                    _attempt(item, 'done', evidence=evidence)
                else:
                    _attempt(item, 'unverified', 'Nothing confirmed that it happened')
            except ProposalError as e:
                _attempt(item, 'failed', str(e))
            except Uncertain as e:
                if e.result is not None:
                    item['result'] = e.result
                _attempt(item, 'unverified', str(e))
            except Exception as e:  # one broken item must not lose the others' outcomes
                log.exception('Dana proposal %s item %s failed', proposal.id, item['id'])
                detail = f'{type(e).__name__}: {str(e)}'[:300]
                if item['kind'] in LOCAL_KINDS:
                    _attempt(item, 'failed', f'Unexpected error: {detail}')
                else:
                    _attempt(item, 'unverified', f'Unexpected error after sending: {detail}')
            await _save_item(proposal.id, user_id, item)
    finally:
        current = await DanaProposals.get_by_id_and_user(proposal.id, user_id)
        merged = {stored['id']: stored for stored in (current.items if current else [])}
        for item in items:
            if item['status'] != 'executing':
                merged[item['id']] = item
        final = [merged.get(item['id'], item) for item in items]
        for item in final:
            if item['status'] == 'executing':  # interrupted here: never left claiming to run
                if item['kind'] in LOCAL_KINDS:
                    item['status'] = 'failed'
                else:
                    _attempt(item, 'unverified', 'The attempt stopped before its outcome was known')
        saved = await DanaProposals.save(proposal.id, user_id, items=final, status=proposal_status(final))
    await after_change(saved, applied=True)
    return saved


async def settle_stale() -> int:
    """After a restart or crash: an approval left 'applying' past the claim's lifetime is settled, so the
    card shows where it stands instead of spinning: items cut off mid-change become unverified (external
    calls) or failed (Dana's own changes, which are safe to retry). Taking the stale claim first makes this
    safe on every worker at once. Returns how many were settled."""
    from sqlalchemy import select

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.dana import APPLY_CLAIM_TTL, DanaProposal

    async with get_async_db_context() as db:
        rows = (
            await db.execute(
                select(DanaProposal.id, DanaProposal.user_id).where(
                    DanaProposal.status == 'applying', DanaProposal.updated_at < time.time_ns() - APPLY_CLAIM_TTL
                )
            )
        ).all()
    settled = 0
    for proposal_id, user_id in rows:
        if not await DanaProposals.claim(proposal_id, user_id, ()):
            continue  # someone else took it
        proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
        items = [dict(item) for item in proposal.items]
        for item in items:
            if item['status'] == 'executing':
                if item['kind'] in LOCAL_KINDS:
                    _attempt(item, 'failed', 'Interrupted by a restart; it can be tried again')
                else:
                    _attempt(item, 'unverified', 'Interrupted by a restart before its outcome was known')
        saved = await DanaProposals.save(proposal_id, user_id, items=items, status=proposal_status(items))
        settled += 1
        await after_change(saved, applied=True)
    return settled


async def resolve_item(user_id: str, proposal_id: str, item_id: str, outcome: str) -> DanaProposalModel:
    """The person settles an unverified item after checking: 'done' (it went through) or 'failed' (it
    did not; it can then be sent again). Recorded as their confirmation, with the history kept."""
    if outcome not in ('done', 'failed'):
        raise ProposalError("outcome must be 'done' or 'failed'")
    proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
    if not proposal:
        raise LookupError('Proposal not found')
    items = [dict(item) for item in proposal.items]
    item = next((i for i in items if i['id'] == item_id), None)
    if item is None:
        raise LookupError('No such item')
    if item['status'] != 'unverified':
        raise ProposalError(f'This change is {item["status"]}, not unverified')
    if outcome == 'done':
        _attempt(item, 'done', evidence={'confirmed_by_person': True})
    else:
        _attempt(item, 'failed', 'You said it did not happen')
    saved = await DanaProposals.save(proposal.id, user_id, items=items, status=proposal_status(items))
    await after_change(saved, applied=True)
    return saved


async def edit_item(user_id: str, proposal_id: str, item_id: str, changes: dict) -> DanaProposalModel:
    """The person changes the text of a call that has not been sent yet (a subject, a message body, an event
    title) before approving it. Only text fields the call already has, and only while the proposal is waiting:
    what is stored here is exactly what will be sent, so the card always shows it. Nothing else can change."""
    from open_webui.utils.json_codec import JSONCodec

    if not isinstance(changes, dict) or not changes:
        raise ProposalError('Nothing to change')
    if not await DanaProposals.get_by_id_and_user(proposal_id, user_id):
        raise LookupError('Proposal not found')
    # Hold the proposal while editing so an approval on another device cannot send the old text.
    if not await DanaProposals.claim(proposal_id, user_id, ('pending',)):
        raise ProposalError('This proposal can no longer be edited')
    proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
    saved = None
    try:
        items = [dict(item) for item in proposal.items]
        item = next((i for i in items if i['id'] == item_id), None)
        if item is None:
            raise LookupError('No such item')
        if item['kind'] != INTEGRATION_CALL or item['status'] != 'proposed':
            raise ProposalError('This change cannot be edited')
        arguments = dict((item.get('apply') or {}).get('arguments') or {})
        allowed = (effects_of(item['apply'].get('tool'), arguments) or {}).get('editable') or []
        for key, value in changes.items():
            if key not in allowed:
                raise ProposalError(f'"{key}" cannot be edited here')
            if not isinstance(value, str) or len(value) > MAX_EDIT_CHARS:
                raise ProposalError(f'"{key}" must be text of at most {MAX_EDIT_CHARS} characters')
            arguments[key] = value
        shown = JSONCodec.dumps(arguments, ensure_ascii=False)
        item['apply'] = {**item['apply'], 'arguments': arguments}
        item['show'] = {
            **item['show'],
            'details': shown if len(shown) <= 2000 else shown[:2000] + ' …',
            'effects': effects_of(item['apply'].get('tool'), arguments),
        }
        item['edited'] = True
        items = [item if i['id'] == item_id else i for i in items]
        saved = await DanaProposals.save(proposal_id, user_id, items=items, status='pending')
    finally:
        if saved is None:  # an error: give the proposal back unchanged
            await DanaProposals.save(proposal_id, user_id, items=proposal.items, status='pending')
    await emit(user_id, 'dana:proposal:changed', {'id': saved.id, 'chat_id': saved.chat_id})
    return saved


async def reject_proposal(user_id: str, proposal_id: str) -> DanaProposalModel:
    proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
    if not proposal:
        raise LookupError('Proposal not found')
    if proposal.status != 'pending':
        raise ProposalError(f'This proposal is already {proposal.status}')
    if not await DanaProposals.claim(proposal.id, user_id, ('pending',)):
        raise ProposalError('This proposal is being applied on another device')
    items = [{**item, 'status': 'skipped'} if item['status'] == 'proposed' else item for item in proposal.items]
    saved = await DanaProposals.save(proposal.id, user_id, items=items, status=proposal_status(items))
    await after_change(saved, applied=False)
    return saved


# Live updates and the inbox


async def emit(user_id: str, kind: str, data: Optional[dict] = None):
    try:
        from open_webui.socket.main import sio

        await sio.emit('events', {'data': {'type': kind, 'data': data or {}}}, room=f'user:{user_id}')
    except Exception:
        log.exception('Could not send %s to %s', kind, user_id)


async def notify_inbox(proposal: DanaProposalModel, event_type: str, event_key: str, data: dict):
    """Inbox items need a saved chat to point at; a temporary chat gets none."""
    from open_webui.utils.chat_id import is_saved_chat_id

    if not is_saved_chat_id(proposal.chat_id):
        return
    try:
        from open_webui.utils.dana_delegation import source_chat_for

        # A proposal Dana made for a "Send to Dana" request is answered where the user asked.
        chat_id = await source_chat_for(proposal.user_id, proposal.chat_id) or proposal.chat_id

        from open_webui.internal.db import get_async_db_context
        from open_webui.models.notifications import emit_changes, insert_notifications

        async with get_async_db_context() as db:
            inserted = await insert_notifications(
                recipients={proposal.user_id: event_type},
                event_key=event_key,
                resource_type='chat',
                resource_id=chat_id,
                object_type='dana_proposal',
                object_id=proposal.id,
                data=data,
                db=db,
            )
            await db.commit()
        if inserted:
            await emit_changes(inserted)
    except Exception:
        log.exception('Could not add inbox item for proposal %s', proposal.id)


async def mark_approval_read(proposal: DanaProposalModel):
    try:
        from open_webui.internal.db import get_async_db_context
        from open_webui.models.notifications import Notification, emit_changes
        from sqlalchemy import update

        now = time.time_ns()
        async with get_async_db_context() as db:
            result = await db.execute(
                update(Notification)
                .where(
                    Notification.user_id == proposal.user_id,
                    Notification.event_key == f'dana:{proposal.id}:approval',
                    Notification.read_at.is_(None),
                )
                .values(read_at=now, seen_at=now, updated_at=now)
            )
            await db.commit()
        if result.rowcount:
            await emit_changes({proposal.user_id})
    except Exception:
        log.exception('Could not clear the approval inbox item for %s', proposal.id)


async def _follow_delegation(proposal: DanaProposalModel):
    try:
        from open_webui.utils.dana_delegation import on_proposal_change

        await on_proposal_change(proposal)
    except Exception:
        log.exception('Could not update the request that led to proposal %s', proposal.id)


async def after_create(proposal: DanaProposalModel):
    await _follow_delegation(proposal)
    await notify_inbox(
        proposal,
        'dana.approval_needed',
        f'dana:{proposal.id}:approval',
        {'title': proposal.title, 'count': len(proposal.items)},
    )


async def after_change(proposal: DanaProposalModel, *, applied: bool):
    await emit(proposal.user_id, 'dana:proposal:changed', {'id': proposal.id, 'chat_id': proposal.chat_id})
    await _follow_delegation(proposal)
    if any(item['kind'] == 'task' and item['status'] == 'done' for item in proposal.items):
        await emit(proposal.user_id, 'dana:tasks:changed')
    await mark_approval_read(proposal)
    if applied:
        counts = summarize(proposal)
        # One inbox entry per apply attempt, so a retry that fixes the failures shows up too.
        attempt = max((item.get('applied_at') or 0) for item in proposal.items)
        await notify_inbox(
            proposal,
            'dana.actions_done',
            f'dana:{proposal.id}:done:{attempt}',
            {'title': proposal.title, 'done': counts['done'], 'failed': counts['failed'], 'unverified': counts['unverified']},
        )


# Free time


def _parse_hhmm(value: Any, default: str) -> tuple[int, int]:
    text = str(value or default).strip()
    try:
        hours, minutes = text.split(':')
        hours, minutes = int(hours), int(minutes)
        if not (0 <= hours <= 24 and 0 <= minutes < 60) or hours * 60 + minutes > 24 * 60:
            raise ValueError
        return hours, minutes
    except ValueError:
        raise ProposalError(f'"{text}" is not a time like "09:00"')


WEEKDAYS = {'MO': 0, 'TU': 1, 'WE': 2, 'TH': 3, 'FR': 4, 'SA': 5, 'SU': 6}


async def free_slots(
    user_id: str,
    timezone: Optional[str],
    *,
    duration_minutes: int,
    start: str,
    end: str,
    day_start: str = '09:00',
    day_end: str = '18:00',
    days: Optional[str] = None,
    max_results: int = 10,
    busy_events: Optional[list] = None,
) -> dict:
    """Free gaps of at least duration_minutes inside working hours, around timed events (repeats expanded)."""
    from open_webui.models.calendar import CalendarEvents
    from open_webui.utils.calendar import expand_recurring_event

    tz = user_tz(timezone)
    try:
        duration = int(duration_minutes)
    except (TypeError, ValueError):
        raise ProposalError('duration_minutes must be a number')
    if not 5 <= duration <= 24 * 60:
        raise ProposalError('duration_minutes must be between 5 and 1440')
    range_start = parse_local(start, tz, field='start')
    range_end = parse_local(end, tz, field='end', end_of_day=True)
    if range_end <= range_start:
        raise ProposalError('end must be after start')
    if range_end - range_start > 62 * 24 * 3600 * NS:
        raise ProposalError('search at most 62 days at a time')
    open_h, open_m = _parse_hhmm(day_start, '09:00')
    close_h, close_m = _parse_hhmm(day_end, '18:00')
    allowed_days = None
    if days:
        allowed_days = {WEEKDAYS[d.strip().upper()[:2]] for d in str(days).split(',') if d.strip().upper()[:2] in WEEKDAYS}
    max_results = max(1, min(int(max_results or 10), 50))

    events = busy_events
    if events is None:
        events = await CalendarEvents.get_events_by_range(user_id=user_id, start=range_start, end=range_end)
    busy: list[tuple[int, int]] = []
    all_day_titles = []
    for event in events:
        data = event.model_dump() if hasattr(event, 'model_dump') else dict(event)
        if data.get('is_cancelled'):
            continue
        if data.get('all_day'):
            all_day_titles.append(data.get('title'))
            continue
        for instance in expand_recurring_event(data, range_start, range_end, tz=tz.key):
            s = instance['start_at']
            e = instance.get('end_at') or s + 30 * 60 * NS  # point-in-time items block half an hour
            if e > range_start and s < range_end:
                busy.append((s, e))
    busy.sort()

    slots = []
    day = datetime.fromtimestamp(range_start / NS, tz=tz).date()
    last_day = datetime.fromtimestamp(range_end / NS, tz=tz).date()
    now_ns = time.time_ns()
    while day <= last_day and len(slots) < max_results:
        if allowed_days is None or day.weekday() in allowed_days:
            window_start = int(datetime(day.year, day.month, day.day, open_h % 24, open_m, tzinfo=tz).timestamp()) * NS
            if close_h == 24:
                next_day = day + timedelta(days=1)
                window_end = int(datetime(next_day.year, next_day.month, next_day.day, tzinfo=tz).timestamp()) * NS
            else:
                window_end = int(datetime(day.year, day.month, day.day, close_h, close_m, tzinfo=tz).timestamp()) * NS
            cursor = max(window_start, range_start, now_ns - now_ns % (15 * 60 * NS) + 15 * 60 * NS)
            limit = min(window_end, range_end)
            for s, e in busy:
                if e <= cursor or s >= limit:
                    continue
                if s - cursor >= duration * 60 * NS:
                    slots.append((cursor, s))
                cursor = max(cursor, e)
            if limit - cursor >= duration * 60 * NS:
                slots.append((cursor, limit))
        day += timedelta(days=1)

    return {
        'time_zone': tz.key,
        'duration_minutes': duration,
        'slots': [
            {'start': local_text(s, tz), 'end': local_text(e, tz), 'free_minutes': (e - s) // (60 * NS)}
            for s, e in slots[:max_results]
        ],
        'all_day_events': [t for t in all_day_titles if t][:20],
    }
