"""Read public ChatGPT share links (``https://chatgpt.com/share/<uuid>``).

The generic web loader gets an empty bot-shell from chatgpt.com because it does not look
like a browser. With a browser User-Agent the share page is server-rendered and embeds the
whole conversation as React Router "turbo-stream" data, so no headless browser is needed.

Everything above ``load_chatgpt_share`` is standard-library only so it can be unit tested
without the Open WebUI runtime.
"""

import json
import re
import urllib.parse
from typing import Any

ALLOWED_HOSTS = ('chatgpt.com', 'chat.openai.com')
CANONICAL_URL = 'https://chatgpt.com/share/{}'

_UUID = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
_SHARE_PATH = re.compile(rf'^/share/(?:e/)?({_UUID})/?$', re.IGNORECASE)

MAX_URL_LENGTH = 2048
MAX_HTML_BYTES = 15 * 1024 * 1024
MAX_STREAM_VALUES = 2_000_000
REQUEST_TIMEOUT = 20

BROWSER_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'identity',
}

IMAGE_PLACEHOLDER = '[image not included]'


class ChatGPTShareError(Exception):
    """A failure whose message is safe and useful to show to the user."""


# --------------------------------------------------------------------------- URL handling


def parse_share_id(raw: str) -> str | None:
    """Return the lower-case share id if ``raw`` is a ChatGPT share link, else ``None``.

    This is deliberately strict. The caller rebuilds the URL from the id, so nothing the
    user typed other than the id is ever requested.
    """
    if not isinstance(raw, str):
        return None
    raw = raw.strip()
    if not raw or len(raw) > MAX_URL_LENGTH:
        return None
    if re.search(r'[\s\x00-\x1f\x7f\\@]', raw):
        return None
    try:
        parts = urllib.parse.urlsplit(raw)
        hostname = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != 'https' or hostname is None or hostname.lower() not in ALLOWED_HOSTS:
        return None
    if parts.username is not None or parts.password is not None or port is not None:
        return None
    match = _SHARE_PATH.match(parts.path)
    return match.group(1).lower() if match else None


def is_chatgpt_share_url(raw: str) -> bool:
    return parse_share_id(raw) is not None


# --------------------------------------------------------------------- turbo-stream decode

_CONSTANTS = {-1: None, -2: float('nan'), -3: float('-inf'), -4: -0.0, -5: None, -6: float('inf'), -7: None}


def decode_turbo_stream(values: list) -> Any:
    """Decode a turbo-stream v2 flat array into plain Python values.

    ``values[0]`` is the root. Objects are ``{"_<keyIndex>": valueIndex}``, arrays are lists
    of indices, negative numbers are constants and arrays starting with a string are typed
    values (dates, promises, ...), which are reduced to their raw payload.
    """
    if not isinstance(values, list) or not values:
        raise ChatGPTShareError('unreadable_format')
    if len(values) > MAX_STREAM_VALUES:
        raise ChatGPTShareError('unreadable_format')

    memo: dict[int, Any] = {}
    active: set[int] = set()

    def resolve(index: Any) -> Any:
        if isinstance(index, bool) or not isinstance(index, int):
            return None
        if index < 0:
            return _CONSTANTS.get(index)
        if index >= len(values):
            return None
        if index in memo:
            return memo[index]
        if index in active:  # cyclic reference; never produced by ChatGPT, but never loop
            return None
        active.add(index)
        try:
            value = values[index]
            if isinstance(value, dict):
                result = {}
                for key_ref, value_ref in value.items():
                    if not (isinstance(key_ref, str) and key_ref.startswith('_')):
                        continue
                    try:
                        key = resolve(int(key_ref[1:]))
                    except ValueError:
                        continue
                    if isinstance(key, str):
                        result[key] = resolve(value_ref)
            elif isinstance(value, list):
                if value and isinstance(value[0], str):
                    result = value[1] if len(value) > 1 else None
                else:
                    result = [resolve(item) for item in value]
            else:
                result = value
        finally:
            active.discard(index)
        memo[index] = result
        return result

    return resolve(0)


_ENQUEUE = re.compile(r'streamController\.enqueue\(("(?:[^"\\]|\\.)*")\)', re.DOTALL)
_BLOCK_MARKERS = ('challenge-platform', 'cf-chl', 'Just a moment', 'cf_chl_opt')


