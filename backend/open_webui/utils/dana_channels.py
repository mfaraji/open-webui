"""Channels of the personal agent: optional, named conversations for ongoing topics ("Fitness", "Move to
Berlin"), next to the one permanent main conversation.

A channel is not another agent. It is one more conversation with the same agent, so the identity,
personality, model, memory and connected accounts are shared; only the history (and the topic it keeps
to) is its own. The conversation is an ordinary chat row, saved and streamed like the main one; the
`dana_channel` row only names it and records its owner and whether it is archived.

The main conversation is not a channel: it cannot be renamed, archived or deleted here, and the chat
routes refuse to delete or archive it (see `refuse_chat_removal`).

Work tied to a channel:
- an agent workflow keeps its channel in `meta.dana_workflow.channel_id`; its results are posted there
  (utils/dana_workflows.py), and in the main conversation when it has none;
- a task the agent proposed in a channel keeps that chat as `source_chat_id`;
- a "Send to Dana" request may name a channel; a note with its outcome is posted there.
Deleting a channel never deletes that work: it moves to the main conversation, which gets a note saying so.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Optional
from uuid import NAMESPACE_URL, uuid4, uuid5

from open_webui.models.dana import DanaChannelModel, DanaChannels

log = logging.getLogger(__name__)

NAME_MAX = 60
MAX_CHANNELS = 50
MAIN_NAMES = {'main', 'main conversation', 'اصلی', 'گفتگوی اصلی'}
DEFAULT_NAME = 'General'  # channels made before this were named 'Everything'; the app shows those as General
DEFAULT_REFUSED = 'The General channel stays; you can archive it instead'
REMOVAL_REFUSED = 'Manage the main conversation and channels from your assistant'


class ChannelError(ValueError):
    """A request the person (or the agent) can fix: shown as is."""


# Names


def clean_name(name: Optional[str]) -> str:
    name = re.sub(r'\s+', ' ', str(name or '')).strip().lstrip('#').strip()
    if not name:
        raise ChannelError('A channel needs a name')
    if len(name) > NAME_MAX:
        raise ChannelError(f'Keep the channel name under {NAME_MAX} characters')
    if re.search(r'[<>{}\x00-\x1f]', name):
        raise ChannelError('A channel name cannot contain < > { } or control characters')
    if name.casefold() in MAIN_NAMES:
        raise ChannelError('That name is taken by the main conversation')
    return name


def _key(name: str) -> str:
    return re.sub(r'[\W_]+', ' ', (name or '').casefold()).strip()


def is_main_ref(ref: Optional[str]) -> bool:
    return str(ref or '').strip().lstrip('#').strip().casefold() in MAIN_NAMES


# Reading


async def _existing_chats(user_id: str, chat_ids: list[str]) -> set[str]:
    """Which of these chats still exist (ids only: a conversation's messages are never loaded here)."""
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.chats import Chat
    from sqlalchemy import select

    if not chat_ids:
        return set()
    async with get_async_db_context() as db:
        found = await db.execute(select(Chat.id).where(Chat.user_id == user_id, Chat.id.in_(chat_ids)))
        return {row[0] for row in found}


async def channels(user_id: str) -> list[DanaChannelModel]:
    """The person's channels, oldest first. A channel whose conversation was removed some other way (a
    "delete all chats") is cleaned up here, its work moved to the main conversation."""
    rows = await DanaChannels.list(user_id)
    existing = await _existing_chats(user_id, [row.chat_id for row in rows])
    kept = []
    for row in rows:
        if row.chat_id in existing:
            kept.append(row)
        else:
            log.info('Dana channel %s lost its conversation; removing it', row.id)
            from open_webui.models.dana import DanaAgents

            agent = await DanaAgents.get(user_id)
            moved, failed = await _move_workflows(user_id, row)
            if failed:
                kept.append(row)  # tried again on the next read
                continue
            await _release_work(user_id, row, main_chat_id=agent.primary_chat_id if agent else None)
            await DanaChannels.delete(user_id, row.id)
    return kept


async def get(user_id: str, id: str) -> Optional[DanaChannelModel]:
    return await DanaChannels.get(user_id, id)


async def of_chat(user_id: Optional[str], chat_id: Optional[str]) -> Optional[DanaChannelModel]:
    if not user_id or not chat_id or not isinstance(chat_id, str) or ':' in chat_id:
        return None
    return await DanaChannels.get_by_chat(user_id, chat_id)


async def resolve(user_id: str, ref: Optional[str], *, include_archived: bool = True) -> Optional[DanaChannelModel]:
    """A channel by id, conversation id or name (case and a leading # ignored). None means the main
    conversation ("main"). Raises LookupError when nothing matches."""
    ref = str(ref or '').strip()
    if not ref or is_main_ref(ref):
        return None
    rows = await channels(user_id)
    if not include_archived:
        rows = [row for row in rows if not row.archived_at]
    for row in rows:
        if ref in (row.id, row.chat_id):
            return row
    wanted = _key(ref.lstrip('#'))
    for row in rows:
        if _key(row.name) == wanted:
            return row
    raise LookupError(f'No channel called "{ref}". Call list_channels for the names.')


def _workflow_channel_id(automation) -> Optional[str]:
    return ((automation.meta or {}).get('dana_workflow') or {}).get('channel_id')


async def _workflows(user_id: str) -> list:
    from open_webui.utils.dana_workflows import list_rows

    return await list_rows(user_id, 'all')


def view(row: DanaChannelModel, workflows: Optional[list] = None) -> dict:
    from open_webui.utils.dana_workflows import status_of

    mine = [w for w in (workflows or []) if _workflow_channel_id(w) == row.id]
    return {
        'id': row.id,
        'name': row.name,
        'chat_id': row.chat_id,
        'archived': bool(row.archived_at),
        'ongoing_work': sum(1 for w in mine if status_of(w) != 'ended'),
        'created_at': row.created_at // 1_000_000_000,
        'updated_at': row.updated_at // 1_000_000_000,
    }


async def views(user_id: str) -> list[dict]:
    rows = await channels(user_id)
    workflows = await _workflows(user_id) if rows else []
    return [{**view(row, workflows), 'default': await is_default(row)} for row in rows]


async def channel_view(user_id: str, row: DanaChannelModel) -> dict:
    return {**view(row, await _workflows(user_id)), 'default': await is_default(row)}


# Changing


async def _emit(user_id: str, chat_id: Optional[str] = None) -> None:
    from open_webui.utils import dana_actions

    await dana_actions.emit(user_id, 'dana:channels:changed', {'chat_id': chat_id} if chat_id else {})
    try:
        from open_webui.socket.main import sio

        await sio.emit('events', {'chat_id': chat_id, 'data': {'type': 'chat:list'}}, room=f'user:{user_id}')
    except Exception:
        log.debug('Could not refresh the chat list', exc_info=True)


async def _check_unique(user_id: str, name: str, exclude_id: Optional[str] = None) -> None:
    for row in await channels(user_id):
        if row.id != exclude_id and _key(row.name) == _key(name):
            raise ChannelError(f'There is already a channel called "{row.name}"')


async def create(app, request, user, name: str) -> DanaChannelModel:
    """A new channel: an empty conversation with the person's agent. Nothing to configure: the agent, its
    model, memory and accounts are the ones it already has."""
    from open_webui.models.chats import ChatForm, Chats
    from open_webui.utils.dana_delegation import DANA_MODEL_ID, _dana_model

    name = clean_name(name)
    await _dana_model(app, request, user)
    await _check_unique(user.id, name)
    if len(await channels(user.id)) >= MAX_CHANNELS:
        raise ChannelError(f'You can have up to {MAX_CHANNELS} channels; archive or delete one first')
    chat = await Chats.insert_new_chat(
        str(uuid4()),
        user.id,
        ChatForm(
            chat={
                'title': name,
                'models': [DANA_MODEL_ID],
                'history': {'currentId': None, 'messages': {}},
                'messages': [],
                'meta': {'dana': {'channel': True}},
                'timestamp': int(time.time() * 1000),
            }
        ),
    )
    if not chat:
        raise RuntimeError('Could not create the channel conversation')
    try:
        row = await DanaChannels.create(user.id, chat.id, name)
    except Exception:
        await Chats.delete_chat_by_id_and_user_id(chat.id, user.id)
        raise
    await _emit(user.id, chat.id)
    return row


_default_locks: dict[str, asyncio.Lock] = {}


async def is_default(row: DanaChannelModel) -> bool:
    from open_webui.models.chats import Chats

    chat = await Chats.get_chat_by_id(row.chat_id)
    return bool(chat and (((chat.chat or {}).get('meta') or {}).get('dana') or {}).get('default'))


async def ensure_default(app, request, user, name: Optional[str] = None) -> DanaChannelModel:
    """The person's default ("General") channel: made the first time it is needed, and never twice (a second call, a
    second tab or a retry returns the one that exists, even if they archived it). Existing channels are never
    changed. It is an ordinary channel apart from being kept (it can be archived, not deleted or renamed)."""
    from open_webui.models.chats import ChatForm, Chats
    from open_webui.utils.dana_delegation import DANA_MODEL_ID, _dana_model

    lock = _default_locks.setdefault(user.id, asyncio.Lock())
    async with lock:
        for row in await channels(user.id):
            if await is_default(row):
                return row
        title = (re.sub(r'\s+', ' ', str(name or '')).strip().lstrip('#').strip() or DEFAULT_NAME)[:NAME_MAX]
        if re.search(r'[<>{}\x00-\x1f]', title) or title.casefold() in MAIN_NAMES:
            title = DEFAULT_NAME
        await _dana_model(app, request, user)
        if len(await channels(user.id)) >= MAX_CHANNELS:
            raise ChannelError(f'You can have up to {MAX_CHANNELS} channels; archive or delete one first')
        taken = {_key(row.name) for row in await channels(user.id)}
        if _key(title) in taken:
            # The person already has a channel with this name; theirs stays untouched, ours gets a suffix.
            title = f'{title} (Dana)'[:NAME_MAX]
        chat = await Chats.insert_new_chat(
            str(uuid4()),
            user.id,
            ChatForm(
                chat={
                    'title': title,
                    'models': [DANA_MODEL_ID],
                    'history': {'currentId': None, 'messages': {}},
                    'messages': [],
                    'meta': {'dana': {'channel': True, 'default': True}},
                    'timestamp': int(time.time() * 1000),
                }
            ),
        )
        if not chat:
            raise RuntimeError('Could not create the channel conversation')
        try:
            row = await DanaChannels.create(user.id, chat.id, title)
        except Exception:
            await Chats.delete_chat_by_id_and_user_id(chat.id, user.id)
            raise
    await _emit(user.id, chat.id)
    return row


async def rename(user, id: str, name: str) -> DanaChannelModel:
    """Only the name changes: the conversation, its history and the work tied to it stay as they are."""
    from open_webui.models.chats import Chats

    row = await DanaChannels.get(user.id, id)
    if not row:
        raise LookupError('No such channel')
    if await is_default(row):
        raise ChannelError(DEFAULT_REFUSED)
    name = clean_name(name)
    if name == row.name:
        return row
    await _check_unique(user.id, name, exclude_id=row.id)
    row = await DanaChannels.update(user.id, id, {'name': name})
    await Chats.update_chat_title_by_id(row.chat_id, name)
    await _emit(user.id, row.chat_id)
    return row


async def set_archived(user, id: str, archived: bool) -> DanaChannelModel:
    """Archiving only takes a channel off the sidebar's list. Its history stays, and its ongoing work keeps
    running and posting there (the person can open it from the archived list or the result's link)."""
    row = await DanaChannels.get(user.id, id)
    if not row:
        raise LookupError('No such channel')
    if bool(row.archived_at) != archived:
        row = await DanaChannels.update(user.id, id, {'archived_at': time.time_ns() if archived else None})
        await _emit(user.id, row.chat_id)
    return row


async def _channel_workflows(user_id: str, channel_id: str) -> list:
    """Every workflow of the person that reports into this channel (no page limit)."""
    from sqlalchemy import select

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.automations import Automation, AutomationModel

    async with get_async_db_context() as db:
        rows = (await db.execute(select(Automation).where(Automation.user_id == user_id))).scalars().all()
    return [AutomationModel.model_validate(row) for row in rows if _workflow_channel_id(row) == channel_id]


async def _move_workflows(user_id: str, row: DanaChannelModel) -> tuple[list[dict], list[dict]]:
    """Point every workflow of the channel at the main conversation. Returns (moved, failed); moving is
    idempotent, so after a failure the whole deletion can simply be tried again."""
    from open_webui.utils import dana_workflows

    moved, failed = [], []
    for automation in await _channel_workflows(user_id, row.id):
        item = {'id': automation.id, 'name': automation.name, 'status': dana_workflows.status_of(automation)}
        try:
            await dana_workflows.set_channel(user_id, automation.id, None)
            moved.append(item)
        except Exception:
            log.exception('Could not move workflow %s out of channel %s', automation.id, row.id)
            failed.append(item)
    return moved, failed


OPEN_PROPOSALS = ('pending', 'partial', 'applying')


async def _release_work(user_id: str, row: DanaChannelModel, main_chat_id: Optional[str], session=None) -> dict:
    """Move what refers to the channel's conversation to the main one: its tasks and its approvals
    (open ones keep their card, re-shown in the main conversation). With a session: in it, uncommitted."""
    from sqlalchemy import select, update

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.dana import DanaProposal, DanaTask

    if not main_chat_id:
        return {'tasks': 0, 'proposals': []}

    async def work(db):
        tasks = await db.execute(
            update(DanaTask)
            .where(DanaTask.user_id == user_id, DanaTask.source_chat_id == row.chat_id)
            .values(source_chat_id=main_chat_id)
        )
        open_ids = (
            await db.execute(
                select(DanaProposal.id).where(
                    DanaProposal.user_id == user_id,
                    DanaProposal.chat_id == row.chat_id,
                    DanaProposal.status.in_(OPEN_PROPOSALS),
                )
            )
        ).scalars().all()
        await db.execute(
            update(DanaProposal)
            .where(DanaProposal.user_id == user_id, DanaProposal.chat_id == row.chat_id)
            .values(chat_id=main_chat_id, message_id=None)
        )
        return {'tasks': tasks.rowcount or 0, 'proposals': list(open_ids)}

    if session is not None:
        return await work(session)
    async with get_async_db_context() as db:
        result = await work(db)
        await db.commit()
        return result


class DeleteFailed(ChannelError):
    """The channel could not be deleted; it is kept as it was (with any work already moved to the main
    conversation), and deleting it again is safe."""


async def delete(app, user, id: str) -> dict:
    """Delete a channel and its conversation, keeping its work. In order, each step safe to repeat and
    each leaving a consistent state:
    1. its workflows are pointed at the main conversation; if any cannot be, nothing is deleted;
    2. its conversation is deleted; if that fails, the channel is kept as it was;
    3. in one transaction: its tasks and approvals move to the main conversation and the channel row
       goes (if this fails, a retry or the next read of the channel list finishes it: see `channels`);
    4. a second sweep catches a workflow pointed at the channel while this ran;
    5. a note in the main conversation says what moved and re-shows any approval still waiting.
    Workflow run history (runs, their own conversations, deliveries) is never touched."""
    from sqlalchemy import delete as sql_delete

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.chats import Chats
    from open_webui.models.dana import DanaChannel
    from open_webui.runs import stop_item_runs
    from open_webui.utils.dana_agent import ensure_primary

    row = await DanaChannels.get(user.id, id)
    if not row:
        raise LookupError('No such channel')
    if await is_default(row):
        raise ChannelError(DEFAULT_REFUSED)
    main_chat_id = await ensure_primary(app, None, user)

    moved, failed = await _move_workflows(user.id, row)
    if failed:
        names = ', '.join(f'"{w["name"]}"' for w in failed)
        raise DeleteFailed(
            f'The channel was kept: ongoing work {names} could not be moved to the main conversation. Try again.'
        )

    try:
        await stop_item_runs(getattr(app.state, 'redis', None), row.chat_id)
    except Exception:
        log.debug('Could not stop the channel conversation tasks', exc_info=True)

    if await Chats.get_chat_by_id(row.chat_id) is not None:
        await Chats.delete_chat_by_id_and_user_id(row.chat_id, user.id)
        if await Chats.get_chat_by_id(row.chat_id) is not None:
            raise DeleteFailed('The channel was kept: its conversation could not be deleted. Try again.')

    try:
        async with get_async_db_context() as session:
            released = await _release_work(user.id, row, main_chat_id, session=session)
            await session.execute(
                sql_delete(DanaChannel).where(DanaChannel.user_id == user.id, DanaChannel.id == row.id)
            )
            await session.commit()
    except Exception as error:
        log.exception('Finishing the deletion of channel %s failed', row.id)
        raise DeleteFailed('The channel conversation was deleted but tidying up failed. Try again.') from error

    late, _ = await _move_workflows(user.id, row)
    moved += [w for w in late if w['id'] not in {m['id'] for m in moved}]
    result = {'workflows': moved, 'tasks': released['tasks'], 'proposals': released['proposals']}
    if moved or result['tasks'] or result['proposals']:
        try:
            await post_note(
                app,
                user,
                main_chat_id,
                str(uuid5(NAMESPACE_URL, f'dana-channel-deleted:{row.id}')),
                _moved_text(row.name, result),
                {'channel_deleted': {'name': row.name, **result}},
            )
        except Exception:
            log.exception('Could not post the channel note')
    await _emit(user.id, main_chat_id)
    return {'deleted': row.name, 'moved_to': 'main conversation', **result}


def _moved_text(name: str, moved: dict) -> str:
    parts = []
    if moved['workflows']:
        names = ', '.join(f'"{w["name"]}"' for w in moved['workflows'])
        parts.append(f'ongoing work {names} now reports here')
    if moved['tasks']:
        parts.append(f'{moved["tasks"]} task(s) now belong here')
    if moved.get('proposals'):
        parts.append(f'{len(moved["proposals"])} approval(s) still waiting are below')
    return f'The "{name}" channel was deleted; ' + ' and '.join(parts) + '.'


# Posting into a conversation


async def post_note(app, user, chat_id: str, message_id: str, content: str, dana_meta: dict) -> tuple[str, str]:
    """Append one assistant message (a result card, a note) at the end of one of the person's agent
    conversations, without running the model. The same message_id is never posted twice, so a retry is
    harmless. Waits for a reply being written there to finish first."""
    from open_webui.models.chat_messages import ChatMessages
    from open_webui.models.chats import Chats
    from open_webui.utils.dana_delegation import DANA_MODEL_ID
    from open_webui.utils.dana_workflows import _wait_for_quiet
    from open_webui.utils.subagents import _parent_locks

    await _wait_for_quiet(app, chat_id)
    async with _parent_locks.setdefault(chat_id, asyncio.Lock()):
        async with Chats._chat_transaction(chat_id) as (session, chat):
            if not chat or chat.user_id != user.id:
                raise LookupError('The conversation is gone')
            messages = await ChatMessages.get_messages_map_by_chat_id(chat_id, db=session) or {}
            if message_id in messages:
                return chat_id, message_id  # posted by an earlier attempt
            current_id = chat.current_message_id
            parent_id = Chats._last_descendant_id(messages, current_id) if current_id in messages else None
            now = int(time.time())
            message = {
                'id': message_id,
                'parentId': parent_id,
                'childrenIds': [],
                'role': 'assistant',
                'content': content,
                'done': True,
                'model': DANA_MODEL_ID,
                'timestamp': now,
                'meta': {'dana': dana_meta},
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
        log.debug('Could not tell the app about the new message', exc_info=True)
    return chat_id, message_id


# The main conversation and channels are managed here, not by the generic chat routes


async def refuse_chat_removal(chat) -> None:
    """Called by the chat routes before deleting or archiving one chat: the main conversation cannot be
    removed at all, and a channel is archived or deleted as a channel (so its work is moved, not lost)."""
    from fastapi import HTTPException

    from open_webui.models.dana import DanaAgents

    if chat is None:
        return
    agent = await DanaAgents.get(chat.user_id)
    if agent and agent.primary_chat_id == chat.id:
        raise HTTPException(status_code=400, detail=REMOVAL_REFUSED)
    if await DanaChannels.get_by_chat(chat.user_id, chat.id):
        raise HTTPException(status_code=400, detail=REMOVAL_REFUSED)
    # Delegated work and workflow runs are reached through their task or source, and are kept with it.
    from open_webui.utils.dana_context import is_agent_chat

    if await is_agent_chat(chat.user_id, chat.id):
        raise HTTPException(status_code=400, detail=REMOVAL_REFUSED)


CHAT_ONLY_REFUSED = "This conversation belongs to your assistant and stays out of Chat"


async def refuse_in_chat(chat) -> None:
    """Called by Chat's routes that would bring a conversation into Chat (pin, move to a folder, clone, fork):
    the agent's conversations are refused, so they never show up in Chat's history, folders or pins."""
    from fastapi import HTTPException

    from open_webui.utils.dana_context import is_agent_chat

    if chat is not None and await is_agent_chat(getattr(chat, 'user_id', None), getattr(chat, 'id', None)):
        raise HTTPException(status_code=400, detail=CHAT_ONLY_REFUSED)


RENAME_REFUSED = "Your assistant's conversations are renamed in the assistant, not in Chat"


async def refuse_rename(chat, patch) -> None:
    """Called by the chat update route (which is also the chat page's autosave): a save that changes the
    title of one of the agent's conversations is refused; every other save passes untouched."""
    from fastapi import HTTPException

    from open_webui.utils.dana_context import is_agent_chat

    if chat is None or not isinstance(patch, dict) or 'title' not in patch:
        return
    if (patch.get('title') or '') == (getattr(chat, 'title', None) or ''):
        return
    if await is_agent_chat(chat.user_id, chat.id):
        raise HTTPException(status_code=400, detail=RENAME_REFUSED)


async def delete_chat_only(user_id: str, db=None) -> bool:
    """Chat's "delete all chats": every conversation of the person except the agent's (and the helper
    chats those own), one by one through the regular delete so shares, tags and comments go too."""
    from sqlalchemy import or_, select

    from open_webui.internal.db import get_async_db_context
    from open_webui.models.chats import Chat, Chats
    from open_webui.models.dana import chat_only, dana_chat_ids_select

    parent = Chat.meta['parent_chat_id'].as_string()
    async with get_async_db_context(db) as session:
        ids = (
            await session.execute(
                select(Chat.id).where(
                    Chat.user_id == user_id,
                    chat_only(user_id),
                    or_(parent.is_(None), parent.not_in(dana_chat_ids_select(user_id))),
                )
            )
        ).scalars().all()
    ok = True
    for chat_id in ids:
        ok = await Chats.delete_chat_by_id_and_user_id(chat_id, user_id) and ok
    return ok


# What the agent is told about where it is


def _quote(name: str) -> str:
    return name.replace('"', "'")


async def prompt_block(user_id: Optional[str], chat_id: Optional[str]) -> str:
    """A short note for the agent's system prompt: which conversation this is and which channels exist."""
    from open_webui.models.dana import DanaAgents

    if not user_id or not chat_id or not isinstance(chat_id, str) or ':' in chat_id:
        return ''
    agent = await DanaAgents.get(user_id)
    rows = await channels(user_id)
    here = next((row for row in rows if row.chat_id == chat_id), None)
    if here is None and not (agent and agent.primary_chat_id == chat_id):
        return ''  # a run, or a conversation made by Send to Dana
    names = [f'"{_quote(row.name)}"' + (' (archived)' if row.archived_at else '') for row in rows]
    listed = ', '.join(names) if names else 'none yet'
    if here is not None:
        where = (
            f'This conversation is the person\'s "{_quote(here.name)}" channel. Keep to its topic and use its '
            'history as context. Work you set up here (workflows, tasks) belongs to this channel and reports here.'
        )
    else:
        where = (
            'This is the person\'s main conversation with you. Work set up here reports here unless they ask for '
            'a channel.'
        )
    return (
        '<agent-channels>\n'
        f'{where}\n'
        f'Their channels: {listed}.\n'
        'Channels are optional conversations with you for ongoing topics; you are the same assistant with the '
        'same memory in each. Create, rename or archive one only when the person asks (list_channels, '
        'create_channel, rename_channel, archive_channel); delete one only through propose_actions with kind '
        '"channel_delete", so they approve it. When a topic clearly keeps coming back you may suggest a channel '
        'once, in one sentence; never create one on your own. To move ongoing work, use update_workflow with '
        'channel.\n'
        '</agent-channels>'
    )
