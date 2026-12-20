"""Shared and agent-only memory: Chat sees shared memories only, the agent sees both, a conversation with
memory switched off sees and writes nothing, and the person's own pages see everything.

Run inside the Open WebUI image with a throwaway DATABASE_URL (see test_dana_actions.py).
"""

import asyncio
import json
import types
import uuid

import open_webui.config  # noqa: F401  (runs the migrations)
import pytest
from fastapi import HTTPException
from open_webui.models.auths import Auths
from open_webui.models.chats import ChatForm, Chats
from open_webui.models.memories import Memories
from open_webui.retrieval.vector.main import SearchResult
from open_webui.utils import dana_actions, dana_memory
from open_webui.utils.dana_memory import AGENT, CHAT, OFF, OWNER


def run(coro):
    return asyncio.run(coro)


class FakeVectors:
    """Stands in for the vector store: remembers ids, and a search returns every id it holds."""

    def __init__(self):
        self.items = {}

    async def upsert(self, collection_name, items):
        for item in items:
            self.items[item['id']] = item

    async def delete(self, collection_name, ids=None, filter=None):
        for id in ids or []:
            self.items.pop(id, None)

    async def delete_collection(self, collection_name):
        self.items.clear()

    async def search(self, collection_name, vectors, limit, **kwargs):
        ids = list(self.items)[:limit]
        return SearchResult(
            ids=[ids],
            documents=[[self.items[id]['text'] for id in ids]],
            metadatas=[[self.items[id]['metadata'] for id in ids]],
            distances=[[0.9 for _ in ids]],
        )


@pytest.fixture
def vectors(monkeypatch):
    from open_webui.routers import memories as memories_router
    from open_webui.tools import builtin

    fake = FakeVectors()

    async def nothing(*args, **kwargs):
        return None

    monkeypatch.setattr(memories_router, 'ASYNC_VECTOR_DB_CLIENT', fake)
    monkeypatch.setattr(builtin, 'ASYNC_VECTOR_DB_CLIENT', fake, raising=False)
    monkeypatch.setattr(memories_router, 'publish_event', nothing)
    monkeypatch.setattr(memories_router, 'check_memories_permission', nothing)
    monkeypatch.setattr(dana_actions, 'emit', nothing)
    return fake


def fake_request(metadata=None):
    async def embed(text, prefix=None, user=None):
        return [[0.1, 0.2]] * len(text) if isinstance(text, list) else [0.1, 0.2]

    app = types.SimpleNamespace(state=types.SimpleNamespace(EMBEDDING_FUNCTION=embed))
    return types.SimpleNamespace(app=app, state=types.SimpleNamespace(metadata=metadata or {}))


async def new_user():
    return await Auths.insert_new_auth(f'{uuid.uuid4()}@test.local', 'x', 'Tester', role='user')


async def seed(user_id):
    """One shared memory, one agent-only, one from before visibility existed (no meta)."""
    with dana_memory.using(OWNER):
        shared = await Memories.insert_new_memory(user_id, 'likes tea', 'user', meta={'created_by': 'manual'})
        private = await Memories.insert_new_memory(
            user_id, 'planning a surprise', 'context', meta={'created_by': 'manual', 'dana_visibility': 'agent_only'}
        )
    legacy = await Memories.insert_new_memory(user_id, 'lives in Tehran', 'user')
    # A row written before this feature carries no visibility at all.
    from open_webui.internal.db import get_async_db_context
    from open_webui.models.memories import Memory

    async with get_async_db_context() as db:
        row = await db.get(Memory, legacy.id)
        row.meta = None
        await db.commit()
    return shared, private, legacy


async def contents(user_id, scope):
    with dana_memory.using(scope):
        return {m.content for m in await Memories.get_memories_by_user_id(user_id)}


def test_each_scope_sees_what_it_may():
    async def go():
        user = await new_user()
        await seed(user.id)
        everything = {'likes tea', 'planning a surprise', 'lives in Tehran'}
        assert await contents(user.id, OWNER) == everything
        assert await contents(user.id, AGENT) == everything
        # Chat: shared only, and a memory without visibility counts as shared.
        assert await contents(user.id, CHAT) == {'likes tea', 'lives in Tehran'}
        assert await contents(user.id, OFF) == set()
        with dana_memory.using(CHAT):
            rows = await Memories.get_memories_by_user_id(user.id, all_scopes=True)
        assert {m.content for m in rows} == everything

    run(go())


