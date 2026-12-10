"""Chat and the personal agent are two experiences: the agent's conversations (main, channels, work sent to
it, the chats its workflows ran in) never show up in Chat's history, pins, folders, tags, archive or search,
and Chat's conversations never show up on the agent's side. Enforced on the server.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import types
import uuid

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from fastapi import HTTPException
from open_webui.internal.db import get_async_db_context
from open_webui.models.automations import AutomationRuns
from open_webui.models.chats import ChatForm, Chats
from open_webui.models.dana import DanaDelegations
from open_webui.models.folders import FolderForm, Folders
from open_webui.routers import chats as chats_router
from open_webui.routers import dana as dana_router
from open_webui.routers.search import search_workspace
from open_webui.utils import dana_actions, dana_agent, dana_channels, dana_delegation

from test_dana_workflows import fake_request, make_workflow, new_user, run

WORD = 'pomegranate'


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    async def dana_model(app, request, user):
        return {'id': 'dana'}

    monkeypatch.setattr(dana_actions, 'emit', nothing)
    monkeypatch.setattr(dana_delegation, '_dana_model', dana_model)


async def chat(user_id, title):
    return await Chats.insert_new_chat(
        str(uuid.uuid4()), user_id, ChatForm(chat={'title': title, 'history': {'messages': {}}})
    )


async def account():
    """One person with every kind of conversation, all titled with the same word."""
    user = await new_user()
    app = fake_request().app
    regular = await chat(user.id, f'{WORD} recipes')
    main = await dana_agent.ensure_primary(app, None, user)
    await Chats.update_chat_title_by_id(main, f'{WORD} main')
    channel = await dana_channels.create(app, None, user, f'{WORD} channel')
    sent = await chat(user.id, f'{WORD} sent to the agent')
    source = await chat(user.id, f'{WORD} source')
    delegation = await DanaDelegations.create(
        user.id, source_chat_id=source.id, source_message_id='m1', scope='reply', mode='send', instruction='x',
        context={'source_title': source.title},
    )
    await DanaDelegations.update(delegation.id, {'dana_chat_id': sent.id})
    ran = await chat(user.id, f'{WORD} workflow run')
    workflow = await make_workflow(user)
    await AutomationRuns.insert(workflow['id'], 'success', chat_id=ran.id)
    agent = {main, channel.chat_id, sent.id, ran.id}
    return types.SimpleNamespace(user=user, chat={regular.id, source.id}, agent=agent, channel=channel, main=main)


def ids(rows):
    return {getattr(row, 'id', None) or row['id'] for row in rows}


def test_chat_lists_never_include_the_agents_conversations():
    async def go():
        a = await account()
        uid = a.user.id
        everything = a.chat | a.agent
        # Pinned, in a folder, tagged and later archived: the agent's conversations still never appear.
        folder = await Folders.insert_new_folder(uid, FolderForm(name='Kitchen'))
        for chat_id in everything:
            await Chats.toggle_chat_pinned_by_id(chat_id)
        assert ids(await Chats.get_pinned_chats_by_user_id(uid)) == a.chat
        for chat_id in everything:
            await Chats.toggle_chat_pinned_by_id(chat_id)
            await Chats.update_chat_folder_id_by_id_and_user_id(chat_id, uid, folder.id)
            await Chats.update_chat_tags_by_id(chat_id, ['food'])
        assert ids(await Chats.get_chats_by_folder_id_and_user_id(folder.id, uid)) == a.chat
        assert ids(await Chats.get_chats_by_folder_ids_and_user_id([folder.id], uid)) == a.chat
        assert ids(await Chats.get_chat_list_by_user_id_and_tag_name(uid, 'food')) == a.chat
        assert ids(await Chats.get_chat_title_id_list_by_user_id(uid, include_folders=True)) == a.chat
        assert ids(await Chats.get_chats_by_user_id_and_search_text(uid, WORD)) == a.chat
        assert ids(await Chats.get_chats_by_user_id_and_search_text(uid, '')) == a.chat

        for chat_id in everything:
            await Chats.toggle_chat_archive_by_id(chat_id)
        assert ids(await Chats.get_archived_chat_list_by_user_id(uid)) == a.chat
        assert await Chats.count_archived_chats_by_user_id(uid) == len(a.chat)
        assert ids(await Chats.get_archived_chats_by_user_id(uid)) == a.chat

    run(go())


def test_chat_search_routes_never_return_the_agents_conversations():
    async def go():
        a = await account()
        request = fake_request()
        found = await chats_router.search_user_chats(request, text=WORD, page=1, user=a.user, db=None)
        assert ids(found) == a.chat
        listed = await chats_router.get_session_user_chat_list(
            request, user=a.user, page=1, limit=None, include_pinned=True, include_folders=True,
            sort_by='updated_at', sort_dir='desc', status='all', db=None,
        )
        assert ids(listed) == a.chat
        # The app-wide search (the search dialog) too.
        async with get_async_db_context() as db:
            result = await search_workspace(db, a.user, WORD, 'chat', 'all', '', 1, ('chat',))
        assert {item.id.removeprefix('chat:') for item in result.items} == a.chat

    run(go())


def test_another_accounts_lists_are_unaffected_and_see_nothing_of_this_one():
    async def go():
        a, b = await account(), await account()
        assert ids(await Chats.get_chat_title_id_list_by_user_id(a.user.id)) == a.chat
        assert ids(await Chats.get_chat_title_id_list_by_user_id(b.user.id)) == b.chat
        async with get_async_db_context() as db:
            result = await search_workspace(db, b.user, WORD, 'all', 'all', '', 1, ('chat',))
        assert {item.id.removeprefix('chat:') for item in result.items} == b.chat

    run(go())


def test_chat_actions_that_would_bring_an_agent_conversation_into_chat_are_refused():
    async def go():
        a = await account()
        request = fake_request()
        folder = await Folders.insert_new_folder(a.user.id, FolderForm(name='Kitchen'))
        move = chats_router.ChatFolderIdForm(folder_id=folder.id)
        for chat_id in a.agent:
            with pytest.raises(HTTPException) as pinned:
                await chats_router.pin_chat_by_id(request, chat_id, user=a.user, db=None)
            with pytest.raises(HTTPException) as moved:
                await chats_router.update_chat_folder_id_by_id(request, chat_id, move, user=a.user, db=None)
            with pytest.raises(HTTPException) as copied:
                await dana_channels.refuse_in_chat(await Chats.get_chat_by_id(chat_id))  # clone and fork
            assert pinned.value.status_code == moved.value.status_code == copied.value.status_code == 400
            chat = await Chats.get_chat_by_id(chat_id)
            assert not chat.pinned and chat.folder_id is None
        # Regular chats are unaffected.
        for chat_id in a.chat:
            await dana_channels.refuse_in_chat(await Chats.get_chat_by_id(chat_id))
            assert (await chats_router.pin_chat_by_id(request, chat_id, user=a.user, db=None)).pinned

    run(go())


def test_the_server_says_which_experience_a_conversation_opens_in():
    async def go():
        a, b = await account(), await account()
        for chat_id in a.agent:
            assert await dana_router.chat_experience(chat_id, user=a.user) == {'experience': 'agent'}
            # Someone else's agent conversation is nothing special to them (and reveals nothing).
            assert await dana_router.chat_experience(chat_id, user=b.user) == {'experience': 'chat'}
        for chat_id in a.chat | {str(uuid.uuid4())}:
            assert await dana_router.chat_experience(chat_id, user=a.user) == {'experience': 'chat'}

    run(go())


def test_the_agent_side_lists_only_its_own_places():
    async def go():
        a = await account()
        # Its sidebar's sources: the main conversation and its channels; no general conversation history.
        assert not hasattr(dana_router, 'list_agent_chats') and not hasattr(dana_agent, 'list_agent_chats')
        channels = await dana_router.list_channels(user=a.user)
        assert {c['chat_id'] for c in channels} == {a.channel.chat_id}
        assert not ({c['chat_id'] for c in channels} & a.chat)
        assert (await dana_router.get_primary_chat(user=a.user))['chat_id'] == a.main

    run(go())


def test_chat_bulk_operations_never_touch_the_agents_conversations():
    async def go():
        a, b = await account(), await account()
        uid = a.user.id
        # Archive all, then unarchive all: only Chat's conversations move.
        assert await Chats.archive_all_chats_by_user_id(uid)
        for chat_id in a.agent:
            assert not (await Chats.get_chat_by_id(chat_id)).archived
        for chat_id in a.chat:
            assert (await Chats.get_chat_by_id(chat_id)).archived
        assert await Chats.unarchive_all_chats_by_user_id(uid)
        for chat_id in a.chat:
            assert not (await Chats.get_chat_by_id(chat_id)).archived

        # Mark all read leaves the agent's unread state alone.
        for chat_id in a.agent | a.chat:
            await Chats.mark_chat_unread_by_id(chat_id, uid)
        await Chats.mark_chats_read_by_user_id(uid)
        for chat_id in a.agent:
            assert (await Chats.get_chat_by_id(chat_id)).last_read_at == 0
        for chat_id in a.chat:
            assert (await Chats.get_chat_by_id(chat_id)).last_read_at

        # Delete all: every Chat conversation goes, every agent conversation stays; another account untouched.
        assert await dana_channels.delete_chat_only(uid)
        for chat_id in a.chat:
            assert await Chats.get_chat_by_id(chat_id) is None
        for chat_id in a.agent | b.agent | b.chat:
            assert await Chats.get_chat_by_id(chat_id) is not None

        # Usage stats and the stats export leave them out; the personal data export keeps them.
        assert not ids((await Chats.get_chats_by_user_id(uid)).items) & a.agent
        assert ids((await Chats.get_chats_by_user_id(uid, with_agent=True)).items) >= a.agent

    run(go())


def test_the_agents_conversations_cannot_be_removed_renamed_shared_or_tagged_from_chat():
    async def go():
        a = await account()
        request = fake_request()
        for chat_id in a.agent:
            for call in (
                chats_router.delete_chat_by_id(request, chat_id, user=a.user, db=None),
                chats_router.archive_chat_by_id(request, chat_id, user=a.user, db=None),
                chats_router.share_chat_by_id(request, chat_id, user=a.user, db=None),
                chats_router.add_tag_by_id_and_tag_name(request, chat_id, chats_router.TagForm(name='food'), user=a.user, db=None),
            ):
                with pytest.raises(HTTPException) as refused:
                    await call
                assert refused.value.status_code == 400
            chat = await Chats.get_chat_by_id(chat_id)
            assert chat is not None and not chat.archived and not chat.share_id
            # Renaming is refused; the chat page's ordinary saves (no title change) still pass.
            with pytest.raises(HTTPException):
                await dana_channels.refuse_rename(chat, {'title': 'renamed'})
            await dana_channels.refuse_rename(chat, {'title': chat.title, 'history': {}})
            await dana_channels.refuse_rename(chat, {'history': {'messages': {}}})
            saved = await chats_router.update_chat_by_id(
                request, chat_id, ChatForm(chat={'history': {'messages': {}}}), user=a.user, db=None
            )
            assert saved is not None and (await Chats.get_chat_by_id(chat_id)).title == chat.title
            with pytest.raises(HTTPException):
                await chats_router.update_chat_by_id(request, chat_id, ChatForm(chat={'title': 'renamed'}), user=a.user, db=None)
            assert (await Chats.get_chat_by_id(chat_id)).title == chat.title
        # Chat's own conversations: all of it still works.
        for chat_id in a.chat:
            await chats_router.update_chat_by_id(request, chat_id, ChatForm(chat={'title': 'renamed'}), user=a.user, db=None)
            assert (await Chats.get_chat_by_id(chat_id)).title == 'renamed'
            assert await chats_router.delete_chat_by_id(request, chat_id, user=a.user, db=None)

    run(go())
