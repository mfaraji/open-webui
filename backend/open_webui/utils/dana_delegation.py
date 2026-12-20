"""Hand part of a chat to Dana.

"Send to Dana" snapshots a reply (with the prompt before it) or the whole conversation, starts a linked
chat on the Dana model and runs Dana there on the server, so the source chat keeps its own model. The
card in the source chat follows the delegation: queued → running → needs_approval → done | failed.
"Continue with Dana" does the same, and the app then opens the linked chat so Dana answers from there on.
"""

import asyncio
import logging
import time
from datetime import timedelta
from typing import Optional
from uuid import uuid4

from open_webui.models.chats import ChatForm, Chats
from open_webui.models.dana import DanaDelegationModel, DanaDelegations, DanaProposals
from open_webui.utils.misc import get_content_from_message, get_message_list

log = logging.getLogger(__name__)

DANA_MODEL_ID = 'dana'
MAX_CONTEXT_CHARS = 40_000
MAX_FILES = 20
MAX_INSTRUCTION = 2_000
STALE_AFTER = 15 * 60 * 1_000_000_000  # ns
SCOPES = ('reply', 'conversation')
MODES = ('send', 'continue')
SUMMARY_LISTS = ('decisions', 'open_questions', 'next_steps', 'monitoring')
SUMMARY_TEXTS = ('context', 'outcome')
MAX_SUMMARY_TEXT = 1_500
MAX_SUMMARY_ITEMS = 10
MAX_SUMMARY_ITEM = 400

MAX_PARALLEL_RUNS = 2
_semaphores: dict[int, asyncio.Semaphore] = {}
_running: set[asyncio.Task] = set()


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    return _semaphores.setdefault(id(loop), asyncio.Semaphore(MAX_PARALLEL_RUNS))


class DelegationError(Exception):
    """Something the user can fix; the message is shown on the card or returned as a 400."""


# The summary: what the person reviews before a conversation is handed over


def clean_summary(raw) -> Optional[dict]:
    """The summary as the person edited it, bounded; None when it holds nothing."""
    if not isinstance(raw, dict):
        return None
    summary: dict = {}
    for key in SUMMARY_TEXTS:
        value = ' '.join(str(raw.get(key) or '').split())[:MAX_SUMMARY_TEXT]
        if value:
            summary[key] = value
    for key in SUMMARY_LISTS:
        values = raw.get(key)
        values = values if isinstance(values, list) else []
        kept = [' '.join(str(v).split())[:MAX_SUMMARY_ITEM] for v in values if isinstance(v, (str, int, float)) and str(v).strip()]
        if kept:
            summary[key] = kept[:MAX_SUMMARY_ITEMS]
    return summary or None


def render_summary(summary: Optional[dict]) -> str:
    summary = clean_summary(summary)
    if not summary:
        return ''
    titles = {
        'context': 'Context',
        'outcome': 'What the person wants',
        'decisions': 'Decisions made',
        'open_questions': 'Still open',
        'next_steps': 'Next steps',
        'monitoring': 'To keep an eye on',
    }
    lines = ['Handoff summary (the person reviewed this):']
    for key in ('context', 'outcome', 'decisions', 'open_questions', 'next_steps', 'monitoring'):
        value = summary.get(key)
        if not value:
            continue
        if isinstance(value, list):
            lines.append(f'{titles[key]}:')
            lines.extend(f'- {item}' for item in value)
        else:
            lines.append(f'{titles[key]}: {value}')
    return '\n'.join(lines)


SUMMARY_PROMPT = """Summarise the conversation below so an assistant can take it over. Write in the language the conversation is in.
Return only JSON in exactly this shape, with short plain sentences and nothing invented:
{"context": "what this is about", "outcome": "what the person wants to end up true", "decisions": ["..."], "open_questions": ["..."], "next_steps": ["..."], "monitoring": ["things to keep watching, with the condition"]}
Use an empty list or empty string when the conversation says nothing about a part.

Conversation:
"""