def test_new_memories_get_their_visibility_from_where_they_were_made():
    async def go():
        user = await new_user()
        with dana_memory.using(CHAT):
            chat = await Memories.insert_new_memory(user.id, 'from chat', meta={'created_by': 'tool'})
            with pytest.raises(ValueError):
                await Memories.insert_new_memory(user.id, 'secret', meta={'dana_visibility': 'agent_only'})
        with dana_memory.using(AGENT):
            asked = await Memories.insert_new_memory(user.id, 'asked to remember', meta={'created_by': 'tool'})
            noticed = await Memories.insert_new_memory(user.id, 'noticed', meta={'created_by': 'background_review'})
            between_us = await Memories.insert_new_memory(
                user.id, 'between us', meta={'created_by': 'tool', 'dana_visibility': 'agent_only'}
            )
            reviewed_shared = await Memories.insert_new_memory(
                user.id, 'review shared', meta={'created_by': 'background_review', 'dana_visibility': 'shared'}
            )
        with dana_memory.using(OFF):
            with pytest.raises(ValueError):
                await Memories.insert_new_memory(user.id, 'anything')
        manual = await Memories.insert_new_memory(user.id, 'typed in settings', meta={'created_by': 'manual'})

        assert dana_memory.visibility_of(chat) == 'shared'
        assert dana_memory.visibility_of(asked) == 'shared'
        assert dana_memory.visibility_of(noticed) == 'agent_only'
        assert dana_memory.visibility_of(between_us) == 'agent_only'
        assert dana_memory.visibility_of(reviewed_shared) == 'shared'
        assert dana_memory.visibility_of(manual) == 'shared'
        assert chat.meta['created_by'] == 'tool'

    run(go())


def test_chat_cannot_touch_agent_only_memories():
    async def go():
        user = await new_user()
        shared, private, _ = await seed(user.id)
        with dana_memory.using(CHAT):
            assert await Memories.update_memory_by_id_and_user_id(private.id, user.id, 'changed') is None
            assert await Memories.delete_memory_by_id_and_user_id(private.id, user.id) is False
            # Nor make a shared one private.
            assert await Memories.update_memory_by_id_and_user_id(shared.id, user.id, None, visibility='agent_only') is None
            for op in (
                {'action': 'replace', 'id': private.id, 'content': 'x'},
                {'action': 'move', 'id': private.id, 'path': 'a/b'},
                {'action': 'remove', 'id': private.id},
            ):
                with pytest.raises(ValueError, match='not found'):
                    await Memories.apply_memory_operations(user.id, [op])
            with pytest.raises(ValueError):
                await Memories.apply_memory_operations(
                    user.id, [{'action': 'add', 'content': 'x', 'visibility': 'agent_only'}]
                )
            # Re-adding the private text from Chat makes a shared copy instead of revealing the private one.
            results = await Memories.apply_memory_operations(
                user.id, [{'action': 'add', 'content': 'planning a surprise', 'type': 'context'}]
            )
            assert results[0]['status'] == 'created'
            assert dana_memory.visibility_of(results[0]['memory']) == 'shared'
            # Shared memories stay editable from Chat.
            updated = await Memories.update_memory_by_id_and_user_id(shared.id, user.id, 'likes green tea')
            assert updated.content == 'likes green tea'

        with dana_memory.using(OWNER):
            assert (await Memories.get_memory_by_id(private.id)).content == 'planning a surprise'
        with dana_memory.using(AGENT):
            results = await Memories.apply_memory_operations(
                user.id, [{'action': 'replace', 'id': shared.id, 'content': 'likes tea', 'visibility': 'agent_only'}]
            )
            assert dana_memory.visibility_of(results[0]['memory']) == 'agent_only'
            assert await Memories.delete_memory_by_id_and_user_id(private.id, user.id) is True

    run(go())


