"""Deliver a notification to every phone/browser a user turned push on for, and log the outcome for them."""

import asyncio
import json
import logging
import os
import re
from datetime import datetime
from typing import Optional

from open_webui.models.push import PushDeliveries, PushSubscriptions
from open_webui.utils import webpush

log = logging.getLogger(__name__)

PERSIAN_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')


def user_language(user) -> str:
    settings = getattr(user, 'settings', None)
    ui = (getattr(settings, 'ui', None) if settings is not None else None) or {}
    locale = ui.get('locale') or os.environ.get('DEFAULT_LOCALE') or 'en-US'
    return 'fa' if str(locale).lower().startswith('fa') else 'en'


def reminder_text(title: str, occurrence: datetime, lang: str, description: Optional[str] = None) -> tuple[str, str]:
    """Notification title and body for a reminder occurring at `occurrence` (aware, in the user's time zone)."""
    clock = occurrence.strftime('%H:%M')
    if lang == 'fa':
        body = f'یادآوری · ساعت {clock}'.translate(PERSIAN_DIGITS)
    else:
        body = f'Reminder · {clock}'
    if description:
        body = f'{body}\n{description.strip()[:200]}'
    return title[:120] or ('یادآوری' if lang == 'fa' else 'Reminder'), body


def _plain_snippet(text: str, limit: int = 160) -> str:
    """The start of a reply as one plain line: no code blocks, Markdown markers or thinking."""
    text = re.sub(r'<details\b.*?</details>', ' ', text or '', flags=re.S | re.I)
    text = re.sub(r'```.*?(```|$)', ' ', text, flags=re.S)
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'(^|\s)(#{1,6}|>|[-*+]|\d+\.)\s+', r'\1', text, flags=re.M)
    text = re.sub(r'[*_`~|]+', '', text)
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + '…'


def reply_ready_text(lang: str, chat_title: Optional[str], content: Optional[str]) -> tuple[str, str]:
    """Title and body for "your reply is ready": the chat's title, then the start of the reply."""
    ready = 'پاسخ دانا آماده است' if lang == 'fa' else 'Your reply from Dana is ready'
    title = (chat_title or '').strip()[:120] or ready
    snippet = _plain_snippet(content or '')
    return title, snippet or ready


def test_text(lang: str) -> tuple[str, str]:
    if lang == 'fa':
        return 'دانا', 'اعلان آزمایشی: یادآوری‌ها روی این گوشی می‌رسند.'
    return 'Dana', 'Test notification: reminders will arrive on this device.'


async def notify_user(
    user,
    *,
    kind: str,
    dedupe_key: str,
    title: str,
    body: str,
    url: str = '/',
    tag: Optional[str] = None,
    event_id: Optional[str] = None,
    occurrence_at: Optional[int] = None,
    log_title: Optional[str] = None,
) -> Optional[dict]:
    """Send to all the user's devices once per dedupe_key. Returns {status, sent, failed}, or None when this
    dedupe_key was already delivered (an earlier poll, another worker, or before a restart)."""
    delivery_id = await PushDeliveries.claim(
        user.id, kind, dedupe_key, title=log_title or title, event_id=event_id, occurrence_at=occurrence_at
    )
    if delivery_id is None:
        return None

    subscriptions = await PushSubscriptions.get_by_user(user.id)
    if not subscriptions:
        await PushDeliveries.finish(delivery_id, 'no_device', error='Phone notifications are not turned on for any device')
        return {'status': 'no_device', 'sent': 0, 'failed': 0}

    lang = user_language(user)
    payload = json.dumps(
        {'title': title, 'body': body, 'url': url, 'tag': tag or dedupe_key, 'lang': lang, 'data': {'event_id': event_id}},
        ensure_ascii=False,
    ).encode()

    async def deliver(subscription):
        result = await webpush.send(
            {'endpoint': subscription.endpoint, 'p256dh': subscription.p256dh, 'auth': subscription.auth},
            payload,
            topic=None,
        )
        if result.gone:
            await PushSubscriptions.delete_by_id(subscription.id)
        else:
            await PushSubscriptions.record_result(subscription.id, result.ok, result.error)
        return subscription, result

    results = await asyncio.gather(*(deliver(s) for s in subscriptions))
    sent = sum(1 for _, r in results if r.ok)
    failed = len(results) - sent
    errors = '; '.join(
        f'{(s.user_agent or "device")[:40]}: {r.error}' + (' (device removed)' if r.gone else '')
        for s, r in results
        if not r.ok
    )
    status = 'sent' if sent else 'failed'
    await PushDeliveries.finish(delivery_id, status, sent=sent, failed=failed, error=errors or None)
    if failed:
        log.warning('Push delivery %s for user %s: %s sent, %s failed: %s', kind, user.id, sent, failed, errors)
    return {'status': status, 'sent': sent, 'failed': failed}


TITLE_WAIT_SECONDS = 4
DEFAULT_CHAT_TITLES = {'New Chat', 'گفتگوی جدید', 'چت جدید'}

# Background sends, kept referenced so the event loop does not drop them mid-flight.
_reply_tasks: set[asyncio.Task] = set()


async def notify_reply_ready(request, user, metadata: dict, chat_title: Optional[str], content: Optional[str]):
    """Tell the user's phones that a chat reply finished, unless they are looking at that chat right now.

    Only for replies the user waits for: workflow runs send their own notification, and a reply followed by
    another (a sub-agent still working, a queued message) waits for the last one."""
    chat_id = metadata.get('chat_id')
    message_id = metadata.get('message_id')
    if not chat_id or not message_id or metadata.get('automation_id'):
        return None
    if not webpush.get_vapid_config() or not await PushSubscriptions.get_by_user(user.id):
        return None

    from open_webui.socket.main import is_user_watching_chat
    from open_webui.utils.subagents import has_upcoming_reply

    # The title of a new chat is written just after its first reply; give it a moment.
    await asyncio.sleep(TITLE_WAIT_SECONDS)
    if await is_user_watching_chat(user.id, chat_id):
        return None
    if await has_upcoming_reply(request, user.id, chat_id, message_id):
        return None

    from open_webui.models.chats import Chats

    chat_title = (await Chats.get_chat_title_by_id(chat_id)) or chat_title
    if (chat_title or '').strip() in DEFAULT_CHAT_TITLES:
        chat_title = None
    title, body = reply_ready_text(user_language(user), chat_title, content)
    return await notify_user(
        user,
        kind='chat',
        dedupe_key=f'chat:{chat_id}:{message_id}',
        title=title,
        body=body,
        url=f'/c/{chat_id}',
        # One notification per chat: a newer reply replaces the older one instead of stacking.
        tag=f'chat:{chat_id}',
        log_title=title,
    )


def schedule_reply_ready(request, user, metadata: dict, chat_title: Optional[str], content: Optional[str]) -> None:
    """Send "your reply is ready" without holding up the end of the reply."""

    async def run():
        try:
            await notify_reply_ready(request, user, metadata, chat_title, content)
        except Exception:
            log.exception('Reply-ready notification failed for chat %s', metadata.get('chat_id'))

    task = asyncio.create_task(run())
    _reply_tasks.add(task)
    task.add_done_callback(_reply_tasks.discard)