def parse_summary(text: str) -> Optional[dict]:
    from open_webui.utils.json_codec import JSONCodec

    start, end = (text or '').find('{'), (text or '').rfind('}')
    if start == -1 or end < start:
        return None
    try:
        return clean_summary(JSONCodec.loads(text[start : end + 1]))
    except Exception:
        return None


async def summarize(app, request, user, *, source_chat_id: str, source_message_id: str, scope: str) -> dict:
    """One model call that drafts the summary for the person to review. Read-only: it makes no chat and
    writes nothing; the agent's own model does it, so it needs nothing the person does not already have."""
    from open_webui.models.dana import DanaAgents
    from open_webui.utils import dana_agent
    from open_webui.utils.chat import generate_chat_completion

    chat = await Chats.get_chat_by_id_and_user_id(source_chat_id, user.id)
    if not chat:
        raise LookupError('Chat not found')
    if ((chat.chat or {}).get('meta') or {}).get('dana'):
        raise DelegationError('This is already a Dana chat')
    await _dana_model(app, request, user)
    names = {mid: m.get('name') for mid, m in (getattr(app.state, 'MODELS', None) or {}).items()}
    context = build_context({**(chat.chat or {}), 'title': chat.title}, scope, source_message_id, names)
    model_id = await dana_agent.effective_base(app, user, await DanaAgents.get(user.id))
    if not model_id:
        raise DelegationError('No model is available to write the summary')
    response = await generate_chat_completion(
        request,
        form_data={
            'model': model_id,
            'messages': [
                {'role': 'system', 'content': 'You write short, faithful handoff summaries. Return only valid JSON.'},
                {'role': 'user', 'content': SUMMARY_PROMPT + context['transcript']},
            ],
            'stream': False,
            'metadata': {'task': 'dana_handoff_summary'},
        },
        user=user,
    )
    message = ((response or {}).get('choices') or [{}])[0].get('message', {}) if isinstance(response, dict) else {}
    summary = parse_summary(message.get('content') or '')
    if summary is None:
        raise DelegationError('The summary could not be written')
    return {'summary': summary, 'message_count': context.get('message_count', 0), 'files': [f.get('name') for f in context.get('files', []) if isinstance(f, dict) and f.get('name')]}



# Context


def _speaker(message: dict, model_names: dict) -> str:
    if message.get('role') == 'user':
        return 'You'
    model = message.get('model') or ''
    return model_names.get(model) or model or 'Assistant'


def build_context(chat: dict, scope: str, message_id: str, model_names: Optional[dict] = None) -> dict:
    """The messages Dana gets, as a transcript, and the files attached to them.

    reply: the reply and the prompt that led to it. conversation: the branch up to and including the reply.
    When the transcript is too long the oldest messages are dropped, the newest are what Dana acts on.
    """
    if scope not in SCOPES:
        raise DelegationError(f'scope must be one of {", ".join(SCOPES)}')
    history = (chat or {}).get('history') or {}
    messages_map = history.get('messages') or {}
    if message_id not in messages_map:
        raise DelegationError('That message is not in this chat')
    branch = get_message_list(messages_map, message_id)
    if scope == 'reply':
        branch = branch[-2:] if len(branch) >= 2 and branch[-2].get('role') == 'user' else branch[-1:]

    model_names = model_names or {}
    parts = []
    for message in branch:
        text = (get_content_from_message(message) or '').strip()
        names = [f.get('name') for f in message.get('files') or [] if isinstance(f, dict) and f.get('name')]
        if names:
            text += ('\n' if text else '') + '[attached: ' + ', '.join(names) + ']'
        if text:
            parts.append(f'{_speaker(message, model_names)}:\n{text}')

    kept, size, dropped = [], 0, 0
    for part in reversed(parts):
        if size + len(part) > MAX_CONTEXT_CHARS and kept:
            dropped += 1
            continue
        kept.append(part[-MAX_CONTEXT_CHARS:])
        size += len(kept[-1])
    kept.reverse()
    transcript = '\n\n'.join(kept)
    if dropped:
        transcript = f'[{dropped} earlier message(s) left out]\n\n' + transcript

    files, seen = [], set()
    for message in branch:
        for item in message.get('files') or []:
            if not isinstance(item, dict) or item.get('type') != 'file':
                continue
            file_id = item.get('id') or (item.get('file') or {}).get('id')
            if not file_id or file_id in seen or str(file_id).startswith(('http:', 'https:', 'data:')):
                continue
            seen.add(file_id)
            files.append({'type': 'file', 'id': file_id, 'name': item.get('name') or file_id})

    return {
        'source_title': (chat or {}).get('title') or '',
        'transcript': transcript,
        'message_count': len(branch),
        'files': files[:MAX_FILES],
    }


