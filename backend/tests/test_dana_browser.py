"""Dana's web browser: the sandbox's Chrome through its browser tools only, in conversation always (when the
person may use the machine), in a workflow run only when the workflow lists "browser". The sandbox's own
firewall (public web, private ranges blocked) is checked against a real container, not here."""

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from open_webui.utils import dana_browser, dana_workflows, machines
from open_webui.utils.dana_context import AGENT, CHAT, Run, acting_as

from test_dana_workflows import fake_request, make_workflow, new_user, run, run_chat_for

SHELL = ('run_command', 'write_file', 'read_file', 'list_files', 'desktop_action', 'display_file')


def machine_tools(calls):
    def tool(name):
        async def call(**kwargs):
            calls.append((name, kwargs))
            return {'ok': name}

        return {'type': 'terminal', 'tool_id': 'machine:sandbox', 'callable': call}

    return {name: tool(name) for name in (*dana_browser.BROWSER_TOOLS, *SHELL)}


@pytest.fixture
def machine(monkeypatch):
    state = {'allowed': True, 'tabs': []}

    async def can_use_machine(user, machine_id, request=None):
        return state['allowed'] and machine_id == 'sandbox'

    async def open_tab(request, user, metadata, machine_id):
        state['tabs'].append((metadata['chat_id'], machine_id))
        return None

    monkeypatch.setattr(machines, 'can_use_machine', can_use_machine)
    monkeypatch.setattr(machines, 'open_machine_browser_tab', open_tab)
    return state


def test_the_agent_browses_with_the_browser_tools_only(machine):
    async def go():
        user = await new_user()
        metadata = {'chat_id': 'agent-chat-1'}
        # Chat is untouched: its own machine choice and capability, nothing filtered.
        with acting_as(CHAT):
            assert await dana_browser.for_request(None, user, metadata, 'other', True) == ('other', True, False)
        # The agent always gets the browser's machine, whatever was asked, even though its model has the
        # terminal capability off.
        with acting_as(AGENT):
            assert await dana_browser.for_request(None, user, metadata, None, False) == ('sandbox', True, True)
            assert await dana_browser.for_request(None, user, metadata, 'other', False) == ('sandbox', True, True)
            calls = []
            tools = {**machine_tools(calls), 'search_web': {'type': 'builtin'}}
            dana_browser.keep_browser_only(tools, None, user, metadata)
            assert set(tools) == {*dana_browser.BROWSER_TOOLS, 'search_web'}
            # No tab until it actually browses; then the conversation's tab (kept for later messages).
            assert machine['tabs'] == []
            await tools['browser_action']['callable'](actions=[{'action': 'navigate', 'url': 'https://example.org'}])
            assert machine['tabs'] == [('agent-chat-1', 'sandbox')] and calls[0][0] == 'browser_action'
            # Someone who may not use the machine gets no browser and no machine at all.
            machine['allowed'] = False
            assert await dana_browser.for_request(None, user, metadata, 'other', True) == (None, False, True)

    run(go())


def test_a_workflow_browses_only_when_it_lists_the_browser(machine):
    async def go():
        user = await new_user()
        with_browser = await make_workflow(user, name='Prices', objective='Check the price page', tools=['browse'])
        without = await make_workflow(user, name='Digest', objective='A short digest', tools=['tasks'])

        async def prepared(made):
            run_ = Run(made['id'], 'exec-1', user.id)
            metadata = {'chat_id': (await run_chat_for(user)).id}
            await dana_workflows.prepare_run(run_, metadata, {})
            return run_, metadata

        for made, expect in ((with_browser, True), (without, False)):
            run_, metadata = await prepared(made)
            automation = await __import__('open_webui.models.automations', fromlist=['_']).Automations.get_by_id(made['id'])
            assert (await dana_browser.run_machine(user, automation)) == ('sandbox' if expect else None)
            with acting_as(AGENT, run_):
                picked = await dana_browser.for_request(None, user, metadata, 'sandbox' if expect else None, False)
                assert picked == (('sandbox', True, True) if expect else (None, False, True))
                tools = machine_tools([])
                dana_browser.keep_browser_only(tools, None, user, metadata)
                await dana_workflows.guard_run_tools(None, user, tools, metadata)
                assert set(tools) == (set(dana_browser.BROWSER_TOOLS) if expect else set())
                # In a run the runner opens and closes the tab, not the tools.
                assert machine['tabs'] == []

        # A Chat automation never gets the agent's browser machine.
        assert await dana_browser.run_machine(user, type('A', (), {'meta': {'dana_scope': 'chat'}})()) is None

        # Listing the browser is refused when the person may not use the machine.
        machine['allowed'] = False
        with pytest.raises(dana_workflows.WorkflowError):
            await make_workflow(user, name='Nope', objective='Open the site', tools=['browser'])

    run(go())
