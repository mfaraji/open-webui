"""Channels of the personal agent: named conversations with the same agent, the work tied to them, and who
may reach them.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import json

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from fastapi import HTTPException
from open_webui.models.automations import AutomationRuns, Automations
from open_webui.models.chat_messages import ChatMessages
from open_webui.models.chats import Chats
from open_webui.models.dana import DanaAgents, DanaChannels, DanaTasks
from open_webui.routers import dana as dana_router
from open_webui.tools import dana_channel_tools, dana_workflow_tools
from open_webui.utils import dana_actions, dana_agent, dana_channels, dana_context, dana_delegation, dana_workflows
from open_webui.utils.dana_context import AGENT, Run, acting_as

from test_dana_workflows import delivered, fake_request, make_workflow, new_user, run, run_chat_for, settle


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    async def dana_model(app, request, user):
        return {'id': 'dana'}

    monkeypatch.setattr(dana_actions, 'emit', nothing)
    monkeypatch.setattr(dana_actions, '_app', lambda: fake_request().app)
    monkeypatch.setattr(dana_delegation, '_dana_model', dana_model)


async def channel(user, name='Fitness'):
    return await dana_channels.create(fake_request().app, None, user, name)


async def messages_of(chat_id):
    return await ChatMessages.get_messages_map_by_chat_id(chat_id) or {}


def test_a_channel_is_one_more_conversation_with_the_same_agent():
    async def go():
        user = await new_user()
        main = await dana_agent.ensure_primary(fake_request().app, None, user)
        fitness = await channel(user, '  #Fitness ')
        assert fitness.name == 'Fitness'
        chat = await Chats.get_chat_by_id_and_user_id(fitness.chat_id, user.id)
        # An ordinary chat on the agent's engine: nothing of its own to configure.
        assert chat.title == 'Fitness' and chat.chat['models'] == ['dana']
        assert chat.chat['meta']['dana'] == {'channel': True}
        # It is the agent's conversation (so the agent may act in it) and stays out of Chat's list.
        assert await dana_context.is_agent_chat(user.id, fitness.chat_id)
        listed = await Chats.get_chat_title_id_list_by_user_id(user.id, exclude_dana=True)
        assert fitness.chat_id not in {c.id for c in listed} and main not in {c.id for c in listed}
        # Names are unique (case and a leading # ignored) and the main conversation's names are taken.
        for bad in ('fitness', '#FITNESS', 'main', '', 'x' * 61, 'a{b}'):
            with pytest.raises(dana_channels.ChannelError):
                await channel(user, bad)
        views = await dana_channels.views(user.id)
        assert [v['name'] for v in views] == ['Fitness'] and views[0]['archived'] is False
        # "main" is the main conversation, never a channel.
        assert await dana_channels.resolve(user.id, 'main') is None
        assert (await dana_channels.resolve(user.id, '#fitness')).id == fitness.id
        with pytest.raises(LookupError):
            await dana_channels.resolve(user.id, 'Cooking')

    run(go())


def test_each_channel_keeps_its_own_history_and_knows_where_it_is():
    async def go():
        user = await new_user()
        main = await dana_agent.ensure_primary(fake_request().app, None, user)
        fitness = await channel(user)
        travel = await channel(user, 'Travel')
        await dana_channels.post_note(fake_request().app, user, fitness.chat_id, 'n1', 'Leg day', {'x': 1})
        assert set(await messages_of(fitness.chat_id)) == {'n1'}
        assert await messages_of(travel.chat_id) == {} and await messages_of(main) == {}
        # The agent is told which conversation it is in and which channels exist; the same agent and memory.
        block = await dana_channels.prompt_block(user.id, fitness.chat_id)
        assert '"Fitness" channel' in block and '"Travel"' in block and 'never create one on your own' in block
        assert 'main conversation' in await dana_channels.prompt_block(user.id, main)
        assert await dana_channels.prompt_block(user.id, 'some-other-chat') == ''

    run(go())


def test_a_workflow_set_up_in_a_channel_reports_there():
    async def go():
        user = await new_user()
        main = await dana_agent.ensure_primary(fake_request().app, None, user)
        fitness = await channel(user)
        # Asked in the Fitness channel: the channel is inferred from where it was set up.
        made = await make_workflow(user, name='Workout plan', objective='Plan the day', chat_id=fitness.chat_id)
        assert made['channel'] == {'id': fitness.id, 'name': 'Fitness', 'chat_id': fitness.chat_id}
        automation = await Automations.get_by_id(made['id'])
        ok = await AutomationRuns.insert(automation.id, 'success', chat_id=(await run_chat_for(user)).id)
        await dana_workflows.after_run(fake_request().app, automation.id, ok)
        await settle()
        assert (await delivered(ok.id)).card_chat_id == fitness.chat_id
        assert dana_workflows.card_message_id(ok.id) in await messages_of(fitness.chat_id)
        assert dana_workflows.card_message_id(ok.id) not in await messages_of(main)
        # Set up in the main conversation: it reports there.
        other = await make_workflow(user, name='News', objective='Headlines', chat_id=main)
        assert other['channel'] is None
        # Renaming the channel keeps its history and its work.
        await dana_channels.rename(user, fitness.id, 'Health')
        assert (await dana_workflows.view(await Automations.get_by_id(made['id'])))['channel']['name'] == 'Health'
        assert dana_workflows.card_message_id(ok.id) in await messages_of(fitness.chat_id)
        assert (await Chats.get_chat_by_id(fitness.chat_id)).title == 'Health'
        # Moved by conversation: to the main conversation and back, by name.
        moved = await dana_workflows.update(user.id, made['id'], channel='main')
        assert moved['channel'] is None
        moved = await dana_workflows.update(user.id, made['id'], channel='health')
        assert moved['channel']['id'] == fitness.id
        with pytest.raises(dana_workflows.WorkflowError):
            await dana_workflows.update(user.id, made['id'], channel='Cooking')

    run(go())


def test_deleting_a_channel_moves_its_work_to_the_main_conversation():
    async def go():
        user = await new_user()
        main = await dana_agent.ensure_primary(fake_request().app, None, user)
        fitness = await channel(user)
        made = await make_workflow(user, name='Workout plan', objective='Plan the day', chat_id=fitness.chat_id)
        task = await DanaTasks.create(user.id, 'Buy shoes', source_chat_id=fitness.chat_id)
        # Archiving only hides it: the work stays and keeps reporting there.
        await dana_channels.set_archived(user, fitness.id, True)
        assert (await dana_channels.views(user.id))[0]['archived'] is True
        automation = await Automations.get_by_id(made['id'])
        assert automation.is_active and (await dana_workflows.channel_of(automation)).id == fitness.id
        # Deleting it deletes the conversation, never the work.
        result = await dana_channels.delete(fake_request().app, user, fitness.id)
        assert result['deleted'] == 'Fitness' and result['tasks'] == 1
        assert [w['name'] for w in result['workflows']] == ['Workout plan']
        assert await Chats.get_chat_by_id(fitness.chat_id) is None
        assert await dana_channels.views(user.id) == []
        automation = await Automations.get_by_id(made['id'])
        assert automation.is_active and dana_workflows.workflow_meta(automation)['channel_id'] is None
        assert (await DanaTasks.get_by_id_and_user(task.id, user.id)).source_chat_id == main
        # The main conversation says what moved.
        notes = [m for m in (await messages_of(main)).values() if (m.get('meta') or {}).get('dana', {}).get('channel_deleted')]
        assert len(notes) == 1 and 'Workout plan' in notes[0]['content']

    run(go())


def test_the_main_conversation_cannot_be_archived_or_deleted():
    async def go():
        user = await new_user()
        main = await dana_agent.ensure_primary(fake_request().app, None, user)
        fitness = await channel(user)
        plain = await run_chat_for(user)
        for chat_id in (main, fitness.chat_id):
            with pytest.raises(HTTPException) as e:
                await dana_channels.refuse_chat_removal(await Chats.get_chat_by_id(chat_id))
            assert e.value.status_code == 400
        await dana_channels.refuse_chat_removal(await Chats.get_chat_by_id(plain.id))  # Chat is unchanged
        # Not through the agent either: it is not a channel, and deleting needs an approved card.
        with acting_as(AGENT):
            out = json.loads(await dana_channel_tools.archive_channel('main', __user__={'id': user.id}))
            assert 'cannot be archived' in out['error']
            out = json.loads(await dana_channel_tools.rename_channel('main', 'X', __user__={'id': user.id}))
            assert 'cannot be renamed' in out['error']
        with pytest.raises(dana_actions.ProposalError):
            await dana_actions.create_proposal(user.id, None, 'Delete', [{'kind': 'channel_delete', 'channel': 'main'}])

    run(go())


def test_the_agent_manages_channels_by_conversation_and_deletes_only_with_approval():
    async def go():
        user = await new_user()
        await dana_agent.ensure_primary(fake_request().app, None, user)
        who = {'id': user.id, 'role': 'user'}
        request = fake_request()
        with acting_as(AGENT):
            names = {t.__name__ for t in dana_workflow_tools.tools_for(False)}
            assert {'list_channels', 'create_channel', 'rename_channel', 'archive_channel'} <= names
            made = json.loads(await dana_channel_tools.create_channel('Fitness', __request__=request, __user__=who))
            assert made['created'] and made['name'] == 'Fitness'
            again = json.loads(await dana_channel_tools.create_channel('fitness', __request__=request, __user__=who))
            assert 'already a channel' in again['error']
            renamed = json.loads(await dana_channel_tools.rename_channel('Fitness', 'Gym', __user__=who))
            assert renamed['name'] == 'Gym'
            listed = json.loads(await dana_channel_tools.list_channels(__user__=who))
            assert [c['name'] for c in listed] == ['Gym']
        # A workflow run gets no channel tools; Chat gets none of the agent's tools.
        with acting_as(AGENT, Run('a', 'e', user.id)):
            assert 'create_channel' not in {t.__name__ for t in dana_workflow_tools.tools_for(False)}
        with acting_as(dana_context.CHAT):
            assert dana_workflow_tools.tools_for(False) is None
        # Deleting: a card first; nothing is deleted until the person approves it.
        gym = await dana_channels.resolve(user.id, 'Gym')
        proposal = await dana_actions.create_proposal(user.id, None, 'Delete Gym', [{'kind': 'channel_delete', 'channel': 'Gym'}])
        assert proposal.items[0]['show']['title'] == 'Gym'
        assert await DanaChannels.get(user.id, gym.id) is not None
        applied = await dana_actions.apply_proposal(user.id, proposal.id, None)
        assert applied.status == 'applied'
        assert await DanaChannels.get(user.id, gym.id) is None

    run(go())


def test_another_user_cannot_reach_a_channel_or_its_work():
    async def go():
        owner, other = await new_user(), await new_user()
        fitness = await channel(owner)
        made = await make_workflow(owner, name='Workout plan', objective='Plan', chat_id=fitness.chat_id)
        assert not await dana_context.is_agent_chat(other.id, fitness.chat_id)
        assert await Chats.get_chat_by_id_and_user_id(fitness.chat_id, other.id) is None
        assert await dana_channels.views(other.id) == []
        with pytest.raises(LookupError):
            await dana_channels.resolve(other.id, 'Fitness')
        with pytest.raises(LookupError):
            await dana_channels.rename(other, fitness.id, 'Mine')
        with pytest.raises(LookupError):
            await dana_channels.delete(fake_request().app, other, fitness.id)
        # The routes give the same 404 as a missing channel.
        with pytest.raises(HTTPException) as e:
            await dana_router.update_channel(fitness.id, dana_router.ChannelUpdateForm(name='Mine'), user=other)
        assert e.value.status_code == 404
        with pytest.raises(HTTPException) as e:
            await dana_router.delete_channel(fake_request(), fitness.id, user=other)
        assert e.value.status_code == 404
        # Their workflows cannot be pointed at it, and a proposal cannot name it.
        theirs = await make_workflow(other, name='Mine', objective='x')
        with pytest.raises(dana_workflows.WorkflowError):
            await dana_workflows.update(other.id, theirs['id'], channel=fitness.id)
        with pytest.raises(dana_actions.ProposalError):
            await dana_actions.create_proposal(other.id, None, 'Delete', [{'kind': 'channel_delete', 'channel': fitness.id}])
        # Nor can the agent of another person post into it.
        assert await dana_channels.prompt_block(other.id, fitness.chat_id) == ''
        with pytest.raises(LookupError):
            await dana_channels.post_note(fake_request().app, other, fitness.chat_id, 'n', 'x', {})
        assert (await DanaChannels.get(owner.id, fitness.id)).name == 'Fitness'
        assert (await Automations.get_by_id(made['id'])).user_id == owner.id

    run(go())


def test_a_channel_whose_conversation_vanished_is_cleaned_up():
    async def go():
        user = await new_user()
        await dana_agent.ensure_primary(fake_request().app, None, user)
        fitness = await channel(user)
        made = await make_workflow(user, name='Workout plan', objective='Plan', chat_id=fitness.chat_id)
        await Chats.delete_chat_by_id_and_user_id(fitness.chat_id, user.id)  # e.g. "delete all chats"
        assert await dana_channels.views(user.id) == []
        automation = await Automations.get_by_id(made['id'])
        assert automation.is_active and dana_workflows.workflow_meta(automation)['channel_id'] is None

    run(go())


def test_the_channel_routes():
    async def go():
        user = await new_user()
        made = await dana_router.create_channel(fake_request(), dana_router.ChannelForm(name='Fitness'), user=user)
        assert made['name'] == 'Fitness' and made['ongoing_work'] == 0
        with pytest.raises(HTTPException) as e:
            await dana_router.create_channel(fake_request(), dana_router.ChannelForm(name='FITNESS'), user=user)
        assert e.value.status_code == 400
        renamed = await dana_router.update_channel(made['id'], dana_router.ChannelUpdateForm(name='Gym'), user=user)
        assert renamed['name'] == 'Gym' and renamed['chat_id'] == made['chat_id']
        archived = await dana_router.update_channel(made['id'], dana_router.ChannelUpdateForm(archived=True), user=user)
        assert archived['archived'] is True
        assert [c['name'] for c in await dana_router.list_channels(user=user)] == ['Gym']
        deleted = await dana_router.delete_channel(fake_request(), made['id'], user=user)
        assert deleted['deleted'] == 'Gym'
        assert await dana_router.list_channels(user=user) == []

    run(go())