async def _readable_files(files: list[dict], user) -> list[dict]:
    """Only files the user can still read go to Dana (one may have been deleted or unshared since)."""
    from open_webui.models.files import Files
    from open_webui.tools.builtin import _has_read_access_to_file

    kept = []
    for item in files:
        file = await Files.get_file_by_id(item['id'])
        if file and await _has_read_access_to_file(file, {'id': user.id, 'role': user.role}):
            kept.append(item)
    return kept


# Starting


async def _dana_model(app, request, user) -> dict:
    from open_webui.utils.models import check_model_access, get_all_models

    models = getattr(app.state, 'MODELS', None) or {}
    if DANA_MODEL_ID not in models:
        await get_all_models(request, user=user)
        models = getattr(app.state, 'MODELS', None) or {}
    model = models.get(DANA_MODEL_ID)
    if not model:
        raise DelegationError('Dana is not set up on this server')
    if user.role != 'admin':
        try:
            await check_model_access(user, model)
        except Exception:
            raise DelegationError('You do not have access to Dana')
    return model


def _title(instruction: str) -> str:
    text = ' '.join(instruction.split())
    return 'Dana · ' + (text[:60] + '…' if len(text) > 60 else text)


def context_block(delegation: DanaDelegationModel) -> str:
    """The snapshot travels inside Dana's first message, so every later turn (and any model mode) sees it.
    The app hides the block behind a "Context" chip; see src/dana/lib/chat/danaContext.ts."""
    context = delegation.context
    title = (context.get('source_title') or '').replace('"', "'")
    transcript = (context.get('transcript') or '').replace('</dana-context>', '</dana-context >')
    summary = render_summary(context.get('summary')).replace('</dana-context>', '</dana-context >')
    if summary:
        transcript = f'{summary}\n\nTranscript:\n{transcript}'
    return f'<dana-context source="{title}" chat="{delegation.source_chat_id}">\n{transcript}\n</dana-context>'


def first_message(delegation: DanaDelegationModel) -> str:
    return f'{delegation.instruction}\n\n{context_block(delegation)}'


