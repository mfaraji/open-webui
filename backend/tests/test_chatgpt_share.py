"""ChatGPT share-link reader: URL guard, turbo-stream decoding, and conversation cleanup."""

import importlib.util
import json
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / 'open_webui' / 'retrieval' / 'web' / 'chatgpt_share.py'
spec = importlib.util.spec_from_file_location('chatgpt_share', path)
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

UUID = '6b09d2f6-6254-83e8-933b-886650a0e6d3'
CANONICAL = f'https://chatgpt.com/share/{UUID}'


# ------------------------------------------------------------------ helpers (synthetic data)


def encode_turbo_stream(root):
    """Minimal encoder for the turbo-stream v2 flat-array format (inverse of the decoder)."""
    values = []

    def add(value):
        if value is None:
            return -5
        index = len(values)
        values.append(None)
        if isinstance(value, dict):
            entry = {}
            for key, item in value.items():
                key_index = add(key)
                entry[f'_{key_index}'] = add(item)
            values[index] = entry
        elif isinstance(value, list):
            values[index] = [add(item) for item in value]
        else:
            values[index] = value
        return index

    add(root)
    return values


def share_html(server_response):
    root = {
        'loaderData': {
            'root': {'x': 1},
            'routes/share.$shareId.($action)': {'sharedConversationId': UUID, 'serverResponse': server_response},
        },
        'actionData': None,
        'errors': None,
    }
    payload = json.dumps(json.dumps(encode_turbo_stream(root)))
    return f'<html><script>window.__reactRouterContext.streamController.enqueue({payload});</script></html>'


def node(node_id, parent, role, parts, *, recipient='all', content_type='text', metadata=None, children=()):
    message = {
        'id': node_id,
        'author': {'role': role},
        'recipient': recipient,
        'content': {'content_type': content_type, 'parts': parts},
        'metadata': metadata or {},
    }
    return {'id': node_id, 'parent': parent, 'children': list(children), 'message': message}


def conversation():
    cite = 'urlNewegg Canadaturn1search3'
    mapping = {
        'root': {'id': 'root', 'parent': None, 'children': ['sys'], 'message': None},
        'sys': node('sys', 'root', 'system', [''], metadata={'is_visually_hidden_from_conversation': True}),
        'u1': node('u1', 'sys', 'user', ['What GPU should I buy?']),
        'think': node('think', 'u1', 'assistant', [''], content_type='thoughts'),
        'call': node('call', 'think', 'assistant', ['{"q": 1}'], recipient='web.run', content_type='code'),
        'tool': node('tool', 'call', 'tool', ['results'], recipient='all'),
        'a1': node(
            'a1',
            'tool',
            'assistant',
            [f'Try the 5070 {cite} first.'],
            metadata={
                'content_references': [
                    {'matched_text': cite, 'alt': '([Newegg Canada](https://newegg.ca/x))', 'type': 'url'}
                ]
            },
        ),
        'a2': node('a2', 'a1', 'assistant', ['It is cheaper.']),
        'u2': node(
            'u2',
            'a2',
            'user',
            ['Look at this', {'content_type': 'image_asset_pointer', 'asset_pointer': 'file-service://x'}],
            content_type='multimodal_text',
        ),
        'a3': node('a3', 'u2', 'assistant', ['Final answer ']),
        # an abandoned branch that must not appear
        'alt': node('alt', 'u1', 'assistant', ['SHOULD NOT APPEAR']),
    }
    return {'title': 'GPU Deals', 'current_node': 'a3', 'mapping': mapping}


# ---------------------------------------------------------------------------------- URL guard


@pytest.mark.parametrize(
    'raw',
    [
        CANONICAL,
        f'  {CANONICAL}  ',
        CANONICAL.upper().replace('HTTPS', 'https').replace('CHATGPT.COM', 'chatgpt.com'),
        f'{CANONICAL}/',
        f'{CANONICAL}?utm=1#x',
        f'https://chat.openai.com/share/{UUID}',
        f'https://chatgpt.com/share/e/{UUID}',
    ],
)
def test_accepts_share_links(raw):
    assert cs.parse_share_id(raw) == UUID