def _find_server_response(node: Any, depth: int = 0) -> dict | None:
    if depth > 6 or not isinstance(node, dict):
        return None
    response = node.get('serverResponse')
    if isinstance(response, dict):
        return response
    for child in node.values():
        found = _find_server_response(child, depth + 1)
        if found is not None:
            return found
    return None


def extract_conversation(html: str) -> dict:
    """Pull the conversation (ChatGPT export shape) out of a share page."""
    chunks = _ENQUEUE.findall(html)
    if not chunks:
        if any(marker in html for marker in _BLOCK_MARKERS):
            raise ChatGPTShareError('blocked')
        raise ChatGPTShareError('unreadable_format')

    for chunk in chunks:
        try:
            inner = json.loads(chunk)
            values = json.loads(inner) if isinstance(inner, str) else inner
            decoded = decode_turbo_stream(values)
        except (ValueError, ChatGPTShareError):
            continue
        response = _find_server_response((decoded or {}).get('loaderData') if isinstance(decoded, dict) else None)
        if response is None:
            continue
        if response.get('type') == 'error':
            raise ChatGPTShareError('not_found')
        data = response.get('data')
        if isinstance(data, dict) and (data.get('mapping') or data.get('linear_conversation')):
            return data
    raise ChatGPTShareError('unreadable_format')


# ------------------------------------------------------------------- conversation cleanup

_CITATION_SPAN = re.compile('.*?', re.DOTALL)
_PRIVATE_USE = re.compile('[-]')


def _message_text(message: dict, stats: dict) -> str:
    content = message.get('content') or {}
    parts = content.get('parts')
    if not isinstance(parts, list):
        text = content.get('text')
        parts = [text] if isinstance(text, str) else []

    pieces = []
    for part in parts:
        if isinstance(part, str):
            pieces.append(part)
        elif isinstance(part, dict) and part.get('content_type') == 'image_asset_pointer':
            stats['images'] += 1
            pieces.append(IMAGE_PLACEHOLDER)
        elif isinstance(part, dict) and isinstance(part.get('text'), str):
            pieces.append(part['text'])
    text = '\n'.join(piece for piece in pieces if piece)

    references = (message.get('metadata') or {}).get('content_references')
    if isinstance(references, list):
        for reference in references:
            if not isinstance(reference, dict):
                continue
            matched = reference.get('matched_text')
            if isinstance(matched, str) and matched:
                alt = reference.get('alt')
                text = text.replace(matched, alt if isinstance(alt, str) else '')

    text = _CITATION_SPAN.sub('', text)
    text = _PRIVATE_USE.sub('', text)
    return text.strip()


def _ordered_nodes(data: dict) -> list[dict]:
    mapping = data.get('mapping') or {}
    nodes: list[dict] = []

    current = data.get('current_node')
    seen: set[str] = set()
    while isinstance(current, str) and current in mapping and current not in seen:
        seen.add(current)
        node = mapping[current]
        nodes.append(node)
        current = node.get('parent')
    if nodes:
        nodes.reverse()
        return nodes

    linear = data.get('linear_conversation')
    if isinstance(linear, list) and linear:
        return [item for item in linear if isinstance(item, dict)]
    return [node for node in mapping.values() if isinstance(node, dict)]


def visible_messages(data: dict) -> tuple[str, list[tuple[str, str]], dict]:
    """Return ``(title, [(role, text), ...], stats)`` with only what the user saw."""
    stats = {'images': 0, 'skipped': 0}
    messages: list[tuple[str, str]] = []

    for node in _ordered_nodes(data):
        message = node.get('message')
        if not isinstance(message, dict):
            continue
        role = (message.get('author') or {}).get('role')
        metadata = message.get('metadata') or {}
        content_type = (message.get('content') or {}).get('content_type')
        if (
            role not in ('user', 'assistant')
            or message.get('recipient') not in (None, 'all')
            or metadata.get('is_visually_hidden_from_conversation')
            or content_type not in ('text', 'multimodal_text')
        ):
            stats['skipped'] += 1
            continue
        text = _message_text(message, stats)
        if not text:
            stats['skipped'] += 1
            continue
        if messages and messages[-1][0] == 'assistant' and role == 'assistant':
            messages[-1] = ('assistant', messages[-1][1] + '\n\n' + text)
        else:
            messages.append((role, text))

    if not messages:
        raise ChatGPTShareError('unreadable_format')
    title = data.get('title') if isinstance(data.get('title'), str) and data['title'].strip() else 'ChatGPT'
    return title.strip(), messages, stats


