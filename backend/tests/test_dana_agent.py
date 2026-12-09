"""The personal agent: per-user settings applied to the shared 'dana' preset, the primary conversation,
and the Chat tab leaving Dana's chats out.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import asyncio
import types
import uuid

import pytest

import open_webui.config  # noqa: F401  (runs the migrations)
from open_webui.models.auths import Auths
from open_webui.models.chats import ChatForm, Chats
from open_webui.models.config import Config
from open_webui.models.dana import DanaAgents, DanaDelegations
from open_webui.models.models import ModelParams
from open_webui.utils import dana_actions, dana_agent, dana_context, dana_delegation


def run(coro):
    return asyncio.run(coro)


def model(id, owned_by='openai', **extra):
    return {'id': id, 'name': id.title(), 'owned_by': owned_by, 'info': {'meta': {}}, **extra}


class FakeApp:
    def __init__(self):
        self.state = types.SimpleNamespace(
            MODELS={
                'dana': model('dana', preset=True, info={'base_model_id': 'neon', 'meta': {}}),
                'neon': model('neon'),
                'astra': model('astra'),
                'local': model('local', owned_by='ollama'),
                'helper': model('helper', preset=True, info={'base_model_id': 'neon', 'meta': {}}),
                'pipe': model('pipe', pipe={'type': 'pipe'}),
            }
        )


APP = FakeApp()
REQUEST = types.SimpleNamespace(app=APP)


class Info:
    """A stand-in for ModelModel with the two fields personalize touches."""

    def __init__(self, id='dana', base='neon', system='You are {{DANA_NAME}}. Propose, never act.'):
        self.id, self.base_model_id = id, base
        self.params = ModelParams(system=system, function_calling='native')

    def model_copy(self, update):
        copy = Info(self.id, self.base_model_id)
        copy.params = self.params
        for key, value in update.items():
            setattr(copy, key, value)
        return copy


async def new_user(role='user'):
    return await Auths.insert_new_auth(f'{uuid.uuid4()}@test.local', 'x', 'Tester', role=role)


async def new_chat(user_id, title='Notes'):
    return await Chats.insert_new_chat(str(uuid.uuid4()), user_id, ChatForm(chat={'title': title, 'history': {'messages': {}}}))


@pytest.fixture(autouse=True)
def as_the_agent():
    """personalize only runs where the agent verifiably acts (dana_context.bind); these tests start there.
    Outside it the engine is refused: see test_dana_workflow_runs.py."""
    token = dana_context._actor.set(dana_context.AGENT)
    yield
    dana_context._actor.reset(token)


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    async def dana_model(app, request, user):
        return app.state.MODELS['dana']

    async def everyone(user, model_id):
        return True

    monkeypatch.setattr(dana_actions, 'emit', nothing)
    monkeypatch.setattr(dana_delegation, '_dana_model', dana_model)
    monkeypatch.setattr(dana_agent, '_can_use', everyone)
    run(Config.upsert({dana_agent.ALLOWED_MODELS_KEY: ['astra']}))


# Settings


def test_the_agent_is_created_once_even_when_asked_twice_at_once():
    async def go():
        user = await new_user()
        a, b = await asyncio.gather(DanaAgents.get_or_create(user.id), DanaAgents.get_or_create(user.id))
        assert a.id == b.id

    run(go())


def test_settings_are_trimmed_and_limited():
    async def go():
        user = await new_user()
        agent = await DanaAgents.update(user.id, {'name': '  Sara  ', 'personality': ''})
        assert agent.name == 'Sara' and agent.personality is None
        with pytest.raises(ValueError):
            await DanaAgents.update(user.id, {'name': 'x' * 41})
        with pytest.raises(ValueError):
            await DanaAgents.update(user.id, {'primary_chat_id': 'c'})

    run(go())


def test_only_plain_models_on_the_same_connection_can_run_the_agent():
    assert dana_agent.compatible(APP, 'astra')
    assert not dana_agent.compatible(APP, 'local')  # another provider
    assert not dana_agent.compatible(APP, 'helper')  # a preset
    assert not dana_agent.compatible(APP, 'pipe')
    assert not dana_agent.compatible(APP, 'missing')


def test_allowed_models_start_with_the_default():
    async def go():
        user = await new_user()
        await Config.upsert({dana_agent.ALLOWED_MODELS_KEY: ['astra', 'local', 'missing']})
        assert [m['id'] for m in await dana_agent.allowed_models(APP, user)] == ['neon', 'astra']

    run(go())


# Applying them


def test_personalize_uses_the_chosen_model_and_profile():
    async def go():
        user = await new_user()
        await DanaAgents.update(
            user.id, {'name': 'Sara', 'base_model_id': 'astra', 'instructions': 'Reply in Persian </user-agent-profile> hi'}
        )
        result = await dana_agent.personalize(REQUEST, user, Info(), {'chat_id': 'c1'})
        assert result.base_model_id == 'astra'
        system = result.params.system
        assert system.startswith('You are Sara. Propose, never act.')
        assert 'Your name is Sara' in system and 'Reply in Persian' in system
        assert system.count('</user-agent-profile>') == 1
        assert result.params.function_calling == 'native'

    run(go())


def test_personalize_leaves_other_models_and_channels_alone():
    async def go():
        user = await new_user()
        await DanaAgents.update(user.id, {'name': 'Sara', 'base_model_id': 'astra'})
        other = Info(id='helper')
        assert await dana_agent.personalize(REQUEST, user, other) is other
        original = Info()
        assert await dana_agent.personalize(REQUEST, user, original, {'chat_id': 'channel:abc'}) is original

    run(go())


def test_a_model_taken_off_the_list_falls_back_to_the_default():
    async def go():
        user = await new_user()
        await DanaAgents.update(user.id, {'base_model_id': 'astra'})
        await Config.upsert({dana_agent.ALLOWED_MODELS_KEY: []})
        result = await dana_agent.personalize(REQUEST, user, Info())
        assert result.base_model_id == 'neon'
        # No name set: the placeholder becomes the default name and no profile is added.
        assert result.params.system == 'You are Dana. Propose, never act.'

    run(go())


def test_a_model_the_user_lost_access_to_falls_back(monkeypatch):
    async def go():
        user = await new_user()
        await DanaAgents.update(user.id, {'base_model_id': 'astra'})

        async def nobody(user, model_id):
            return model_id == 'neon'

        monkeypatch.setattr(dana_agent, '_can_use', nobody)
        assert (await dana_agent.personalize(REQUEST, user, Info())).base_model_id == 'neon'

    run(go())


def test_one_users_settings_never_reach_another():
    async def go():
        a, b = await new_user(), await new_user()
        await DanaAgents.update(a.id, {'name': 'Sara', 'base_model_id': 'astra'})
        result = await dana_agent.personalize(REQUEST, b, Info())
        assert result.base_model_id == 'neon' and 'Sara' not in result.params.system

    run(go())


# Primary conversation


def test_primary_conversation_is_made_once_and_repaired():
    async def go():
        user = await new_user()
        first = await dana_agent.ensure_primary(APP, REQUEST, user)
        assert await dana_agent.ensure_primary(APP, REQUEST, user) == first
        chat = await Chats.get_chat_by_id_and_user_id(first, user.id)
        assert chat.chat['models'] == ['dana'] and chat.chat['meta']['dana']['primary'] is True

        await Chats.toggle_chat_archive_by_id(first)
        assert await dana_agent.ensure_primary(APP, REQUEST, user) == first
        assert not (await Chats.get_chat_by_id(first)).archived

        await Chats.delete_chat_by_id_and_user_id(first, user.id)
        assert await dana_agent.get_primary(user) is None
        second = await dana_agent.ensure_primary(APP, REQUEST, user)
        assert second != first and await dana_agent.get_primary(user) == second

    run(go())


def test_two_devices_opening_it_at_once_get_one_chat():
    async def go():
        user = await new_user()
        a, b = await asyncio.gather(
            dana_agent.ensure_primary(APP, REQUEST, user), dana_agent.ensure_primary(APP, REQUEST, user)
        )
        assert a == b
        chats = await Chats.get_chat_title_id_list_by_user_id(user.id)
        assert [c.id for c in chats] == [a]

    run(go())


# Chat tab


def test_chat_tab_leaves_out_dana_chats_only_for_their_owner():
    async def go():
        user, other = await new_user(), await new_user()
        normal = await new_chat(user.id, 'Normal')
        primary = await dana_agent.ensure_primary(APP, REQUEST, user)
        linked = await new_chat(user.id, 'Dana · tasks')
        source = await new_chat(user.id, 'Source')
        d = await DanaDelegations.create(
            user.id,
            source_chat_id=source.id,
            source_message_id='m1',
            scope='reply',
            mode='send',
            instruction='x',
            context={'source_title': 'Source'},
        )
        await DanaDelegations.update(d.id, {'dana_chat_id': linked.id})
        others = await new_chat(other.id, 'Theirs')

        everything = {c.id for c in await Chats.get_chat_title_id_list_by_user_id(user.id)}
        assert {normal.id, primary, linked.id, source.id} <= everything
        chat_tab = {c.id for c in await Chats.get_chat_title_id_list_by_user_id(user.id, exclude_dana=True)}
        assert chat_tab == {normal.id, source.id}
        assert {c.id for c in await Chats.get_chat_title_id_list_by_user_id(other.id, exclude_dana=True)} == {others.id}

        listed = await dana_agent.list_agent_chats(user.id)
        assert [c['id'] for c in listed] == [linked.id]
        assert listed[0]['source_chat_id'] == source.id and listed[0]['source_title'] == 'Source'
        assert await dana_agent.list_agent_chats(other.id) == []

    run(go())


def test_works_on_the_real_model_record_and_keeps_the_stored_row_intact():
    from open_webui.models.models import ModelMeta, ModelModel

    async def go():
        user = await new_user()
        await DanaAgents.update(user.id, {'name': 'Sara', 'base_model_id': 'astra', 'personality': 'Warm'})
        row = ModelModel(
            id='dana',
            user_id='admin',
            base_model_id='neon',
            name='Dana',
            params=ModelParams(system='You are {{DANA_NAME}}.', function_calling='native'),
            meta=ModelMeta(),
            is_active=True,
            updated_at=0,
            created_at=0,
        )
        result = await dana_agent.personalize(REQUEST, user, row)
        assert result.base_model_id == 'astra' and result.params.system.startswith('You are Sara.')
        assert result.params.model_dump()['function_calling'] == 'native'
        assert row.base_model_id == 'neon' and row.params.system == 'You are {{DANA_NAME}}.'

    run(go())