@pytest.mark.parametrize(
    'raw',
    [
        '',
        None,
        f'http://chatgpt.com/share/{UUID}',
        f'https://chatgpt.com.evil.com/share/{UUID}',
        f'https://evil.com/chatgpt.com/share/{UUID}',
        f'https://user:pw@chatgpt.com/share/{UUID}',
        f'https://chatgpt.com@127.0.0.1/share/{UUID}',
        f'https://chatgpt.com:8443/share/{UUID}',
        f'https://127.0.0.1/share/{UUID}',
        f'https://[::1]/share/{UUID}',
        f'https://sub.chatgpt.com/share/{UUID}',
        'https://chatgpt.com/share/not-a-uuid',
        f'https://chatgpt.com/c/{UUID}',
        f'https://chatgpt.com/share/{UUID}/../../backend-api',
        f'https://chatgpt.com\\@evil.com/share/{UUID}',
        f'https://chatgpt.com/share/{UUID}\nHost: evil.com',
        f'javascript:alert(1)//chatgpt.com/share/{UUID}',
        'https://chatgpt.com/share/' + 'a' * 3000,
    ],
)
def test_rejects_everything_else(raw):
    assert cs.parse_share_id(raw) is None
    assert not cs.is_chatgpt_share_url(raw)


# ------------------------------------------------------------------------------------ decoder


def test_decoder_handles_constants_typed_values_and_shared_references():
    values = [
        {'_1': 2, '_3': -5, '_4': -7, '_5': 6, '_7': 8},
        'a',
        'text',
        'b',
        'c',
        'd',
        ['D', 1700000000000],
        'e',
        [2, 2],
    ]
    assert cs.decode_turbo_stream(values) == {
        'a': 'text',
        'b': None,
        'c': None,
        'd': 1700000000000,
        'e': ['text', 'text'],
    }


def test_decoder_survives_cycles_and_bad_references():
    cyclic = [{'_1': 0, '_2': 99}, 'self', 'missing']
    assert cs.decode_turbo_stream(cyclic) == {'self': None, 'missing': None}
    with pytest.raises(cs.ChatGPTShareError):
        cs.decode_turbo_stream([])


def test_encoder_decoder_round_trip():
    data = {'a': [1, 2, {'b': None}], 'c': 'x'}
    assert cs.decode_turbo_stream(encode_turbo_stream(data)) == data


# ---------------------------------------------------------------------------- conversation


def parse(server_response):
    return cs.parse_share_html(share_html(server_response), CANONICAL)


def test_keeps_only_what_the_user_saw():
    title, transcript, stats = parse({'type': 'data', 'data': conversation()})

    assert title == 'GPU Deals'
    assert [h for h in transcript.splitlines() if h.startswith('## ')] == ['## User', '## ChatGPT', '## User', '## ChatGPT']
    assert 'What GPU should I buy?' in transcript
    assert 'SHOULD NOT APPEAR' not in transcript  # other branch
    assert 'results' not in transcript and '{"q": 1}' not in transcript  # tool traffic
    assert stats['images'] == 1 and cs.IMAGE_PLACEHOLDER in transcript


def test_citations_become_links_and_private_use_characters_vanish():
    _, transcript, _ = parse({'type': 'data', 'data': conversation()})

    assert 'Try the 5070 ([Newegg Canada](https://newegg.ca/x)) first.' in transcript
    assert not any('' <= char <= '' for char in transcript)


def test_consecutive_assistant_segments_are_merged():
    _, transcript, _ = parse({'type': 'data', 'data': conversation()})

    assert 'first.\n\nIt is cheaper.' in transcript


def test_falls_back_to_linear_conversation_without_current_node():
    data = conversation()
    del data['current_node']
    data['linear_conversation'] = [data['mapping'][key] for key in ('u1', 'a3')]
    _, messages, _ = cs.visible_messages(data)

    assert [role for role, _ in messages] == ['user', 'assistant']


def test_missing_title_gets_a_default():
    data = conversation()
    data['title'] = None
    assert cs.visible_messages(data)[0] == 'ChatGPT'


def test_deleted_share_is_not_found():
    with pytest.raises(cs.ChatGPTShareError, match='not_found'):
        parse({'type': 'error', 'error': 'Conversation has been deleted.'})


def test_bot_challenge_is_blocked():
    html = '<html><title>Just a moment...</title><script src="/cdn-cgi/challenge-platform/x.js"></script></html>'
    with pytest.raises(cs.ChatGPTShareError, match='blocked'):
        cs.parse_share_html(html, CANONICAL)


def test_bot_shell_or_empty_conversation_is_unreadable():
    with pytest.raises(cs.ChatGPTShareError, match='unreadable_format'):
        cs.parse_share_html('<a href="x">Check out this chat</a>', CANONICAL)
    with pytest.raises(cs.ChatGPTShareError, match='unreadable_format'):
        parse({'type': 'data', 'data': {'title': 't', 'mapping': {'root': {'id': 'root', 'message': None}}}})


def test_user_messages_never_leak_internal_codes():
    for code in ('not_found', 'blocked', 'unreadable_format', 'timeout', 'upstream_error'):
        assert '_' not in cs.user_message(cs.ChatGPTShareError(code))
