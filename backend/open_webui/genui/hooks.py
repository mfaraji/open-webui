"""Filter hooks for Generative UI, loaded by the managed 'generative_ui' filter function.

inlet:  appends the UI instructions to the system prompt and compacts earlier ```genui blocks
        in the replayed history to a short text projection (saves tokens every turn).
outlet: optional secondary "presentation model" (off by default): repairs invalid blocks, or
        adds a block for models listed as unable to produce UI themselves. One call at most.
"""

from __future__ import annotations

import asyncio
import logging
import re

from open_webui.genui.projection import project_spec
from open_webui.genui.prompt import build_instructions
from open_webui.genui.settings import GenUISettings, client_policy, get_settings
from open_webui.genui.validator import extract_blocks, validate_text

log = logging.getLogger(__name__)

COMPACT_PREFIX = '[Interactive view shown to the user'
MAX_COMPACT = 600
MAX_CONTEXT = 6000

ICON = 'data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSJjdXJyZW50Q29sb3IiIHN0cm9rZS13aWR0aD0iMS43NSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48cGF0aCBkPSJNNCA0aDd2N0g0ek0xMyA0aDd2N2gtN3pNNCAxM2g3djdINHpNMTMgMTNoN3Y3aC03eiIvPjwvc3ZnPg=='


# -- text helpers -------------------------------------------------------------------------------


def compact_text(text: str, settings: GenUISettings) -> str:
    """Replace every genui block in text with a one-line projection."""
    blocks = extract_blocks(text)
    if not blocks:
        return text
    policy = client_policy(settings)
    out, cursor = [], 0
    for start, end, body in blocks:
        out.append(text[cursor:start])
        spec, _ = validate_text(body, policy)
        if spec:
            summary = ' '.join(project_spec(spec, max_length=MAX_COMPACT * 2).split())
            if len(summary) > MAX_COMPACT:
                summary = summary[:MAX_COMPACT] + '…'
            out.append(f'{COMPACT_PREFIX}: {summary}]' if summary else f'{COMPACT_PREFIX}]')
        else:
            out.append('[Interactive view]')
        cursor = end
    out.append(text[cursor:])
    return ''.join(out)


def compact_messages(messages: list, settings: GenUISettings) -> list:
    """Compact genui blocks in assistant turns (all are history: the reply is not in the body yet)."""
    for message in messages:
        if not isinstance(message, dict) or message.get('role') != 'assistant':
            continue
        content = message.get('content')
        if isinstance(content, str):
            message['content'] = compact_text(content, settings)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get('type') == 'text' and isinstance(part.get('text'), str):
                    part['text'] = compact_text(part['text'], settings)
    return messages


def message_text(message: dict) -> str:
    output = message.get('output')
    if isinstance(output, list):
        texts = []
        for item in output:
            if isinstance(item, dict) and item.get('type') == 'message':
                text = ''.join(
                    str(p.get('text')) for p in item.get('content') or [] if isinstance(p, dict) and p.get('text') is not None
                )
                if text and not text.isspace():
                    texts.append(text)
        if texts:
            return '\n'.join(texts)
    content = message.get('content')
    return content if isinstance(content, str) else ''


def replace_in_message(message: dict, old: str, new: str) -> bool:
    """Replace a substring in an assistant message, updating `output` items and `content`.

    The frontend renders `output` when present, and outlet persistence compares both, so they
    must change together.
    """
    changed = False
    output = message.get('output')
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict) or item.get('type') != 'message':
                continue
            for part in item.get('content') or []:
                if isinstance(part, dict) and isinstance(part.get('text'), str) and old in part['text']:
                    part['text'] = part['text'].replace(old, new, 1)
                    changed = True
                    break
            if changed:
                break
    if isinstance(message.get('content'), str) and old in message['content']:
        message['content'] = message['content'].replace(old, new, 1)
        changed = True
    elif changed:
        message['content'] = message_text(message)
    return changed


def append_to_message(message: dict, addition: str) -> None:
    output = message.get('output')
    if isinstance(output, list) and output:
        output.append({'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': addition}]})
        message['content'] = message_text(message)
    else:
        message['content'] = f'{message.get("content") or ""}{addition}'


_FENCED_REPLY = re.compile(r'```genui[^\n]*\n([\s\S]*?)\n?```', re.IGNORECASE)


def block_from_reply(reply: str) -> str | None:
    """Extract one genui JSON body from a presentation-model reply (fenced or bare)."""
    if not isinstance(reply, str):
        return None
    reply = reply.strip()
    if not reply or reply.upper().startswith('NONE'):
        return None
    match = _FENCED_REPLY.search(reply)
    if match:
        return match.group(1).strip()
    if reply.startswith('```'):
        reply = reply.split('\n', 1)[-1].rsplit('```', 1)[0]
    return reply.strip() if reply.strip().startswith('{') else None


def _reply_text(response) -> str:
    if isinstance(response, dict):
        try:
            return response['choices'][0]['message']['content'] or ''
        except (KeyError, IndexError, TypeError):
            return ''
    body = getattr(response, 'body', None)
    if isinstance(body, (bytes, str)):
        import json

        try:
            return _reply_text(json.loads(body))
        except ValueError:
            return ''
    return ''


