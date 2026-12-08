"""Automation runs on a machine get a Chrome Browser tab for their chat, closed after the run.

Runs against the installed app (it imports open_webui.utils.machines), e.g. inside the Open WebUI image.
"""

import asyncio

import pytest

import open_webui.utils.machines as machines

CHAT = {'chat_id': 'chat-1'}


class FakeMachine:
    def __init__(self, tabs=(), chrome_available=True, fail_on=None):
        self.calls = []
        self.tabs = None if tabs is None else list(tabs)  # None: the machine has no browser API
        self.chrome_available = chrome_available
        self.fail_on = fail_on

    async def __call__(self, request, user, metadata, path, extra_params=None, *, method='GET', body=None, file=None):
        assert metadata == {'chat_id': 'chat-1', 'machine_id': 'sandbox'}
        self.calls.append((method, path, body))
        if self.fail_on == (method, path):
            raise RuntimeError('machine down')
        if path == '/browser/tabs':
            return None if self.tabs is None else {'tabs': self.tabs}
        if method == 'POST' and path == '/browser/sessions':
            return {'id': 'tab-1', 'chrome_available': self.chrome_available}
        return {}


@pytest.fixture
def machine(monkeypatch):
    def install(fake):
        monkeypatch.setattr(machines, 'get_machine_json', fake)
        return fake

    async def connections(user):
        return [{'id': 'sandbox'}]

    monkeypatch.setattr('open_webui.utils.tether.get_machine_connections', connections)
    return install


def run(coro):
    return asyncio.run(coro)


def test_opens_chrome_tab_and_closes_it(machine):
    fake = machine(FakeMachine())
    tab = run(machines.open_machine_browser_tab(None, None, dict(CHAT), 'sandbox'))
    assert tab == 'tab-1'
    assert fake.calls == [
        ('GET', '/browser/tabs', None),
        ('POST', '/browser/sessions', {}),
        ('PATCH', '/browser/sessions/tab-1', {'mode': 'chrome'}),
    ]
    run(machines.close_machine_browser_tab(None, None, dict(CHAT), 'sandbox', tab))
    assert fake.calls[-1] == ('DELETE', '/browser/sessions/tab-1', None)


def test_leaves_an_existing_tab_alone(machine):
    fake = machine(FakeMachine(tabs=[{'session_id': 'mine'}]))
    assert run(machines.open_machine_browser_tab(None, None, dict(CHAT), 'sandbox')) is None
    assert fake.calls == [('GET', '/browser/tabs', None)]


def test_machine_without_browser_is_skipped(machine):
    fake = machine(FakeMachine(tabs=None))
    assert run(machines.open_machine_browser_tab(None, None, dict(CHAT), 'sandbox')) is None
    assert fake.calls == [('GET', '/browser/tabs', None)]


def test_no_chrome_closes_the_proxy_tab(machine):
    fake = machine(FakeMachine(chrome_available=False))
    assert run(machines.open_machine_browser_tab(None, None, dict(CHAT), 'sandbox')) is None
    assert fake.calls[-1] == ('DELETE', '/browser/sessions/tab-1', None)


def test_failed_chrome_switch_closes_the_tab_and_does_not_raise(machine):
    fake = machine(FakeMachine(fail_on=('PATCH', '/browser/sessions/tab-1')))
    assert run(machines.open_machine_browser_tab(None, None, dict(CHAT), 'sandbox')) is None
    assert fake.calls[-1] == ('DELETE', '/browser/sessions/tab-1', None)


def test_no_machine_or_chat_does_nothing(machine):
    fake = machine(FakeMachine())
    assert run(machines.open_machine_browser_tab(None, None, dict(CHAT), None)) is None
    assert run(machines.open_machine_browser_tab(None, None, {}, 'sandbox')) is None
    run(machines.close_machine_browser_tab(None, None, dict(CHAT), 'sandbox', None))
    assert fake.calls == []
