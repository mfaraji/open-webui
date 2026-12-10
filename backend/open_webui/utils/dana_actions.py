"""Dana proposals: check what Dana suggests, then apply only what the user approved.

Flow: the propose_actions tool calls `build_items` (nothing is written), stores a proposal and the chat shows
an approval card. The card calls `apply_proposal` with the item ids the user ticked. Every item records its own
outcome, so retrying a partly failed proposal re-runs only the failed items, and created tasks carry an
origin_key so even a crashed apply cannot create one twice.
"""

import json
import hashlib
import logging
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
# Item states: proposed (waiting) | done | failed | skipped (not approved)
RETRYABLE = ('proposed', 'failed')


class ProposalError(ValueError):
    pass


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
    """The structured parts of an MCP tool result: JSON objects found in its text parts, and dict parts."""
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


def _result_error(result) -> Optional[str]:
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
    from open_webui.utils.dana_workflows import call_integration

    arguments = dict(values.get('arguments') or {})
    result = await call_integration(user_id, values['server_id'], values['tool'], arguments)
    token = _confirmation_token(result)
    if token and not arguments.get('confirmation_token'):
        result = await call_integration(user_id, values['server_id'], values['tool'], {**arguments, 'confirmation_token': token})
        if _confirmation_token(result):
            raise ProposalError('The integration still asks for confirmation; nothing was done')
    error = _result_error(result)
    if error:
        raise ProposalError(error)
    return {'output': result}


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
                meta={'alert_minutes': values.get('alert_minutes', 10), 'dana_proposal_id': proposal.id},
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


def proposal_status(items: list[dict]) -> str:
    states = {item['status'] for item in items}
    if 'proposed' in states:
        return 'pending'
    if 'failed' in states:
        return 'partial'
    if states == {'skipped'}:
        return 'rejected'
    return 'applied'


def summarize(proposal: DanaProposalModel) -> dict:
    counts: dict[str, int] = {}
    for item in proposal.items:
        counts[item['status']] = counts.get(item['status'], 0) + 1
    return {'done': counts.get('done', 0), 'failed': counts.get('failed', 0), 'skipped': counts.get('skipped', 0)}


async def apply_proposal(user_id: str, proposal_id: str, selected: Optional[list[str]]) -> DanaProposalModel:
    """Apply the selected items (default: every item still waiting or failed); the rest of the waiting ones are skipped.

    Items already done are never applied again, whatever is selected.
    """
    proposal = await DanaProposals.get_by_id_and_user(proposal_id, user_id)
    if not proposal:
        raise LookupError('Proposal not found')
    if proposal.status not in ('pending', 'partial', 'applying'):
        raise ProposalError(f'This proposal is already {proposal.status}')
    if not await DanaProposals.claim(proposal.id, user_id, ('pending', 'partial')):
        raise ProposalError('This proposal is being applied on another device')

    items = [dict(item) for item in proposal.items]
    chosen = set(selected) if selected is not None else {i['id'] for i in items if i['status'] in RETRYABLE}
    try:
        for item in items:
            if item['status'] == 'done' or item['status'] == 'skipped' and item['id'] not in chosen:
                continue
            if item['id'] not in chosen:
                if item['status'] == 'proposed':
                    item['status'] = 'skipped'
                continue
            try:
                item['result'] = await _apply_item(user_id, proposal, item)
                item['status'], item['error'] = 'done', None
            except ProposalError as e:
                item['status'], item['error'] = 'failed', str(e)
            except Exception as e:  # one broken item must not lose the others' outcomes
                log.exception('Dana proposal %s item %s failed', proposal.id, item['id'])
                item['status'], item['error'] = 'failed', f'Unexpected error: {type(e).__name__}'
            item['applied_at'] = time.time_ns()
    finally:
        saved = await DanaProposals.save(proposal.id, user_id, items=items, status=proposal_status(items))
    await after_change(saved, applied=True)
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
            {'title': proposal.title, 'done': counts['done'], 'failed': counts['failed']},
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
