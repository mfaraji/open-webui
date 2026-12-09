"""The agent experience: what differs between the personal agent's conversations and regular Chat.

Regular Chat is unchanged. In the agent's conversations (calls on the 'dana' engine, which only run there,
see utils/dana_context.py) replies are short and plain by default:

- no automatic Generative UI: the interactive-view instructions are added only when the person explicitly
  asks for a chart, table, dashboard, report, document or other visual or interactive result;
- no follow-up suggestions or tags (the agent's conversations are long-running, not a list of topics).

Explicit artifacts (HTML/SVG/code artifacts, charts from render_visualization, documents) are untouched:
they come from the person's request, not from decoration.
"""

from __future__ import annotations

import re
from typing import Optional

DANA_MODEL_ID = 'dana'

# Words that ask for a visual or interactive result, in English and Persian.
_EXPLICIT = re.compile(
    r'\b(chart|graph|plot|diagram|table|dashboard|visuali[sz]\w*|interactive|widget|ui|form|report|document|'
    r'artifact|slides?|spreadsheet|calculator|timeline|map)\b'
    r'|نمودار|جدول|داشبورد|گزارش|سند|فرم|تعاملی|اسلاید|نقشه|محاسبه‌گر|تایم‌لاین|بصری',
    re.IGNORECASE,
)


def is_agent_model(model_id: Optional[str]) -> bool:
    return model_id == DANA_MODEL_ID


def explicit_visual_request(text: Optional[str]) -> bool:
    return bool(text and _EXPLICIT.search(text))


def last_user_text(messages) -> str:
    for message in reversed(messages or []):
        if isinstance(message, dict) and message.get('role') == 'user':
            content = message.get('content')
            if isinstance(content, list):
                return ' '.join(str(part.get('text', '')) for part in content if isinstance(part, dict))
            return str(content or '')
    return ''


def genui_allowed(model_id: Optional[str], messages) -> bool:
    """Generative UI for this call: always in Chat; in the agent's conversations only when asked for."""
    return not is_agent_model(model_id) or explicit_visual_request(last_user_text(messages))


def agent_tasks(tasks: Optional[dict]) -> Optional[dict]:
    """Hook in chat_completion after the actor is bound: the agent's replies get no follow-up suggestions
    and no tags. Chat keeps whatever it asked for."""
    from open_webui.utils import dana_context

    if dana_context.actor() != dana_context.AGENT or not isinstance(tasks, dict):
        return tasks
    return {key: value for key, value in tasks.items() if key not in ('follow_up_generation', 'tags_generation')}