async def _create_dana_chat(user, delegation: DanaDelegationModel, files: list[dict]):
    """The linked chat: the instruction (with the context) as the first message, the files attached to it."""
    label = delegation.context.get('source_title') or ''
    content = first_message(delegation)
    user_msg_id, assistant_msg_id = str(uuid4()), str(uuid4())
    now = int(time.time())
    chat = await Chats.insert_new_chat(
        str(uuid4()),
        user.id,
        ChatForm(
            chat={
                'title': _title(delegation.instruction),
                'models': [DANA_MODEL_ID],
                'history': {
                    'currentId': assistant_msg_id,
                    'messages': {
                        user_msg_id: {
                            'id': user_msg_id,
                            'parentId': None,
                            'role': 'user',
                            'content': content,
                            'files': files,
                            'childrenIds': [assistant_msg_id],
                            'timestamp': now,
                            'models': [DANA_MODEL_ID],
                        },
                        assistant_msg_id: {
                            'id': assistant_msg_id,
                            'parentId': user_msg_id,
                            'role': 'assistant',
                            'content': '',
                            'done': False,
                            'model': DANA_MODEL_ID,
                            'childrenIds': [],
                            'timestamp': now,
                        },
                    },
                },
                'messages': [{'role': 'user', 'content': content}],
                'files': files,
                'meta': {
                    'dana': {
                        'delegation_id': delegation.id,
                        'source_chat_id': delegation.source_chat_id,
                        'source_message_id': delegation.source_message_id,
                        'source_title': label,
                    }
                },
            },
        ),
    )
    if not chat:
        raise DelegationError('Could not create the Dana chat')
    return chat, user_msg_id, assistant_msg_id, files


async def start(
    app,
    request,
    user,
    *,
    source_chat_id: str,
    source_message_id: str,
    scope: str,
    mode: str,
    instruction: str,
    channel_id: Optional[str] = None,
    summary: Optional[dict] = None,
) -> DanaDelegationModel:
    instruction = (instruction or '').strip()
    if not instruction:
        raise DelegationError('Tell Dana what to do')
    if len(instruction) > MAX_INSTRUCTION:
        raise DelegationError(f'Keep the request under {MAX_INSTRUCTION} characters')
    if mode not in MODES:
        raise DelegationError(f'mode must be one of {", ".join(MODES)}')

    chat = await Chats.get_chat_by_id_and_user_id(source_chat_id, user.id)
    if not chat:
        raise LookupError('Chat not found')
    if ((chat.chat or {}).get('meta') or {}).get('dana'):
        raise DelegationError('This is already a Dana chat')
    await _dana_model(app, request, user)

    names = {mid: m.get('name') for mid, m in (getattr(app.state, 'MODELS', None) or {}).items()}
    context = build_context({**(chat.chat or {}), 'title': chat.title}, scope, source_message_id, names)
    context['files'] = await _readable_files(context['files'], user)
    reviewed = clean_summary(summary)
    if reviewed:
        context['summary'] = reviewed
    if channel_id:
        from open_webui.models.dana import DanaChannels

        channel = await DanaChannels.get(user.id, channel_id)
        if channel is None:
            raise LookupError('Channel not found')
        context['channel_id'] = channel.id

    delegation = await DanaDelegations.create(
        user.id,
        source_chat_id=source_chat_id,
        source_message_id=source_message_id,
        scope=scope,
        mode=mode,
        instruction=instruction,
        context=context,
    )
    return await _launch(app, user, delegation)


async def retry(app, request, user, delegation_id: str) -> DanaDelegationModel:
    old = await DanaDelegations.get_by_id_and_user(delegation_id, user.id)
    if not old:
        raise LookupError('Not found')
    if old.status != 'failed':
        raise DelegationError('Only a failed request can be retried')
    await _dana_model(app, request, user)
    context = {**old.context, 'files': await _readable_files(old.context.get('files') or [], user)}
    delegation = await DanaDelegations.create(
        user.id,
        source_chat_id=old.source_chat_id,
        source_message_id=old.source_message_id,
        scope=old.scope,
        mode=old.mode,
        instruction=old.instruction,
        context=context,
    )
    return await _launch(app, user, delegation)


async def _launch(app, user, delegation: DanaDelegationModel) -> DanaDelegationModel:
    chat, user_msg_id, assistant_msg_id, files = await _create_dana_chat(user, delegation, delegation.context['files'])
    delegation = await DanaDelegations.update(delegation.id, {'dana_chat_id': chat.id})
    await emit_change(delegation)
    await _emit(user.id, 'events', {'chat_id': chat.id, 'data': {'type': 'chat:list'}})

    task = asyncio.create_task(run(app, delegation.id, user_msg_id, assistant_msg_id, files))
    _running.add(task)
    task.add_done_callback(_running.discard)
    return delegation


