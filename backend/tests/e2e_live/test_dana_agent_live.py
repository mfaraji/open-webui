"""End-to-end tests of the personal agent against a real, running server and a real model.

Nothing here is mocked: the tests talk to the HTTP API the app uses, the agent answers with the configured
model and calls its real tools, the scheduler runs the workflow, and the result is delivered.

Never point this at production: it signs up the first user of an empty instance as admin, creates users,
and changes default permissions. Run it against a throwaway instance (see docs/dana/e2e-live.md):

    DANA_LIVE_URL=http://127.0.0.1:8091 \
    DANA_LIVE_BOOTSTRAP=1 \
    DANA_LIVE_PRESET=/path/to/dana_model.json \
    DANA_LIVE_PROMPT=/path/to/dana_system_prompt.md \
    python -m pytest -q backend/tests/e2e_live

Without DANA_LIVE_URL every test is skipped.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

BASE = os.environ.get('DANA_LIVE_URL', '').rstrip('/')
pytestmark = pytest.mark.skipif(not BASE, reason='DANA_LIVE_URL is not set: no live server to test')

REPLY_TIMEOUT = int(os.environ.get('DANA_LIVE_REPLY_TIMEOUT', '240'))
RUN_TIMEOUT = int(os.environ.get('DANA_LIVE_RUN_TIMEOUT', '300'))


class Client:
    def __init__(self, token: str | None = None):
        self.token = token
        self.session = requests.Session()

    def call(self, method: str, path: str, body=None, headers=None, expect=None):
        all_headers = {'Content-Type': 'application/json'}
        if self.token:
            all_headers['Authorization'] = f'Bearer {self.token}'
        all_headers.update(headers or {})
        response = self.session.request(method, BASE + path, data=None if body is None else json.dumps(body), headers=all_headers, timeout=120)
        try:
            data = response.json()
        except ValueError:
            data = response.text
        if expect is not None:
            assert response.status_code == expect, (method, path, response.status_code, data)
        return response.status_code, data

    def get(self, path, **kw):
        return self.call('GET', path, **kw)

    def post(self, path, body=None, **kw):
        return self.call('POST', path, body if body is not None else {}, **kw)

    def put(self, path, body=None, **kw):
        return self.call('PUT', path, body if body is not None else {}, **kw)

    def delete(self, path, **kw):
        return self.call('DELETE', path, **kw)

    # Talking to the agent the way the app does: save the turn in the chat, then ask for the reply.

    def say(self, chat_id: str, text: str, model: str = 'dana', session: str | None = None):
        _, chat = self.get(f'/api/v1/chats/{chat_id}', expect=200)
        body = chat['chat']
        history = body.get('history') or {'messages': {}, 'currentId': None}
        parent = history.get('currentId')
        user_id, reply_id, now = str(uuid.uuid4()), str(uuid.uuid4()), int(time.time())
        history['messages'][user_id] = {
            'id': user_id, 'parentId': parent, 'childrenIds': [reply_id], 'role': 'user', 'content': text,
            'timestamp': now, 'models': [model],
        }
        if parent:
            history['messages'][parent].setdefault('childrenIds', []).append(user_id)
        history['messages'][reply_id] = {
            'id': reply_id, 'parentId': user_id, 'childrenIds': [], 'role': 'assistant', 'content': '',
            'model': model, 'timestamp': now,
        }
        history['currentId'] = reply_id
        chain, cursor = [], user_id
        while cursor:
            chain.append(history['messages'][cursor])
            cursor = history['messages'][cursor].get('parentId')
        chain.reverse()
        body['history'] = history
        body['messages'] = [history['messages'][m['id']] for m in chain] + [history['messages'][reply_id]]
        self.post(f'/api/v1/chats/{chat_id}', {'chat': body}, expect=200)
        payload = {
            'model': model,
            'messages': [{'role': m['role'], 'content': m['content']} for m in chain],
            'stream': True,
            'chat_id': chat_id,
            'id': reply_id,
            'parent_id': user_id,
            'session_id': session or f'live-{uuid.uuid4()}',
            'features': {'memory': True},
        }
        return self.post('/api/chat/completions', payload), reply_id

    def reply(self, chat_id: str, reply_id: str, timeout: int = REPLY_TIMEOUT) -> dict:
        deadline = time.time() + timeout
        message = {}
        while time.time() < deadline:
            time.sleep(4)
            _, chat = self.get(f'/api/v1/chats/{chat_id}', expect=200)
            message = chat['chat']['history']['messages'].get(reply_id) or {}
            if message.get('done') or message.get('error'):
                return message
        raise AssertionError(f'No reply within {timeout}s: {message}')

    def ask(self, chat_id: str, text: str) -> dict:
        (status, data), reply_id = self.say(chat_id, text)
        assert status == 200, (status, data)
        message = self.reply(chat_id, reply_id)
        assert not message.get('error'), message.get('error')
        return message

    def workflows(self, status='all'):
        return self.get(f'/api/v1/dana/workflows?status={status}', expect=200)[1]


def tool_calls(message: dict) -> list[str]:
    return [item.get('name') for item in message.get('output') or [] if item.get('type') == 'function_call']


def text_of(message: dict) -> str:
    return message.get('content') or ''


def wait_for(predicate, timeout: int, every: float = 3):
    deadline = time.time() + timeout
    value = None
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(every)
    raise AssertionError(f'Condition not met within {timeout}s (last: {value})')


# Setup: an admin, the agent preset, two people


def _bootstrap_admin() -> Client:
    admin = Client()
    email, password = f'admin-{uuid.uuid4().hex[:8]}@live.test', uuid.uuid4().hex
    status, data = admin.post('/api/v1/auths/signup', {'name': 'Live Admin', 'email': email, 'password': password})
    assert status == 200 and data.get('role') == 'admin', (
        'Bootstrap needs an empty instance (the first sign-up becomes admin)',
        status,
        data,
    )
    admin.token = data['token']
    return admin


def _ensure_preset(admin: Client) -> None:
    status, existing = admin.get('/api/v1/models/model?id=dana')
    preset_path = os.environ.get('DANA_LIVE_PRESET')
    if status == 200 and existing:
        return
    assert preset_path, 'The instance has no dana model; set DANA_LIVE_PRESET to a model JSON to create it'
    preset = json.load(open(preset_path))
    prompt_path = os.environ.get('DANA_LIVE_PROMPT')
    params = dict(preset.get('params') or {})
    if prompt_path:
        params['system'] = open(prompt_path).read()
    # The preset's base model may not exist on this instance: use DANA_LIVE_BASE_MODEL, else any chat model.
    _, models = admin.get('/api/models', expect=200)
    available = [m['id'] for m in models['data'] if m['id'] != 'dana']
    base = os.environ.get('DANA_LIVE_BASE_MODEL') or (
        preset['base_model_id'] if preset['base_model_id'] in available else available[0]
    )
    form = {
        'id': 'dana',
        'base_model_id': base,
        'name': preset.get('name') or 'Dana',
        'meta': {k: v for k, v in (preset.get('meta') or {}).items() if k != 'profile_image_url'},
        'params': params,
        'access_grants': [{'principal_type': 'user', 'principal_id': '*', 'permission': 'read'}],
        'is_active': True,
    }
    admin.post('/api/v1/models/create', form, expect=200)


def _register_base_models(admin: Client, base: str) -> None:
    """On a fresh instance connection models are admin-only until registered: open the agent's base model
    and one other (for the model-switch test) to every user, as an admin does on a real deployment."""
    _, models = admin.get('/api/models', expect=200)
    available = [m['id'] for m in models['data'] if m['id'] != 'dana' and not m.get('pipe') and m.get('owned_by') != 'arena']
    others = [m for m in available if m != base and not any(word in m for word in ('embed', 'whisper', 'tts', 'image'))]
    for model_id in [base] + others[:1]:
        status, existing = admin.get(f'/api/v1/models/model?id={model_id}')
        if status == 200 and existing:
            continue
        admin.post('/api/v1/models/create', {
            'id': model_id, 'base_model_id': None, 'name': model_id, 'meta': {}, 'params': {},
            'access_grants': [{'principal_type': 'user', 'principal_id': '*', 'permission': 'read'}], 'is_active': True,
        }, expect=200)


def _allow_features(admin: Client) -> None:
    _, permissions = admin.get('/api/v1/users/default/permissions', expect=200)
    permissions.setdefault('features', {}).update({'automations': True, 'memories': True})
    admin.post('/api/v1/users/default/permissions', permissions, expect=200)


@pytest.fixture(scope='session')
def admin() -> Client:
    if os.environ.get('DANA_LIVE_BOOTSTRAP') == '1':
        client = _bootstrap_admin()
    else:
        token = os.environ.get('DANA_LIVE_ADMIN_TOKEN')
        assert token, 'Set DANA_LIVE_BOOTSTRAP=1 (empty instance) or DANA_LIVE_ADMIN_TOKEN'
        client = Client(token)
    _ensure_preset(client)
    _, preset = client.get('/api/v1/models/model?id=dana', expect=200)
    _register_base_models(client, preset['base_model_id'])
    _allow_features(client)
    return client


def _person(admin: Client, name: str, timezone: str) -> Client:
    email, password = f'{name.lower()}-{uuid.uuid4().hex[:8]}@live.test', uuid.uuid4().hex
    admin.post('/api/v1/auths/add', {'name': name, 'email': email, 'password': password, 'role': 'user'}, expect=200)
    client = Client()
    _, data = client.post('/api/v1/auths/signin', {'email': email, 'password': password}, expect=200)
    client.token = data['token']
    client.id = data['id']
    client.post('/api/v1/auths/update/timezone', {'timezone': timezone}, expect=200)
    return client


@pytest.fixture(scope='session')
def people(admin):
    sara = _person(admin, 'Sara', 'Asia/Tehran')
    omid = _person(admin, 'Omid', 'Europe/Berlin')
    yield sara, omid
    for person in (sara, omid):
        admin.delete(f'/api/v1/users/{person.id}')


@pytest.fixture(scope='session')
def primary(people):
    sara, omid = people
    _, a = sara.post('/api/v1/dana/agent/primary', expect=200)
    _, b = omid.post('/api/v1/dana/agent/primary', expect=200)
    return a['chat_id'], b['chat_id']


@pytest.fixture(scope='session')
def state():
    return {}


# The scenario, in order: each step builds on the one before.


def _engine_answered(data) -> bool:
    """A task route answering 200 is only acceptable when the engine did not run (it used the task model, or
    the feature is off and nothing was generated)."""
    text = json.dumps(data) if not isinstance(data, str) else data
    return 'dana' in text and 'choices' in text


def test_01_the_agent_engine_is_not_a_chat_model(people, state):
    sara, _ = people
    _, models = sara.get('/api/models', expect=200)
    dana = next((m for m in models['data'] if m['id'] == 'dana'), None)
    assert dana is not None and dana['info']['meta']['hidden'] is True
    _, workspace = sara.get('/api/v1/models/list', expect=200)
    assert 'dana' not in {item['id'] for item in workspace['items']}
    # Naming it in a regular chat, a new chat or no chat at all is refused.
    _, chat = sara.post('/api/v1/chats/new', {'chat': {'title': 'regular', 'models': ['dana'], 'history': {'messages': {}, 'currentId': None}}}, expect=200)
    (status, _), _ = sara.say(chat['id'], 'Hello')
    assert status == 403
    state['regular_chat'] = chat['id']
    status, _ = sara.post('/api/chat/completions', {'model': 'dana', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': False})
    assert status == 403
    # Client-supplied metadata claiming an internal task opens nothing, on any route that can run a model.
    forged = {'task': 'title_generation'}
    hi = [{'role': 'user', 'content': 'hi'}]
    for path, body in (
        ('/api/chat/completions', {'model': 'dana', 'messages': hi, 'stream': False, 'metadata': forged}),
        ('/api/chat/completions', {'model': 'dana', 'messages': hi, 'stream': True, 'chat_id': chat['id'], 'id': str(uuid.uuid4()),
                                   'session_id': f'live-{uuid.uuid4()}', 'metadata': forged}),
        ('/openai/chat/completions', {'model': 'dana', 'messages': hi, 'stream': False, 'metadata': forged}),
        ('/api/v1/tasks/title/completions', {'model': 'dana', 'messages': hi, 'chat_id': chat['id']}),
        ('/api/v1/tasks/queries/completions', {'model': 'dana', 'messages': hi, 'type': 'web_search', 'chat_id': chat['id']}),
        ('/api/v1/tasks/emoji/completions', {'model': 'dana', 'prompt': 'hi'}),
    ):
        status, data = sara.post(path, body)
        print('BYPASS', path, status, str(data)[:160])
        assert status != 200 or not _engine_answered(data), (path, status, data)



def test_02_a_recurring_request_becomes_one_workflow(people, primary, state):
    sara, _ = people
    message = sara.ask(
        primary[0],
        'Every day at 7:30 in the morning, send me one short motivational quote. You do not need any tools for it.',
    )
    assert 'create_workflow' in tool_calls(message), tool_calls(message)
    workflows = sara.workflows()
    assert len(workflows) == 1, workflows
    workflow = workflows[0]
    assert workflow['schedule']['type'] == 'daily' and workflow['schedule']['at'] == '07:30', workflow['schedule']
    assert workflow['next_run_local'].endswith('07:30+03:30'), workflow['next_run_local']  # Tehran time
    assert workflow['deliver'] == 'conversation'
    assert '7:30' in text_of(message) or '۷:۳۰' in text_of(message) or '07:30' in text_of(message), text_of(message)
    state['workflow'] = workflow['id']


def test_03_a_one_off_question_makes_no_workflow(people, primary, state):
    sara, _ = people
    message = sara.ask(primary[0], 'What is a good name for a grey cat? Just one suggestion.')
    assert not {'create_workflow', 'update_workflow'} & set(tool_calls(message)), tool_calls(message)
    # A plain question gets a short, plain answer: no code blocks, no generated UI, no artifacts.
    reply = text_of(message)
    assert reply and len(reply) < 700 and '```' not in reply and '<' not in reply, reply
    assert [w['id'] for w in sara.workflows()] == [state['workflow']]


def test_03b_an_explicit_artifact_request_gets_a_usable_artifact(people, primary):
    sara, _ = people
    message = sara.ask(
        primary[0],
        'Build me a small tip calculator I can use right here: bill amount, tip percent, and the total.',
    )
    reply = text_of(message)
    # A self-contained HTML artifact (rendered by the chat's artifact view), not a generated-UI block.
    assert '```html' in reply, reply[:500]
    block = reply.split('```html', 1)[1].split('```', 1)[0]
    assert '<input' in block and ('<script' in block or 'oninput' in block or 'addEventListener' in block), block[:500]
    assert '```genui' not in reply
    # Around the artifact the reply stays short.
    outside = reply.replace('```html' + block + '```', '')
    assert len(outside.strip()) < 400, outside


def test_04_changing_it_in_conversation_keeps_the_same_workflow(people, primary, state):
    sara, _ = people
    message = sara.ask(primary[0], 'Please move my daily quote to 9 in the evening instead.')
    assert 'update_workflow' in tool_calls(message), tool_calls(message)
    workflows = sara.workflows()
    assert [w['id'] for w in workflows] == [state['workflow']], workflows
    assert workflows[0]['schedule']['at'] == '21:00', workflows[0]['schedule']


def test_05_running_it_delivers_one_result_card(people, primary, state):
    sara, _ = people
    message = sara.ask(primary[0], 'Run my daily quote workflow right now, please.')
    assert 'run_workflow_now' in tool_calls(message), tool_calls(message)

    def finished():
        runs = sara.get(f'/api/v1/dana/workflows/{state["workflow"]}/runs', expect=200)[1]
        return runs if runs and (runs[0].get('delivery') or {}).get('card_status') not in (None, 'pending') else None

    runs = wait_for(finished, RUN_TIMEOUT, every=5)
    run = runs[0]
    assert run['status'] == 'success', run
    assert run['delivery']['card_status'] == 'posted' and run['delivery']['push_status'] in ('no_device', 'sent')
    _, chat = sara.get(f'/api/v1/chats/{primary[0]}', expect=200)
    cards = [
        m for m in chat['chat']['history']['messages'].values()
        if ((m.get('meta') or {}).get('dana') or {}).get('workflow_result', {}).get('run_id') == run['id']
    ]
    assert len(cards) == 1 and cards[0]['meta']['dana']['workflow_result']['automation_id'] == state['workflow']
    state['run'] = run['id']


def test_06_it_never_runs_twice_at_once(people, state):
    sara, _ = people
    path = f'/api/v1/dana/workflows/{state["workflow"]}/run'
    key = {'Idempotency-Key': str(uuid.uuid4())}
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: sara.post(path, headers=key, expect=200)[1], range(4)))
    assert sum(1 for r in results if r['run_started']) == 1, results
    # A second tap without the same key while it runs is told it is already running.
    _, again = sara.post(path, headers={'Idempotency-Key': str(uuid.uuid4())}, expect=200)
    assert again['run_started'] is False and again.get('already_running'), again

    def settled():
        runs = sara.get(f'/api/v1/dana/workflows/{state["workflow"]}/runs', expect=200)[1]
        workflow = next(w for w in sara.workflows() if w['id'] == state['workflow'])
        return runs if not workflow['running'] and len(runs) >= 2 else None

    wait_for(settled, RUN_TIMEOUT, every=5)


def test_07_the_agent_explains_what_happened(people, primary, state):
    sara, _ = people
    message = sara.ask(primary[0], 'Did my daily quote workflow run today? Tell me briefly how it went.')
    assert 'get_workflow_history' in tool_calls(message), tool_calls(message)
    _, history = sara.get(f'/api/v1/dana/workflows/{state["workflow"]}/history', expect=200)
    assert len(history['runs']) >= 2 and history['runs'][0]['trigger'] == 'manual'


def test_08_another_account_cannot_see_or_touch_it(people, primary, state):
    sara, omid = people
    workflow = state['workflow']
    assert omid.workflows() == []
    for method, path in (
        ('GET', f'/api/v1/dana/workflows/{workflow}/history'),
        ('GET', f'/api/v1/dana/workflows/{workflow}/runs'),
        ('POST', f'/api/v1/dana/workflows/{workflow}/run'),
        ('POST', f'/api/v1/dana/workflows/{workflow}/pause'),
        ('GET', f'/api/v1/automations/{workflow}'),
    ):
        status, _ = omid.call(method, path, {} if method == 'POST' else None)
        assert status in (401, 403, 404), (method, path, status)
    # Not even through the generic automation routes of its owner.
    assert sara.get(f'/api/v1/automations/{workflow}')[0] == 404
    # Omid's agent has no idea about it.
    message = omid.ask(primary[1], 'List my workflows, if I have any.')
    assert workflow not in json.dumps(message.get('output') or [])
    # Omid cannot talk to Sara's agent by naming her conversation.
    status, _ = omid.post('/api/chat/completions', {
        'model': 'dana', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True,
        'chat_id': primary[0], 'id': str(uuid.uuid4()), 'session_id': f'live-{uuid.uuid4()}',
    })
    assert status in (401, 403, 404), status
    # Nor pose as one of her workflow runs: not in a chat that does not exist, nor in one of her regular chats.
    for chat_id, refused in ((str(uuid.uuid4()), (403, 404)), (state['regular_chat'], (403,))):
        status, _ = sara.post('/api/chat/completions', {
            'model': 'dana', 'messages': [{'role': 'user', 'content': 'list memories'}], 'stream': True,
            'chat_id': chat_id, 'id': str(uuid.uuid4()), 'session_id': f'automation:{workflow}',
        })
        assert status in refused, (chat_id, status)


def test_09_changing_the_underlying_model_keeps_everything(people, primary, state):
    sara, _ = people
    _, agent = sara.get('/api/v1/dana/agent', expect=200)
    # Only models the agent may use (as the settings page offers them), other than the one it runs on now.
    other = next((m['id'] for m in agent.get('models') or [] if m['id'] != agent.get('effective_base_model_id')), None)
    if other is None:
        pytest.skip('Only one chat model is available on this instance')
    sara.put('/api/v1/dana/agent', {'base_model_id': other}, expect=200)
    try:
        assert [w['id'] for w in sara.workflows()] == [state['workflow']]
        message = sara.ask(primary[0], 'Which workflows do I have? One line.')
        assert 'find_workflows' in tool_calls(message) or 'quote' in text_of(message).lower()
    finally:
        sara.put('/api/v1/dana/agent', {'base_model_id': agent.get('base_model_id')})


def test_10_stopping_it_in_conversation(people, primary, state):
    sara, _ = people
    message = sara.ask(primary[0], 'I no longer want the daily quote. Please stop it.')
    assert 'stop_workflow' in tool_calls(message), tool_calls(message)
    workflow = next(w for w in sara.workflows() if w['id'] == state['workflow'])
    assert workflow['status'] == 'ended' and workflow['next_run_at'] is None


# Channels: optional conversations with the same agent, for ongoing topics.


def _messages(person: Client, chat_id: str) -> list[dict]:
    _, chat = person.get(f'/api/v1/chats/{chat_id}', expect=200)
    return list(chat['chat']['history']['messages'].values())


def test_11_asking_for_a_fitness_channel_creates_it(people, primary, state):
    sara, _ = people
    message = sara.ask(primary[0], 'Please create a channel called Fitness for my workouts.')
    assert 'create_channel' in tool_calls(message), tool_calls(message)
    channels = sara.get('/api/v1/dana/channels', expect=200)[1]
    assert [c['name'] for c in channels] == ['Fitness'], channels
    fitness = channels[0]
    # Its conversation exists right away, on the agent, empty, and named after the channel.
    _, chat = sara.get(f'/api/v1/chats/{fitness["chat_id"]}', expect=200)
    assert chat['title'] == 'Fitness' and chat['chat']['models'] == ['dana']
    assert chat['chat']['history']['messages'] == {}
    # It is not in Chat's list.
    _, listed = sara.get('/api/v1/chats/', expect=200)
    assert fitness['chat_id'] not in {c['id'] for c in listed}
    # The main conversation cannot be deleted or archived, and neither can a channel through the chat routes.
    for chat_id in (primary[0], fitness['chat_id']):
        assert sara.delete(f'/api/v1/chats/{chat_id}')[0] == 400
        assert sara.post(f'/api/v1/chats/{chat_id}/archive')[0] == 400
    state['fitness'] = fitness


def test_12_channels_keep_their_own_history_and_share_memory(people, primary, state):
    sara, _ = people
    fitness = state['fitness']
    sara.ask(fitness['chat_id'], 'Please remember this about me: my favourite exercise is rowing.')
    message = sara.ask(primary[0], 'What is my favourite exercise? Answer in one word.')
    assert 'rowing' in text_of(message).lower(), text_of(message)
    # The conversation itself stayed in the channel.
    main_text = ' '.join(m.get('content') or '' for m in _messages(sara, primary[0]) if m['role'] == 'user')
    assert 'favourite exercise is rowing' not in main_text
    channel_text = ' '.join(m.get('content') or '' for m in _messages(sara, fitness['chat_id']) if m['role'] == 'user')
    assert 'favourite exercise is rowing' in channel_text and 'motivational quote' not in channel_text


def test_13_a_recurring_task_asked_in_fitness_reports_there(people, primary, state):
    sara, _ = people
    fitness = state['fitness']
    message = sara.ask(
        fitness['chat_id'], 'Every Saturday at 9:00 send me one short stretching tip. You do not need any tools for it.'
    )
    assert 'create_workflow' in tool_calls(message), tool_calls(message)
    made = [w for w in sara.workflows() if (w.get('channel') or {}).get('id') == fitness['id']]
    assert len(made) == 1, sara.workflows()
    workflow = made[0]
    assert workflow['schedule']['type'] == 'weekly' and workflow['status'] == 'active'
    state['fitness_workflow'] = workflow['id']
    _, started = sara.post(f'/api/v1/dana/workflows/{workflow["id"]}/run', headers={'Idempotency-Key': str(uuid.uuid4())}, expect=200)
    assert started['run_started'], started

    def delivered():
        runs = sara.get(f'/api/v1/dana/workflows/{workflow["id"]}/runs', expect=200)[1]
        return runs if runs and (runs[0].get('delivery') or {}).get('card_status') not in (None, 'pending') else None

    run = wait_for(delivered, RUN_TIMEOUT, every=5)[0]
    assert run['status'] == 'success' and run['delivery']['card_status'] == 'posted', run
    is_card = lambda m: ((m.get('meta') or {}).get('dana') or {}).get('workflow_result', {}).get('run_id') == run['id']
    assert sum(1 for m in _messages(sara, fitness['chat_id']) if is_card(m)) == 1
    assert not any(is_card(m) for m in _messages(sara, primary[0]))


def test_14_renaming_keeps_history_and_work(people, state):
    sara, _ = people
    fitness = state['fitness']
    before = {m['id'] for m in _messages(sara, fitness['chat_id'])}
    _, renamed = sara.call('PATCH', f'/api/v1/dana/channels/{fitness["id"]}', {'name': 'Training'}, expect=200)
    assert renamed['name'] == 'Training' and renamed['chat_id'] == fitness['chat_id'] and renamed['ongoing_work'] == 1
    assert {m['id'] for m in _messages(sara, fitness['chat_id'])} == before
    workflow = next(w for w in sara.workflows() if w['id'] == state['fitness_workflow'])
    assert workflow['channel']['name'] == 'Training'


def test_15_another_account_cannot_reach_the_channel(people, primary, state):
    sara, omid = people
    fitness = state['fitness']
    assert omid.get('/api/v1/dana/channels', expect=200)[1] == []
    assert omid.get(f'/api/v1/chats/{fitness["chat_id"]}')[0] in (401, 403, 404)
    for method, body in (('PATCH', {'name': 'Mine'}), ('DELETE', None)):
        assert omid.call(method, f'/api/v1/dana/channels/{fitness["id"]}', body)[0] == 404
    status, _ = omid.post('/api/chat/completions', {
        'model': 'dana', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True,
        'chat_id': fitness['chat_id'], 'id': str(uuid.uuid4()), 'session_id': f'live-{uuid.uuid4()}',
    })
    assert status in (401, 403, 404), status
    assert omid.delete(f'/api/v1/chats/{fitness["chat_id"]}')[0] in (401, 403, 404)
    assert sara.get('/api/v1/dana/channels', expect=200)[1][0]['name'] == 'Training'


def test_16_deleting_a_channel_needs_approval_and_keeps_its_work(people, primary, state):
    sara, _ = people
    fitness = state['fitness']
    message = sara.ask(primary[0], 'Please delete my Training channel.')
    assert 'propose_actions' in tool_calls(message), tool_calls(message)
    # Nothing is deleted until the card is approved.
    assert [c['name'] for c in sara.get('/api/v1/dana/channels', expect=200)[1]] == ['Training']
    proposals = sara.get('/api/v1/dana/proposals?status=pending', expect=200)[1]
    proposal = next(p for p in proposals if p['items'][0]['kind'] == 'channel_delete')
    _, applied = sara.post(f'/api/v1/dana/proposals/{proposal["id"]}/apply', {}, expect=200)
    assert applied['status'] == 'applied', applied
    assert sara.get('/api/v1/dana/channels', expect=200)[1] == []
    assert sara.get(f'/api/v1/chats/{fitness["chat_id"]}')[0] in (401, 404)
    workflow = next(w for w in sara.workflows() if w['id'] == state['fitness_workflow'])
    assert workflow['channel'] is None and workflow['status'] == 'active'
    notes = [m for m in _messages(sara, primary[0]) if ((m.get('meta') or {}).get('dana') or {}).get('channel_deleted')]
    assert len(notes) == 1
    sara.post(f'/api/v1/dana/workflows/{state["fitness_workflow"]}/stop', expect=200)


# Chat and the agent are two experiences: neither lists the other's conversations, enforced by the server.


def test_17_chat_and_the_agent_never_show_each_others_conversations(people, primary, state):
    sara, omid = people
    _, made = sara.post('/api/v1/dana/channels', {'name': 'Reading'}, expect=200)
    runs = sara.get(f'/api/v1/dana/workflows/{state["workflow"]}/runs', expect=200)[1]
    agent = {primary[0], made['chat_id']} | {r['chat_id'] for r in runs if r.get('chat_id')}
    regular = state['regular_chat']
    try:
        # Chat's history, pins, archive, search and the app-wide search: only Chat's conversations.
        listings = {
            'list': sara.get('/api/v1/chats/?page=1', expect=200)[1],
            'list all': sara.get('/api/v1/chats/?page=1&include_pinned=true&include_folders=true&status=all', expect=200)[1],
            'pinned': sara.get('/api/v1/chats/pinned', expect=200)[1],
            'archived': sara.get('/api/v1/chats/archived', expect=200)[1],
            'search': sara.get('/api/v1/chats/search?text=', expect=200)[1],
        }
        for name, rows in listings.items():
            assert not agent & {r['id'] for r in rows}, (name, rows)
        assert regular in {r['id'] for r in listings['list']}
        found = sara.get('/api/v1/search?q=&kind=chat', expect=200)[1]['items']
        assert not agent & {item['id'].removeprefix('chat:') for item in found}, found
        # Nothing can bring one into Chat: pin, folder, clone.
        _, folder = sara.post('/api/v1/folders/', {'name': 'Kitchen'}, expect=200)
        for chat_id in (primary[0], made['chat_id']):
            assert sara.post(f'/api/v1/chats/{chat_id}/pin')[0] == 400
            assert sara.post(f'/api/v1/chats/{chat_id}/folder', {'folder_id': folder['id']})[0] == 400
            assert sara.post(f'/api/v1/chats/{chat_id}/clone', {})[0] == 400
        sara.delete(f'/api/v1/folders/{folder["id"]}')
        # The server tells the app which experience a link opens in; nobody else learns anything.
        for chat_id in agent:
            assert sara.get(f'/api/v1/dana/chats/{chat_id}/experience', expect=200)[1] == {'experience': 'agent'}
            assert omid.get(f'/api/v1/dana/chats/{chat_id}/experience', expect=200)[1] == {'experience': 'chat'}
        assert sara.get(f'/api/v1/dana/chats/{regular}/experience', expect=200)[1] == {'experience': 'chat'}
        # The agent's side: its channels only, and no general conversation history.
        channels = sara.get('/api/v1/dana/channels', expect=200)[1]
        assert {c['chat_id'] for c in channels} == {made['chat_id']}
        # (Unknown paths get the app's HTML page, not data.)
        status, body = sara.get('/api/v1/dana/agent/chats')
        assert status in (404, 405) or not isinstance(body, (list, dict)), (status, body)
    finally:
        sara.delete(f'/api/v1/dana/channels/{made["id"]}')


# Browsing: the agent opens and navigates real websites through the sandbox's browser (browser tools only).
# Needs DANA_LIVE_BROWSER_URL and DANA_LIVE_BROWSER_KEY: an Open Terminal sandbox in public-web mode.

BROWSER_TOOLS = {'browser_tabs', 'browser_snapshot', 'browser_screenshot', 'browser_action'}
SHELL_TOOLS = {'run_command', 'write_file', 'read_file', 'list_files', 'desktop_action', 'replace_file_content'}


def test_18_the_agent_opens_and_navigates_a_website(admin, people):
    url, key = os.environ.get('DANA_LIVE_BROWSER_URL'), os.environ.get('DANA_LIVE_BROWSER_KEY')
    if not url or not key:
        pytest.skip('No sandbox for the browser (DANA_LIVE_BROWSER_URL, DANA_LIVE_BROWSER_KEY)')
    machine = {
        'id': 'sandbox', 'name': 'Sandbox', 'enabled': True, 'url': url, 'path': '/openapi.json',
        'auth_type': 'bearer', 'key': key, 'config': {'access_grants': []},
    }
    admin.post('/api/v1/configs/machines', {'MACHINE_CONNECTIONS': [machine]}, expect=200)
    _, chat = admin.post('/api/v1/dana/agent/primary', expect=200)
    message = admin.ask(
        chat['chat_id'],
        'Open https://en.wikipedia.org/wiki/Tehran in your browser, then follow the link to the article about '
        'Iran from that page, and tell me the title of the page you end up on.',
    )
    calls = tool_calls(message)
    assert 'browser_action' in calls, calls
    assert not SHELL_TOOLS & set(calls), calls  # the sandbox's shell and files are never the agent's
    assert 'Iran' in text_of(message), text_of(message)[:500]

    # Someone the sandbox is not shared with gets no browser at all.
    sara, _ = people
    _, theirs = sara.post('/api/v1/dana/agent/primary', expect=200)
    other = sara.ask(theirs['chat_id'], 'Open https://en.wikipedia.org/wiki/Tehran in a browser and tell me its title.')
    assert not (BROWSER_TOOLS | SHELL_TOOLS) & set(tool_calls(other)), tool_calls(other)
