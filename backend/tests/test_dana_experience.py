"""The agent experience: no automatic generated UI, a server-side response policy, Chat unchanged."""

import asyncio

from open_webui.utils import dana_context, dana_experience


def test_generative_ui_never_in_the_agent_and_unchanged_in_chat():
    for text in ('What is on my calendar tomorrow?', 'Make a chart of my spending', 'یک جدول از کارهای این هفته بساز'):
        messages = [{'role': 'user', 'content': text}]
        assert dana_experience.genui_allowed('gpt-mini', messages)
        assert not dana_experience.genui_allowed('dana', messages)


def test_the_genui_filter_adds_nothing_for_the_agent(monkeypatch):
    from open_webui.genui import hooks

    class Settings:
        enabled = True
        compact_history = False
        presentation = type('P', (), {'enabled': False, 'mode': 'off', 'delegate_models': [], 'model_id': None})()

    async def settings():
        return Settings()

    monkeypatch.setattr(hooks, 'get_settings', settings)
    monkeypatch.setattr(hooks, 'build_instructions', lambda s: 'GENUI INSTRUCTIONS')
    flt = hooks.GenUIFilter()
    for model, expect in (('dana', False), ('gpt-mini', True)):
        body = {'model': model, 'messages': [{'role': 'user', 'content': 'Make a chart of my spending'}]}
        out = asyncio.run(flt.inlet(body, __model__={'id': model}))
        assert ('GENUI INSTRUCTIONS' in str(out['messages'])) is expect, model


def test_the_response_policy_is_appended_once_and_stays_last():
    form = {'messages': [{'role': 'system', 'content': 'Personal prompt.'}, {'role': 'user', 'content': 'hi'}]}
    dana_experience.apply_response_policy(form)
    dana_experience.apply_response_policy(form)
    system = form['messages'][0]['content']
    assert system.count(dana_experience.POLICY_MARK) == 1 and system.index('Personal prompt.') < system.index(
        dana_experience.POLICY_MARK
    )
    # The model's own prompt, prepended later by the provider route, keeps the policy last.
    from open_webui.utils.misc import add_or_update_system_message

    messages = add_or_update_system_message('Preset prompt.', form['messages'])
    assert messages[0]['content'].startswith('Preset prompt.')
    assert messages[0]['content'].rstrip().endswith(dana_experience.RESPONSE_POLICY.splitlines()[-1].strip())
    # No system message yet: one is made.
    bare = {'messages': [{'role': 'user', 'content': 'hi'}]}
    dana_experience.apply_response_policy(bare)
    assert bare['messages'][0]['role'] == 'system'


def test_the_agent_gets_no_follow_ups_or_tags_and_chat_keeps_them():
    tasks = {'follow_up_generation': True, 'tags_generation': True, 'title_generation': True}
    with dana_context.acting_as(dana_context.AGENT):
        assert dana_experience.agent_tasks(dict(tasks)) == {'title_generation': True}
    with dana_context.acting_as(dana_context.CHAT):
        assert dana_experience.agent_tasks(dict(tasks)) == tasks
    assert dana_experience.agent_tasks(None) is None