# Running


async def _emit(user_id: str, event: str, payload: dict):
    try:
        from open_webui.socket.main import sio

        await sio.emit(event, payload, room=f'user:{user_id}')
    except Exception:
        log.exception('Could not send %s to %s', event, user_id)


async def emit_change(delegation: Optional[DanaDelegationModel]):
    if delegation:
        await _emit(
            delegation.user_id,
            'events',
            {
                'data': {
                    'type': 'dana:delegation:changed',
                    'data': {'id': delegation.id, 'chat_id': delegation.source_chat_id},
                }
            },
        )


async def _set(delegation_id: str, **changes) -> Optional[DanaDelegationModel]:
    delegation = await DanaDelegations.update(delegation_id, changes)
    await emit_change(delegation)
    if delegation and changes.get('status') in ('done', 'needs_approval', 'failed'):
        await _note_in_channel(delegation)
    return delegation


async def _note_in_channel(delegation: DanaDelegationModel) -> None:
    """Work sent to Dana for a channel: once it has an outcome, a short note in that channel links to the
    conversation the work was done in (which stays out of the sidebar). One note per request."""
    from uuid import NAMESPACE_URL, uuid5

    from open_webui.models.dana import DanaChannels
    from open_webui.models.users import Users
    from open_webui.utils import dana_channels

    channel_id = (delegation.context or {}).get('channel_id')
    if not channel_id or not delegation.dana_chat_id:
        return
    try:
        channel = await DanaChannels.get(delegation.user_id, channel_id)
        user = await Users.get_user_by_id(delegation.user_id)
        if user is None:
            return
        from open_webui.utils.dana_actions import _app

        target = channel.chat_id if channel else None
        if target is None:
            # The channel was deleted while the work ran: its note goes to the main conversation instead.
            from open_webui.models.dana import DanaAgents

            agent = await DanaAgents.get(delegation.user_id)
            target = agent.primary_chat_id if agent else None
            if target is None:
                return
        source = (delegation.context or {}).get('source_title') or ''
        await dana_channels.post_note(
            _app(),
            user,
            target,
            str(uuid5(NAMESPACE_URL, f'dana-delegation-note:{delegation.id}')),
            delegation.summary or delegation.error or delegation.instruction,
            {
                'delegation_note': {
                    'delegation_id': delegation.id,
                    'dana_chat_id': delegation.dana_chat_id,
                    'source_chat_id': delegation.source_chat_id,
                    'source_title': source,
                    'instruction': delegation.instruction,
                    'status': delegation.status,
                }
            },
        )
    except Exception:
        log.exception('Could not post the hand-off note in its channel')


def _summary(text: str) -> str:
    """Dana ends a handed-over request with a one-line outcome; that last paragraph is the card's summary."""
    paragraphs = [p for p in (text or '').strip().split('\n\n') if p.strip()]
    text = ' '.join((paragraphs[-1] if paragraphs else '').split())
    return text[:280] + '…' if len(text) > 280 else text


async def _settle(delegation: DanaDelegationModel, reply_text: str):
    """After Dana's turn: waiting on its proposal, or done with a short summary of the reply."""
    proposals = await DanaProposals.get_by_chat(delegation.user_id, delegation.dana_chat_id)
    pending = next((p for p in proposals if p.status == 'pending'), None)
    if pending:
        await _set(delegation.id, status='needs_approval', proposal_id=pending.id, summary=_summary(reply_text))
    else:
        await _set(delegation.id, status='done', summary=_summary(reply_text), error=None)


