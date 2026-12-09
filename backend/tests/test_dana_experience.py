"""The agent experience: plain replies by default, visual results only when asked, Chat unchanged."""

from open_webui.utils import dana_context, dana_experience


def test_generative_ui_in_chat_always_and_in_the_agent_only_when_asked():
    plain = [{'role': 'user', 'content': 'What is on my calendar tomorrow?'}]
    chart = [{'role': 'user', 'content': 'Make a chart of my spending this month'}]
    persian = [{'role': 'user', 'content': [{'type': 'text', 'text': 'یک جدول از کارهای این هفته بساز'}]}]
    assert dana_experience.genui_allowed('gpt-mini', plain)
    assert not dana_experience.genui_allowed('dana', plain)
    assert dana_experience.genui_allowed('dana', chart)
    assert dana_experience.genui_allowed('dana', persian)
    # The latest request decides, not an earlier one.
    assert not dana_experience.genui_allowed('dana', chart + [{'role': 'assistant', 'content': 'Done'}] + plain)


def test_the_agent_gets_no_follow_ups_or_tags_and_chat_keeps_them():
    tasks = {'follow_up_generation': True, 'tags_generation': True, 'title_generation': True}
    with dana_context.acting_as(dana_context.AGENT):
        assert dana_experience.agent_tasks(dict(tasks)) == {'title_generation': True}
    with dana_context.acting_as(dana_context.CHAT):
        assert dana_experience.agent_tasks(dict(tasks)) == tasks
    assert dana_experience.agent_tasks(None) is None