def test_tools_follow_the_scope(vectors):
    from open_webui.tools import builtin

    async def go():
        user = await new_user()
        from open_webui.models.users import Users

        user_dict = (await Users.get_user_by_id(user.id)).model_dump()
        _, private, _ = await seed(user.id)

        with dana_memory.using(CHAT):
            listed = json.loads(await builtin.list_memories(__request__=fake_request(), __user__=user_dict))
            assert 'planning a surprise' not in {m['content'] for m in listed}
            found = json.loads(
                await builtin.search_memories(query='surprise', __request__=fake_request(), __user__=user_dict)
            )
            assert found == []
            refused = json.loads(await builtin.update_memory([{'action': 'remove', 'id': private.id}], __request__=fake_request(), __user__=user_dict))
            assert 'error' in refused  # the agent's private memory is invisible to Chat
            refused = json.loads(
                await builtin.update_memory([{'action': 'add', 'content': 'secret', 'visibility': 'agent_only'}], __request__=fake_request(), __user__=user_dict)
            )
            assert 'error' in refused

        with dana_memory.using(AGENT):
            listed = json.loads(await builtin.list_memories(__request__=fake_request(), __user__=user_dict))
            assert 'planning a surprise' in {m['content'] for m in listed}
            added = json.loads(
                await builtin.update_memory([{'action': 'add', 'content': 'keep quiet', 'visibility': 'agent_only'}], __request__=fake_request(), __user__=user_dict)
            )
            assert added[0]['status'] == 'created'
            plain = json.loads(await builtin.update_memory([{'action': 'add', 'content': 'likes rain'}], __request__=fake_request(), __user__=user_dict))

        with dana_memory.using(OWNER):
            assert dana_memory.visibility_of(await Memories.get_memory_by_id(added[0]['memory']['id'])) == 'agent_only'
            assert dana_memory.visibility_of(await Memories.get_memory_by_id(plain[0]['memory']['id'])) == 'shared'

    run(go())


def test_recall_in_chat_leaves_out_agent_only_memories(vectors, monkeypatch):
    from open_webui.utils import memory as memory_utils

    async def go():
        user = await new_user()
        user_model = types.SimpleNamespace(id=user.id, role='user')
        shared, private, legacy = await seed(user.id)
        for memory in (shared, private, legacy):
            vectors.items[memory.id] = {
                'id': memory.id,
                'text': memory.content,
                'metadata': {'type': memory.type, 'path': None},
            }

        async def get_many(*keys):
            return {}

        monkeypatch.setattr(memory_utils.Config, 'get_many', get_many)
        messages = [{'role': 'user', 'content': 'what am I planning? surprise?'}]

        with dana_memory.using(CHAT):
            text = await memory_utils.recall_memories(fake_request(), messages, user_model)
            from open_webui.routers.memories import QueryMemoryForm, query_memory

            hits = await query_memory(fake_request(), QueryMemoryForm(content='surprise', k=5), user_model)
        assert 'likes tea' in text and 'planning a surprise' not in text
        assert private.id not in hits.ids[0] and shared.id in hits.ids[0]

        with dana_memory.using(AGENT):
            text = await memory_utils.recall_memories(fake_request(), messages, user_model)
        assert 'planning a surprise' in text

    run(go())


def test_reindex_under_chat_keeps_agent_only_vectors(vectors):
    from open_webui.routers.memories import reindex_memory_vectors_for_user

    async def go():
        user = await new_user()
        _, private, _ = await seed(user.id)
        with dana_memory.using(CHAT):
            count = await reindex_memory_vectors_for_user(fake_request(), user.id)
        assert count == 3 and private.id in vectors.items

    run(go())