# -- filter -------------------------------------------------------------------------------------


class GenUIFilter:
    """Managed filter: shows as a composer toggle; default-on per model via defaultFilterIds."""

    toggle = True
    icon = ICON

    def __init__(self):
        self.toggle = True
        self.icon = ICON

    async def inlet(self, body: dict, __user__=None, __metadata__=None, __model__=None, __request__=None) -> dict:
        try:
            settings = await get_settings()
            if not settings.enabled:
                return body
            messages = body.get('messages')
            if not isinstance(messages, list):
                return body
            if settings.compact_history:
                compact_messages(messages, settings)
            model_id = (__model__ or {}).get('id') if isinstance(__model__, dict) else body.get('model')
            from open_webui.utils.dana_experience import genui_allowed  # dana-hook: no automatic UI in the agent

            if not genui_allowed(model_id, messages):  # dana-hook
                return body  # dana-hook
            presentation = settings.presentation
            if presentation.enabled and presentation.mode == 'delegate' and model_id in presentation.delegate_models:
                return body  # this model doesn't write UI itself; the outlet asks the presentation model
            from open_webui.utils.misc import add_or_update_system_message

            body['messages'] = add_or_update_system_message(build_instructions(settings), messages, append=True)
        except Exception:
            log.exception('Generative UI inlet failed')
        return body

    async def outlet(
        self, body: dict, __user__=None, __metadata__=None, __model__=None, __request__=None, __event_emitter__=None
    ) -> dict:
        try:
            settings = await get_settings()
            presentation = settings.presentation
            if not (settings.enabled and presentation.enabled and presentation.model_id and __request__ is not None):
                return body
            messages = body.get('messages') or []
            target_id = body.get('id')
            message = next(
                (m for m in reversed(messages) if m.get('role') == 'assistant' and (not target_id or m.get('id') == target_id)),
                None,
            )
            if not message:
                return body
            model_id = body.get('model') or ((__model__ or {}).get('id') if isinstance(__model__, dict) else None)
            from open_webui.utils.dana_experience import genui_allowed  # dana-hook

            if not genui_allowed(model_id, messages):  # dana-hook
                return body  # dana-hook
            if presentation.mode == 'repair':
                await self._repair(message, settings, __request__, __user__)
            elif model_id in presentation.delegate_models:
                question = next((m.get('content') for m in reversed(messages) if m.get('role') == 'user'), '')
                await self._delegate(message, question, settings, __request__, __user__)
        except Exception:
            log.exception('Generative UI outlet failed')
        return body

    async def _complete(self, settings: GenUISettings, request, user, system: str, prompt: str) -> str:
        from open_webui.models.users import Users
        from open_webui.utils.chat import generate_chat_completion

        user_model = await Users.get_user_by_id(user['id']) if isinstance(user, dict) and user.get('id') else None
        if user_model is None:
            return ''
        form_data = {
            'model': settings.presentation.model_id,
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
            'stream': False,
            'metadata': {'task': 'genui_presentation'},
        }
        response = await asyncio.wait_for(
            generate_chat_completion(request, form_data=form_data, user=user_model, bypass_filter=True),
            timeout=settings.presentation.timeout,
        )
        return _reply_text(response)

    async def _repair(self, message: dict, settings: GenUISettings, request, user) -> None:
        text = message_text(message)
        policy = client_policy(settings)
        for start, end, body in extract_blocks(text):
            spec, issues = validate_text(body, policy)
            if spec is not None:
                continue
            errors = '; '.join(f'{i["path"] or "block"}: {i["message"]}' for i in issues if i['severity'] == 'error')
            reply = await self._complete(
                settings,
                request,
                user,
                build_instructions(settings),
                'This ```genui block is invalid. Return ONLY the corrected block in a ```genui fence, keeping '
                f'the same content and data. Errors: {errors[:1000]}\n\n```genui\n{body[:MAX_CONTEXT]}\n```',
            )
            fixed = block_from_reply(reply)
            if fixed and validate_text(fixed, policy)[0] is not None:
                replace_in_message(message, text[start:end], f'```genui\n{fixed}\n```')
            return  # one presentation call per response at most

    async def _delegate(self, message: dict, question, settings: GenUISettings, request, user) -> None:
        text = message_text(message)
        if not text.strip() or extract_blocks(text):
            return
        if isinstance(question, list):
            question = ' '.join(p.get('text', '') for p in question if isinstance(p, dict))
        reply = await self._complete(
            settings,
            request,
            user,
            build_instructions(settings),
            'Another assistant wrote the answer below. If an interactive view would clearly help the user, reply '
            'with ONLY one ```genui block built from the facts in the answer (never add new facts). Otherwise '
            f'reply NONE.\n\nUser question:\n{str(question)[:2000]}\n\nAnswer:\n{text[:MAX_CONTEXT]}',
        )
        block = block_from_reply(reply)
        if block and validate_text(block, client_policy(settings))[0] is not None:
            append_to_message(message, f'\n\n```genui\n{block}\n```')

