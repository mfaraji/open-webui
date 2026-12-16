"""Builds the compact model instructions for Generative UI from the catalog and admin settings."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from open_webui.genui.catalog import get_catalog
from open_webui.genui.settings import GenUISettings

_CATEGORY_TITLES = {'layout': 'Layout', 'data': 'Data', 'content': 'Content', 'input': 'Input'}

EXAMPLE = {
    'v': 1,
    'title': 'Berlin today',
    'state': {'view': 0},
    'actions': {'week': {'type': 'prompt', 'text': 'Show the 7-day forecast for Berlin'}},
    'root': {
        'type': 'card',
        'title': 'Berlin',
        'subtitle': 'Partly cloudy · updated 14:00',
        'icon': 'cloud-sun',
        'children': [
            {
                'type': 'grid',
                'cols': {'base': 2, 'md': 3},
                'children': [
                    {'type': 'metric', 'label': 'Now', 'value': 18, 'unit': '°C', 'delta': '+3 vs yesterday', 'trend': 'up'},
                    {'type': 'metric', 'label': 'Wind', 'value': 12, 'unit': 'km/h'},
                    {'type': 'metric', 'label': 'Rain', 'value': 20, 'format': 'percent'},
                ],
            },
            {
                'type': 'chart',
                'kind': 'line',
                'title': 'Hourly temperature (forecast)',
                'labels': ['09', '12', '15', '18'],
                'series': [{'name': '°C', 'data': [12, 17, 19, 15]}],
            },
            {'type': 'button', 'label': '7-day forecast', 'on': {'click': 'week'}},
        ],
    },
}


# Enums explained once in the instructions instead of on every component.
_SHARED_ENUMS = {'gap', 'align', 'justify'}


def _prop_sig(name: str, prop: dict) -> str:
    sig = name
    kind = prop['type']
    if kind == 'enum' and len(prop.get('values', [])) <= 6 and name not in _SHARED_ENUMS:
        sig += ':' + '|'.join(prop['values'])
    elif kind == 'list' and prop.get('fields'):
        sig += '[{' + ','.join(_prop_sig(k, v) for k, v in prop['fields'].items()) + '}]'
    elif kind == 'events':
        sig = 'on:{' + '|'.join(prop.get('values', [])) + ':action}'
    elif kind == 'key':
        sig += ':stateKey'
    if prop.get('required'):
        sig += '*'
    return sig


def component_lines(settings: GenUISettings) -> list[str]:
    catalog = get_catalog()
    allowed = settings.components
    lines: list[str] = []
    for category, title in _CATEGORY_TITLES.items():
        items = []
        for name, definition in catalog['components'].items():
            if definition['category'] != category or (allowed is not None and name not in allowed):
                continue
            if name == 'form' and not settings.actions.forms:
                continue
            props = ','.join(_prop_sig(k, v) for k, v in definition['props'].items())
            kids = ',children' if definition['children'] else ''
            items.append(f'{name}({props}{kids})')
        if items:
            lines.append(f'{title}: ' + ' '.join(items))
    return lines


def tools_enabled(settings: GenUISettings) -> bool:
    return settings.actions.tools and settings.actions.prompt != 'off'


def action_lines(settings: GenUISettings) -> list[str]:
    catalog = get_catalog()
    enabled = {
        'prompt': settings.actions.prompt != 'off',
        'tool': tools_enabled(settings),
        'link': settings.actions.link != 'off',
        'copy': settings.actions.copy_,
    }
    sends = settings.actions.prompt == 'fill_or_send'
    descriptions = {
        'prompt': 'a follow-up question/request put in the composer'
        + ('; send:true sends it after the user confirms' if sends else ' for the user to send'),
        'tool': 'ask to run a tool available in this chat (refresh, more detail); becomes a chat message, so the '
        "user's tool permissions apply",
    }
    lines = []
    for name, definition in catalog['actions'].items():
        if not enabled.get(name, True):
            continue
        props = {k: v for k, v in definition['props'].items() if k != 'confirm' and not (k == 'send' and not sends)}
        desc = descriptions.get(name) or definition['desc'].split(';')[0]
        lines.append(f'- {name}({",".join(_prop_sig(k, v) for k, v in props.items())}): {desc}')
    return lines


def _settings_key(settings: GenUISettings) -> str:
    return hashlib.sha256(json.dumps(settings.dump(), sort_keys=True, default=str).encode()).hexdigest()


def build_instructions(settings: GenUISettings) -> str:
    return _build_cached(_settings_key(settings), settings.model_dump_json(by_alias=True))


@lru_cache(maxsize=16)
def _build_cached(_key: str, settings_json: str) -> str:
    settings = GenUISettings.model_validate_json(settings_json)
    catalog = get_catalog()
    limits = settings.effective_limits()
    allowed = set(settings.components or catalog['components'])
    tones = '|'.join(catalog['tones'])
    formats = '|'.join(catalog['formats'])
    icons = ' '.join(catalog['icons'])

    if settings.mode == 'on_request':
        when = (
            'Use it ONLY when the user explicitly asks for a visual, chart, table, dashboard or interactive view; '
            'otherwise answer in normal Markdown.'
        )
    else:
        when = (
            'The answer stays written Markdown; add a view only where it beats prose. Choose unprompted.'
        )

    # Presentation guidance only names components the admin left enabled.
    def has(*names):
        return any(name in allowed for name in names)

    fits = [
        ('chart', 'numbers over time or across categories: a chart (line/area for time, bar for categories; pie '
         'only for parts of a whole) with headline metrics; a table alone hides the trend'),
        ('progress', 'progress toward a target, budget or limit: progress bars or a gauge'),
        ('metric', 'a few headline numbers: metrics in a grid, inside a card that summarises one subject'),
        ('table', 'records compared across attributes (sortable; search:true for long lists)'),
        ('timeline', 'agendas, schedules, plans and step sequences (calendar for dates across a month)'),
        ('form', 'several inputs the user must provide at once'),
        ('slider', 'what-if exploration and calculators: inputs bound to state plus $expr results'),
        ('diagram', 'architectures, flows and relationships (mermaid)'),
    ]
    fit_lines = [f'  - {text}' for name, text in fits if has(name) and (name != 'form' or settings.actions.forms)]

    parts = [
        '## Interactive UI (genui)',
        'You can add an interactive view to an answer with a fenced code block of language `genui` containing ONE '
        'JSON object; the chat renders it as native, themed UI. ' + when,
        'When to use a view:',
        '- Write the answer as usual; explanation and caveats stay text. Greetings, conversation, one fact, short '
        'answers, opinions, advice, code and text-only requests get no view.',
        '- Add a compact view next to that text when part of the answer has 3+ comparable values, items or steps '
        '(forecast, prices, stats, schedule, comparison, plan, multi-field tool results): it replaces the bullets or '
        'table you would write for that part, not the whole answer. Typical fits:',
        *fit_lines,
        '- Every component must carry information: no decorative icons, badges, cards or placeholder sections; '
        'never repeat values across prose, metrics and a table.',
        'Data fidelity:',
        '- Use only data from tool results, the conversation or well-established facts. Never invent, estimate or '
        'pad values, dates or rows to complete a chart or table: show what exists and say what is missing.',
        '- Tool results may be plain text or JSON; extract values faithfully with their units. For JSON results, '
        'bind large data with $tool instead of copying it.',
        '- Preserve sources, timestamps ("as of", "updated") and uncertainty (forecast, estimate, ranges), e.g. in a '
        'card subtitle, caption or text node.',
        'Interactions:',
        '- Local and instant (no new message): tabs/segmented + when to switch views, sortable/searchable tables, '
        'inputs and sliders bound to state with {"$expr":"..."} results for calculations and unit conversion.',
        '- $expr: numbers, state or data keys, + - * / % ^, comparisons, && || !, c ? a : b, and min max abs round(x,digits) '
        'floor ceil sqrt pow exp log log10 clamp sum avg count at(list,i) range(start,stop,step). Operations on lists '
        'apply per item: round(p*(1+r/100)^range(0,n+1)) is a series. Allowed in text, number, boolean, labels and '
        'data props and as when:{"$expr":...}. No strings: give options numeric values (0/1, 15/30) when a formula '
        'depends on the choice, e.g. unit==1 ? c*9/5+32 : c.',
    ]
    if tools_enabled(settings):
        parts += [
            '- Server-backed: a tool action asks to run a tool you were given in this conversation, by its exact name '
            '(refresh data, more detail); never name a tool you do not have, use a prompt action instead. Both only '
            'prepare a chat message for the user; never claim they ran.',
            '- A user message ending in [tool: name {json args}] came from such a button: call that tool with those '
            'arguments if you have it (otherwise say it is unavailable), then answer.',
        ]
    elif settings.actions.prompt != 'off':
        parts.append(
            '- Server-backed: a prompt action prepares a follow-up message (e.g. "Refresh the data"); never claim it ran.'
        )
    parts += [
        'Briefings (news, "what is happening", round-ups of several current developments):',
        '- Add "brief" to the envelope: {"updated":str,"items":[{"headline":str,"why":str,"source":url}]}, at most 5 '
        'items, most important first. The chat shows the title, updated time and items first and folds the rest of '
        'the answer (view and text) under a details control.',
        '- title names the topic in the reply language (e.g. "Iran and the Middle East at a glance"); updated is when '
        'the sources say the news is current. headline: a few words; why: one sentence on why it matters.',
        '- source (items and metrics): the exact URL of the search result or fetched page that reports that claim, '
        'copied from tool results; omit it when no single result does. Never a homepage, a guessed URL or a '
        'publisher name.',
        '- Start the reply with the block, no introduction. After it give each detail once (a table or prose, not '
        'both) without restating the brief, and add no buttons that only expand this answer.',
        '- Keep qualifiers with values: metric value is text, e.g. "below $85", "about 0", "کمتر از ۸۵" with unit '
        '"دلار"; never shorten a qualified figure to a bare number.',
        'Format:',
        f'- Envelope: {{"v":1,"title":str,"brief"?,"state":{{key:value}},"data":{{...}},"actions":{{name:action}},"root":node}}. '
        'Valid compact JSON only (no indentation, comments or trailing commas). Usually one block per answer.',
        '- Node: {"type":..., props..., "children":[nodes]}. Any node may add id, '
        'when:{"$state":key,"eq"|"neq"|"in"|"not":...}, a11y:{label,description}, hide:narrow|wide, span. '
        f'Limits: ≤{limits["maxNodes"]} nodes, depth ≤{limits["maxDepth"]}, ≤{limits["maxRows"]} rows, '
        f'≤{limits["maxPoints"]} chart points.',
        f'- tone: {tones}. format: {formats}. gap: none|xs|sm|md|lg. align/justify: start|center|end'
        f'|stretch|baseline|between|around. icon: {icons}.',
        '- Text props accept {{key}} templates from state. Data props also accept {"$state":key}, '
        '{"$data":"/pointer"} into "data", {"$tool":"<tool name>","path":"/pointer"} into a JSON tool result from '
        'THIS response, or {"$expr":...}. Inputs store values in state via bind:key.',
        'Components (* = required):',
        *component_lines(settings),
    ]
    actions = action_lines(settings)
    if actions:
        parts += [
            'Actions: declare in "actions", reference via on:{event:name}. Add confirm:"question" for sensitive or '
            'irreversible steps. Only offer actions that make sense for this answer.',
            *actions,
        ]
    else:
        parts.append('Interactive actions are disabled; do not declare "actions".')
    if settings.app_servers:
        parts.append(
            'Tools from these MCP servers already display their own app UI; do not build a genui view for their '
            'results: ' + ', '.join(settings.app_servers) + '.'
        )
    example = json.loads(json.dumps(EXAMPLE))
    if settings.actions.prompt == 'off':
        example.pop('actions')
        example['root']['children'] = [c for c in example['root']['children'] if c['type'] != 'button']
    parts += [
        '- Accessibility: alt text for images, a title for charts, a label for meaningful icons.',
        'Example:',
        '```genui\n' + json.dumps(example, ensure_ascii=False, separators=(',', ':')) + '\n```',
    ]
    return '\n'.join(parts)


if __name__ == '__main__':  # python -m open_webui.genui.prompt  → print the default instructions
    print(build_instructions(GenUISettings()))