def test_bind_settles_the_scope_and_honours_the_memory_switch(monkeypatch):
    from open_webui.utils import dana_agent, dana_context, dana_delegation

    async def dana_model(app, request, user):
        return {'id': 'dana'}

    monkeypatch.setattr(dana_delegation, '_dana_model', dana_model)

    async def go():
        user = await new_user()
        # The agent's own conversation; an ordinary chat of the same person.
        chat_id = await dana_agent.ensure_primary(fake_request().app, None, user)
        plain = await Chats.insert_new_chat(str(uuid.uuid4()), user.id, ChatForm(chat={'title': 't', 'history': {'messages': {}}}))

        async def bound(metadata, form_data=None):
            # Each call runs in its own task, like a request does.
            async def inner():
                metadata.setdefault('user_id', user.id)
                await dana_context.bind(metadata, form_data)
                return dana_memory.current(), dana_memory.current()

            return await asyncio.create_task(inner())

        assert await bound({'model_id': 'dana', 'chat_id': chat_id}) == (AGENT, AGENT)
        # The 'dana' engine alone is not enough: in an ordinary chat, or with no chat, it is refused.
        for metadata in ({'model_id': 'dana', 'chat_id': plain.id}, {'model_id': 'dana'}):
            with pytest.raises(HTTPException) as e:
                await bound(metadata)
            assert e.value.status_code == 403
        assert await bound({'model': {'id': 'gemini'}, 'chat_id': chat_id}) == (CHAT, CHAT)
        assert await bound({}) == (CHAT, CHAT)
        assert dana_memory.current() == OWNER  # nothing leaked into this context

        assert await dana_memory.set_memory_off(chat_id, user.id, True) is True
        other = await new_user()
        assert await dana_memory.set_memory_off(chat_id, other.id, True) is None
        metadata = {'model_id': 'dana', 'chat_id': chat_id, 'features': {'memory': True, 'web_search': True}}
        form_data = {'features': {'memory': True}}
        assert (await bound(metadata, form_data))[0] == OFF
        assert metadata['features'] == {'memory': False, 'web_search': True}
        assert form_data['features'] == {'memory': False}

        assert await dana_memory.set_memory_off(chat_id, user.id, False) is False
        assert (await bound({'model_id': 'dana', 'chat_id': chat_id}))[0] == AGENT
        # Someone else naming my conversation is not my agent.
        async def as_other():
            await dana_context.bind({'user_id': other.id, 'model_id': 'dana', 'chat_id': chat_id})

        with pytest.raises(HTTPException):
            await asyncio.create_task(as_other())

        # Sequential binds in one task (a scheduler loop) always replace the previous scope.
        await dana_context.bind({'user_id': user.id, 'model_id': 'dana', 'chat_id': chat_id})
        await dana_context.bind({'user_id': user.id, 'model_id': 'gemini'})
        assert dana_memory.current() == CHAT
        dana_memory._scope.set(OWNER)

    run(go())


def test_routes_list_create_change_visibility_and_switch_memory(vectors):
    from open_webui.routers import dana as dana_router

    async def go():
        user = await new_user()
        other = await new_user()
        _, private, _ = await seed(user.id)

        all_rows = await dana_router.list_memories('all', user)
        assert {row['visibility'] for row in all_rows} == {'shared', 'agent_only'}
        only = await dana_router.list_memories('agent_only', user)
        assert [row['id'] for row in only] == [private.id]

        made = await dana_router.create_memory(
            fake_request(), dana_router.MemoryCreateForm(content='new one', visibility='agent_only'), user
        )
        assert made['visibility'] == 'agent_only' and made['id'] in vectors.items

        changed = await dana_router.set_memory_visibility(
            private.id, dana_router.MemoryVisibilityForm(visibility='shared'), user
        )
        assert changed['visibility'] == 'shared'
        with pytest.raises(Exception) as missing:
            await dana_router.set_memory_visibility(private.id, dana_router.MemoryVisibilityForm(visibility='shared'), other)
        assert getattr(missing.value, 'status_code', None) == 404

        chat = await Chats.insert_new_chat(str(uuid.uuid4()), user.id, ChatForm(chat={'title': 't', 'history': {'messages': {}}}))
        assert (await dana_router.get_chat_memory(chat.id, user))['off'] is False
        assert (await dana_router.set_chat_memory(chat.id, dana_router.ChatMemoryForm(off=True), user))['off'] is True
        assert (await dana_router.get_chat_memory(chat.id, user))['off'] is True
        with pytest.raises(Exception) as missing:
            await dana_router.set_chat_memory(chat.id, dana_router.ChatMemoryForm(off=True), other)
        assert getattr(missing.value, 'status_code', None) == 404
        with pytest.raises(Exception):
            await dana_router.get_chat_memory(chat.id, other)

    run(go())