def format_transcript(title: str, messages: list[tuple[str, str]], source: str, stats: dict) -> str:
    lines = [f'# {title}', '', f'Shared ChatGPT conversation: {source}', f'Messages: {len(messages)}']
    if stats.get('images'):
        lines.append(f'Images and attachments are not included ({stats["images"]}).')
    for role, text in messages:
        lines += ['', '## User' if role == 'user' else '## ChatGPT', '', text]
    return '\n'.join(lines).strip() + '\n'


def parse_share_html(html: str, source: str) -> tuple[str, str, dict]:
    """Share page HTML -> ``(title, transcript, stats)``."""
    title, messages, stats = visible_messages(extract_conversation(html))
    return title, format_transcript(title, messages, source, stats), stats


# ------------------------------------------------------------------------------ fetching

_MESSAGES = {
    'not_found': 'This ChatGPT shared conversation was not found. It may have been deleted or unshared.',
    'blocked': 'ChatGPT blocked the request for this link. Try again later, or paste the conversation text instead.',
    'unreadable_format': (
        'Could not read the conversation from this ChatGPT link. '
        'ChatGPT may have changed its page format; paste the conversation text instead.'
    ),
    'timeout': 'ChatGPT took too long to respond. Try again.',
    'upstream_error': 'ChatGPT returned an error for this link. Try again later.',
}


def user_message(error: ChatGPTShareError) -> str:
    return _MESSAGES.get(str(error), str(error))


def fetch_share_html(share_id: str, ssl_verification: bool = True) -> str:
    """GET the canonical share page through the connect-time SSRF guard."""
    import requests
    from open_webui.retrieval.web.utils import get_ssrf_safe_requests_session

    url = CANONICAL_URL.format(share_id)
    session = get_ssrf_safe_requests_session()
    session.verify = ssl_verification
    try:
        for _ in range(4):
            response = session.get(
                url, headers=BROWSER_HEADERS, stream=True, timeout=REQUEST_TIMEOUT, allow_redirects=False
            )
            if response.status_code in (301, 302, 303, 307, 308):
                target = urllib.parse.urljoin(url, response.headers.get('Location', ''))
                response.close()
                host = (urllib.parse.urlsplit(target).hostname or '').lower()
                if urllib.parse.urlsplit(target).scheme != 'https' or host not in ALLOWED_HOSTS:
                    raise ChatGPTShareError('upstream_error')
                url = target
                continue
            break
        else:
            raise ChatGPTShareError('upstream_error')

        try:
            if response.status_code == 404:
                raise ChatGPTShareError('not_found')
            if response.status_code in (403, 429, 503):
                raise ChatGPTShareError('blocked')
            if response.status_code >= 400:
                raise ChatGPTShareError('upstream_error')
            body = bytearray()
            for block in response.iter_content(chunk_size=65536):
                body.extend(block)
                if len(body) > MAX_HTML_BYTES:
                    raise ChatGPTShareError('unreadable_format')
            return bytes(body).decode(response.encoding or 'utf-8', errors='replace')
        finally:
            response.close()
    except requests.Timeout:
        raise ChatGPTShareError('timeout')
    except requests.RequestException:
        raise ChatGPTShareError('upstream_error')


def load_chatgpt_share(url: str, ssl_verification: bool = True):
    """Return ``(content, [Document])`` for a ChatGPT share link; raise ``ChatGPTShareError``."""
    from langchain_core.documents import Document

    share_id = parse_share_id(url)
    if share_id is None:
        raise ChatGPTShareError('That is not a ChatGPT share link.')
    source = CANONICAL_URL.format(share_id)
    try:
        title, transcript, _ = parse_share_html(fetch_share_html(share_id, ssl_verification), source)
    except ChatGPTShareError as error:
        raise ChatGPTShareError(user_message(error)) from None
    document = Document(page_content=transcript, metadata={'source': url.strip(), 'title': title})
    return transcript, [document]
