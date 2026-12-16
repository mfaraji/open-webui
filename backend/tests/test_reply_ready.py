""""Your reply is ready" phone notifications: the text, who counts as watching, and when nothing is sent.

Needs the app (imports open_webui): run inside the Open WebUI image with a throwaway DATABASE_URL,
e.g. sqlite:////tmp/reply-ready-test.db.
"""

import asyncio
import time
from types import SimpleNamespace

import pytest

from open_webui.socket import main as socket_main
from open_webui.utils import push_notify


def user(locale='fa-IR'):
    return SimpleNamespace(id='u1', settings=SimpleNamespace(ui={'locale': locale}))


def test_text_uses_chat_title_and_start_of_reply():
    title, body = push_notify.reply_ready_text('en', 'Trip to Shiraz', '## Plan\n\n**Day 1:** visit [Eram](https://x.y) garden.')
    assert title == 'Trip to Shiraz'
    assert body == 'Plan Day 1: visit Eram garden.'


def test_text_drops_code_and_thinking_and_falls_back():
    reply = '<details type="reasoning">secret thoughts</details>\n```py\nprint(1)\n```'
    assert push_notify.reply_ready_text('fa', None, reply) == ('پاسخ دانا آماده است', 'پاسخ دانا آماده است')
    assert push_notify.reply_ready_text('en', '  ', '') == ('Your reply from Dana is ready', 'Your reply from Dana is ready')


def test_long_reply_is_cut():
    _, body = push_notify.reply_ready_text('en', 'x', 'word ' * 100)
    assert len(body) <= 160 and body.endswith('…')


@pytest.fixture
def pool(monkeypatch):
    sessions = {}
    monkeypatch.setattr(socket_main, 'get_session_pool_batches', lambda: [list(sessions.items())])
    return sessions


def test_watching_needs_this_chat_in_front_and_a_fresh_report(pool):
    now = int(time.time())
    pool['a'] = {'id': 'u1', 'chat_ids': ['c1'], 'visible': True, 'visible_at': now}
    assert socket_main.is_user_watching_chat('u1', 'c1')
    assert not socket_main.is_user_watching_chat('u1', 'c2')  # another chat
    assert not socket_main.is_user_watching_chat('u2', 'c1')  # someone else

    pool['a'] = {'id': 'u1', 'chat_ids': ['c1'], 'visible': False, 'visible_at': now}
    assert not socket_main.is_user_watching_chat('u1', 'c1')  # app in the background

    pool['a'] = {'id': 'u1', 'chat_ids': ['c1'], 'visible': True, 'visible_at': now - 600}
    assert not socket_main.is_user_watching_chat('u1', 'c1')  # froze before it could say so

    pool['a'] = {'id': 'u1', 'chat_ids': ['c1']}
    assert not socket_main.is_user_watching_chat('u1', 'c1')  # never reported


@pytest.fixture
def sent(monkeypatch, pool):
    calls = []

    async def fake_notify(u, **kwargs):
        calls.append(kwargs)
        return {'status': 'sent', 'sent': 1, 'failed': 0}

    async def subscriptions(user_id):
        return [object()]

    async def no_upcoming(*args):
        return False

    async def chat_title(chat_id):
        return 'Trip to Shiraz'

    from open_webui.models.chats import Chats
    from open_webui.utils import subagents

    monkeypatch.setattr(push_notify, 'TITLE_WAIT_SECONDS', 0)
    monkeypatch.setattr(push_notify, 'notify_user', fake_notify)
    monkeypatch.setattr(push_notify.webpush, 'get_vapid_config', lambda: ('key', 'mailto:x@y.z'))
    monkeypatch.setattr(push_notify.PushSubscriptions, 'get_by_user', subscriptions)
    monkeypatch.setattr(subagents, 'has_upcoming_reply', no_upcoming)
    monkeypatch.setattr(Chats, 'get_chat_title_by_id', chat_title)
    return calls


def run(metadata, content='Here is the plan.'):
    return asyncio.run(push_notify.notify_reply_ready(None, user(), metadata, 'New Chat', content))


META = {'chat_id': 'c1', 'message_id': 'm1'}


def test_sends_when_not_watching(sent):
    assert run(META)['status'] == 'sent'
    assert sent == [
        {
            'kind': 'chat',
            'dedupe_key': 'chat:c1:m1',
            'title': 'Trip to Shiraz',
            'body': 'Here is the plan.',
            'url': '/c/c1',
            'tag': 'chat:c1',
            'log_title': 'Trip to Shiraz',
        }
    ]


def test_skips_a_chat_being_watched(sent, pool):
    pool['a'] = {'id': 'u1', 'chat_ids': ['c1'], 'visible': True, 'visible_at': int(time.time())}
    assert run(META) is None and sent == []


def test_skips_workflow_runs_and_users_without_devices(sent, monkeypatch):
    assert run({**META, 'automation_id': 'w1'}) is None

    async def none(user_id):
        return []

    monkeypatch.setattr(push_notify.PushSubscriptions, 'get_by_user', none)
    assert run(META) is None
    assert sent == []


def test_waits_for_the_last_reply(sent, monkeypatch):
    from open_webui.utils import subagents

    async def upcoming(*args):
        return True

    monkeypatch.setattr(subagents, 'has_upcoming_reply', upcoming)
    assert run(META) is None and sent == []


def test_untitled_chat_uses_ready_text(sent, monkeypatch):
    from open_webui.models.chats import Chats

    async def untitled(chat_id):
        return 'New Chat'

    monkeypatch.setattr(Chats, 'get_chat_title_by_id', untitled)
    run(META, content='')
    assert sent[0]['title'] == 'پاسخ دانا آماده است'
