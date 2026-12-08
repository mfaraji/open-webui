"""Deliver a notification to every phone/browser a user turned push on for, and log the outcome for them."""

import asyncio
import json
import logging
import os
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