async def run(app, delegation_id: str, user_msg_id: str, assistant_msg_id: str, files: list[dict]):
    from open_webui.models.auths import Auths
    from open_webui.models.users import Users
    from open_webui.utils.auth import create_token
    from open_webui.utils.automations import _build_request, _resolve_model_defaults

    delegation = await DanaDelegations.get_by_id(delegation_id)
    if not delegation:
        return
    try:
        async with _semaphore():
            user = await Users.get_user_by_id(delegation.user_id)
            auth = await Auths.get_auth_by_id(delegation.user_id)
            if not user or not auth or user.archived_at or user.role not in ('user', 'admin'):
                raise DelegationError('Your account can no longer run Dana')
            delegation = await _set(delegation.id, status='running')
            token = create_token(
                data={'id': user.id, 'typ': 'automation', 'session_stamp': auth.session_stamp},
                expires_delta=timedelta(hours=1),
            )
            request = _build_request(app, token=token)
            form_data = {
                **await _resolve_model_defaults(app, DANA_MODEL_ID),
                'model': DANA_MODEL_ID,
                'messages': [{'role': 'user', 'content': first_message(delegation)}],
                'files': files,
                'stream': True,
                'chat_id': delegation.dana_chat_id,
                'id': assistant_msg_id,
                'parent_id': None,
                'user_message': {
                    'id': user_msg_id,
                    'parentId': None,
                    'role': 'user',
                    'content': first_message(delegation),
                    'files': files,
                },
                'session_id': f'dana:{delegation.id}',
                'background_tasks': {},
            }
            if await _memory_enabled(user):
                form_data.setdefault('features', {})['memory'] = True
            await app.state.CHAT_COMPLETION_HANDLER(request, form_data, user=user)

        reply = await Chats.get_message_by_id_and_message_id(delegation.dana_chat_id, assistant_msg_id)
        if reply and reply.get('error'):
            raise DelegationError(str((reply.get('error') or {}).get('content') or 'Dana could not finish'))
        if not reply or not reply.get('done'):
            raise DelegationError('Dana did not finish')
        await _settle(delegation, get_content_from_message(reply) or '')
    except (Exception, asyncio.CancelledError) as e:
        if not isinstance(e, DelegationError):
            log.exception('Dana delegation %s failed', delegation_id)
        reason = str(e)[:500] if isinstance(e, DelegationError) else 'Dana could not finish this request'
        await _set(delegation_id, status='failed', error=reason)
        if isinstance(e, asyncio.CancelledError):
            raise


async def _memory_enabled(user) -> bool:
    from open_webui.models.config import Config

    ui = (user.settings.ui or {}) if user.settings else {}
    memory = ui.get('memory')
    if memory is None:
        memory = ((await Config.get('ui.default_interface_settings')) or {}).get('memory')
    if memory is None:
        memory = await Config.get('memories.enable')
    return bool(memory)


# Proposals made in a linked chat move its delegation along.


async def on_proposal_change(proposal) -> None:
    if not proposal.chat_id:
        return
    delegation = await DanaDelegations.get_by_dana_chat(proposal.user_id, proposal.chat_id)
    if not delegation or delegation.status not in ('running', 'needs_approval', 'done'):
        return
    if proposal.status == 'pending':
        await _set(delegation.id, status='needs_approval', proposal_id=proposal.id)
    elif proposal.status in ('applied', 'partial', 'rejected') and delegation.proposal_id == proposal.id:
        # The card shows the proposal's own per-item outcome, so only the state moves here.
        await _set(delegation.id, status='done')


async def source_chat_for(user_id: str, chat_id: Optional[str]) -> Optional[str]:
    """Where an inbox item about a linked chat should point: the chat the user asked in."""
    if not chat_id:
        return None
    delegation = await DanaDelegations.get_by_dana_chat(user_id, chat_id)
    return delegation.source_chat_id if delegation and delegation.mode == 'send' else None


async def sweep_stale() -> int:
    try:
        return await DanaDelegations.fail_stale(STALE_AFTER)
    except Exception:
        log.exception('Could not sweep stale Dana delegations')
        return 0
