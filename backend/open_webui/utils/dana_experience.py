"""The agent experience: what differs between the personal agent's conversations and regular Chat.

Regular Chat is unchanged. In the agent's conversations (calls on the 'dana' engine, which only run there,
see utils/dana_context.py):

- no automatic Generative UI: the interactive-view instructions are never added and the presentation
  model never rewrites a reply. Explicit artifacts stay: when the person asks for a document, report, chart,
  calculator or page, the agent writes it as an HTML/SVG/Markdown artifact in its reply. Approval, task and
  workflow cards are separate (tool results and message metadata) and are not affected;
- a response policy, applied by the server to every call on the engine whatever the underlying model and
  whatever the preset or personal prompt says, keeps replies short and plain unless asked otherwise;
- no follow-up suggestions or tags.
"""

from __future__ import annotations

from typing import Optional

DANA_MODEL_ID = 'dana'

# Marks the policy in the system message, so a call that is repeated (each step of a tool loop passes
# through generate_chat_completion again) carries it once.
POLICY_MARK = '[dana-response-policy]'

RESPONSE_POLICY = f"""{POLICY_MARK}
Response policy (set by the server; it applies whatever was said above):
- Answer in as few words as the request allows: usually one to three short sentences, or a short plain list
  when there are several items. Never pad, never restate the question, never add a closing offer of more help.
- Plain text. No headings, tables, bold labels, emoji, horizontal rules or decorative formatting.
- Never produce an interactive view, widget or generated UI block on your own.
- Exception: when the person explicitly asks for a document, report, chart, table, calculator, page or other
  artifact, produce it complete and usable (for a page, chart or calculator: one self-contained ```html code
  block), with at most one short sentence around it.
- Results of tools that show their own card (approvals, tasks, workflow results) are not repeated in full:
  say in one line what is waiting or what happened."""


def is_agent_model(model_id: Optional[str]) -> bool:
    return model_id == DANA_MODEL_ID


def genui_allowed(model_id: Optional[str], messages=None) -> bool:
    """Generative UI for this call: in Chat as configured; never in the agent's conversations."""
    return not is_agent_model(model_id)


def apply_response_policy(form_data: dict) -> None:
    """Append the response policy to the system message of a call on the engine (once per call). The
    model's own prompt is prepended to the same system message later, so the policy stays last."""
    messages = form_data.get('messages')
    if not isinstance(messages, list):
        return
    for message in messages:
        if message.get('role') == 'system' and POLICY_MARK in _text(message.get('content')):
            return
    from open_webui.utils.misc import add_or_update_system_message

    form_data['messages'] = add_or_update_system_message(RESPONSE_POLICY, messages, append=True)


def _text(content) -> str:
    if isinstance(content, list):
        return ' '.join(str(part.get('text', '')) for part in content if isinstance(part, dict))
    return str(content or '')


def agent_tasks(tasks: Optional[dict]) -> Optional[dict]:
    """Hook in chat_completion after the actor is bound: the agent's replies get no follow-up suggestions,
    no tags and no generated title (its conversations are named: the main one after the agent, a channel by
    the person, a hand-off after its request). Chat keeps whatever it asked for."""
    from open_webui.utils import dana_context

    if dana_context.actor() != dana_context.AGENT or not isinstance(tasks, dict):
        return tasks
    return {key: value for key, value in tasks.items() if key not in ('follow_up_generation', 'tags_generation', 'title_generation')}
