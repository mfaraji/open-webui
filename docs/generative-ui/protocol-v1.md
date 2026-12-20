# Generative UI protocol v1

The contract between the model, the validators (`src/lib/genui/protocol/validate.ts` and
`backend/open_webui/genui/validator.py`) and the renderer. The machine-readable source of truth
is `backend/open_webui/genui/catalog_v1.json`; the component tables below are generated from it.

## Transport

- A fenced code block with the language `genui` (backticks or tildes, 3 or more) containing
  exactly **one JSON object**. JSON only: no comments and no trailing commas.
- Any number of blocks may be mixed with ordinary Markdown in one reply. The instructions ask
  for a short prose lead before the block.
- Blocks are recognised only at the top level of assistant Markdown. A `genui` fence inside a
  `markdown` component is stripped, and `code` with `lang: "genui"` is shown as JSON, so views
  never nest.

## Envelope

```json
{ "v": 1, "title": "…", "state": {}, "data": {}, "actions": {}, "root": { "type": "…" } }
```

| Key | Required | Meaning |
|---|---|---|
| `v` | yes | Protocol major version. Only `1` is supported; anything else shows the fallback card. |
| `title` | no | Accessible name of the view region (≤200 characters). |
| `brief` | no | Scan-first summary of a news or status briefing: `{"updated": text, "items": [{"headline"*: text, "why"*: text, "source": url}]}`, at most 5 items. Plain values only (no bindings). A host may show the title, `updated` and items above the answer and fold the view and the rest of the answer under a details control; a `source` is linked only when the URL appears in this response's tool results or citations. Hosts that ignore it lose nothing: the view renders as before. |
| `state` | no | Initial local state: keys match `^[A-Za-z_][A-Za-z0-9_]{0,39}$`; up to `maxStateKeys` keys. |
| `data` | no | Named datasets, read with `$data` JSON pointers so values are written once. |
| `actions` | no | Registered actions by name (up to `maxActions`). Components reference them through `on`. |
| `root` | yes\* | The root node. \*If `root` is missing and the envelope has a `type`, the envelope itself is used as the root. |

## Nodes

`{"type": "<component>", ...props, "children": [nodes]}`. Props are flat on the node. Any node
may also carry:

| Key | Type | Effect |
|---|---|---|
| `id` | `[A-Za-z0-9_-]{1,64}` | Stable identifier, rendered as DOM id `genui-<id>` |
| `when` | `{"$state": key, "eq"\|"neq": value, "in": [values], "not": true}` | Render the node only while the condition holds |
| `a11y` | `{"label", "description", "live": "off"\|"polite"}` | Group label, screen-reader description and live region |
| `hide` | `narrow` \| `wide` | Hide below or above a 30rem container width |
| `span` | 1–6 | Grid column span (capped at the current column count) |
| `children` | nodes | Only for components marked "Children: yes" |

Shared value sets:

- **tone:** neutral, muted, accent, info, success, warning, danger. Tones map to theme
  variables; the model never chooses colours.
- **format:** number, integer, percent, compact, currency (`unit` doubles as the ISO currency
  code), date, time, datetime, duration (seconds). Formatting uses `Intl`, so it is locale-aware;
  Persian locales get Persian digits.
- **icon:** one of 80 built-in names (`catalog_v1.json → icons`). Unknown names are dropped.
- **gap:** none, xs, sm, md, lg.

## Components

### Layout

| Component | Children | Props (* required) | Purpose |
|---|---|---|---|
| `card` | yes | `title`: text<br>`subtitle`: text<br>`icon`: icon<br>`tone`: tone | bordered container |
| `stack` | yes | `gap`: none \| xs \| sm \| md \| lg<br>`align`: start \| center \| end \| stretch | vertical layout |
| `row` | yes | `gap`: none \| xs \| sm \| md \| lg<br>`align`: start \| center \| end \| stretch \| baseline<br>`justify`: start \| center \| end \| between \| around<br>`wrap`: boolean | horizontal layout; wraps on narrow screens |
| `grid` | yes | `cols`: cols<br>`gap`: none \| xs \| sm \| md \| lg | responsive grid; cols is a number or {base,sm,md,lg} by container width |
| `tabs` | no | `tabs`*: list of {label*: text, icon: icon, children*: nodes}<br>`bind`: key | tabbed panels |
| `collapsible` | yes | `title`*: text<br>`open`: boolean | expandable section |
| `divider` | no | `label`: text | separator line |
| `carousel` | yes | `perView`: number | horizontally scrolling slides (each child is a slide) |

### Data visualization

| Component | Children | Props (* required) | Purpose |
|---|---|---|---|
| `chart` | no | `kind`*: line \| bar \| area \| pie \| doughnut \| scatter<br>`title`: text<br>`labels`: strings<br>`series`*: list of {name: text, data*: values, tone: tone}<br>`stacked`: boolean<br>`horizontal`: boolean<br>`unit`: text<br>`xLabel`: text<br>`yLabel`: text<br>`format`: format<br>`height`: sm \| md \| lg<br>`legend`: boolean | line/bar/area/pie/doughnut/scatter chart |
| `metric` | no | `label`*: text<br>`value`*: text<br>`unit`: text<br>`format`: format<br>`delta`: text<br>`trend`: up \| down \| flat<br>`sentiment`: positive \| negative \| neutral<br>`icon`: icon<br>`tone`: tone<br>`caption`: text<br>`source`: url | key number with label, unit and change; `source` links the figure to the tool result that reports it (shown only when that URL is in this response's research) |
| `progress` | no | `value`*: number<br>`max`: number<br>`label`: text<br>`tone`: tone<br>`showValue`: boolean<br>`format`: format | progress bar |
| `gauge` | no | `value`*: number<br>`min`: number<br>`max`: number<br>`label`: text<br>`unit`: text<br>`format`: format<br>`thresholds`: list of {value*: number, tone*: tone} | semicircle gauge |
| `table` | no | `columns`*: list of {label*: text, align: start \| center \| end, format: format, highlight: boolean}<br>`rows`*: rows<br>`caption`: text<br>`sortable`: boolean<br>`maxRows`: number | sortable table; good for comparisons (true/false cells show as check/cross) |
| `causes` | no | `items`*: list (≤8) of {title*: text, detail*: text, sign: text, image: image, alt: text} | ranked likely causes of a problem, most likely first. Each row shows a small thumbnail at the inline start (right in Persian) when `image` is an allowed https picture that loads; otherwise the text takes the full width. Direction follows the items' own words. |
| `timeline` | no | `items`*: list of {time: text, title*: text, description: text, tone: tone, icon: icon} | ordered events |
| `calendar` | no | `month`: date<br>`events`: list of {date*: date, title*: text, time: text, tone: tone}<br>`bind`: key<br>`on`: events {change: actionName} | month calendar with events |
| `kv` | no | `items`*: list of {label*: text, value*: text, icon: icon}<br>`cols`: number | key/value details list |

### Content

| Component | Children | Props (* required) | Purpose |
|---|---|---|---|
| `text` | no | `value`*: text<br>`tone`: tone<br>`size`: xs \| sm \| md \| lg \| xl<br>`weight`: normal \| medium \| bold<br>`align`: start \| center \| end | plain text |
| `heading` | no | `text`*: text<br>`level`: number | section heading |
| `markdown` | no | `text`*: markdown | rich text in Markdown (no nested genui) |
| `image` | no | `src`*: image<br>`alt`: text<br>`caption`: text<br>`fit`: cover \| contain<br>`aspect`: auto \| square \| video \| wide | image (https URL) |
| `icon` | no | `name`*: icon<br>`tone`: tone<br>`size`: sm \| md \| lg \| xl<br>`label`: text | icon from the built-in set |
| `badge` | no | `text`*: text<br>`tone`: tone<br>`icon`: icon | small status label |
| `link` | no | `text`*: text<br>`url`*: url | external https link |
| `code` | no | `code`*: markdown<br>`lang`: string | highlighted code block |
| `diagram` | no | `syntax`*: mermaid \| vega-lite<br>`source`*: markdown | mermaid or vega-lite diagram source |

### Interaction

| Component | Children | Props (* required) | Purpose |
|---|---|---|---|
| `button` | no | `label`*: text<br>`icon`: icon<br>`variant`: primary \| secondary \| ghost \| danger<br>`on`*: events {click: actionName} | button running a registered action |
| `checkbox` | no | `label`*: text<br>`bind`*: key<br>`on`: events {change: actionName} | checkbox bound to a state key |
| `slider` | no | `label`: text<br>`bind`*: key<br>`min`: number<br>`max`: number<br>`step`: number<br>`unit`: text<br>`format`: format<br>`on`: events {change: actionName} | range slider bound to a state key |
| `select` | no | `label`: text<br>`bind`*: key<br>`options`*: options<br>`placeholder`: text<br>`on`: events {change: actionName} | dropdown bound to a state key |
| `date` | no | `label`: text<br>`bind`*: key<br>`mode`: date \| time \| datetime<br>`min`: date<br>`max`: date<br>`on`: events {change: actionName} | date/time picker bound to a state key |
| `input` | no | `label`: text<br>`bind`*: key<br>`placeholder`: text<br>`multiline`: boolean<br>`inputType`: text \| number<br>`maxLength`: number | text input bound to a state key |
| `form` | yes | `submitLabel`: text<br>`on`*: events {submit: actionName} | groups inputs; submit runs a registered action (use {{key}} in its prompt) |
| `questions` | no | `items`*: list (≤8) of {id*: key, label*: text, kind: text \| choice, options: options, placeholder: text}<br>`submitLabel`: text | follow-up questionnaire. One button sends every answered question as **one user message** (`- label: answer` per line, option labels rather than values) through the chat's normal send path, without a confirmation dialog: the text is only what the user typed or picked. The answers stay in place if sending fails or a reply is still being written, and the button is locked while a send is pending and after it succeeds. A choice without options becomes a text question; duplicate ids keep the first. Hidden when forms are disabled. |
| `segmented` | no | `label`: text<br>`bind`*: key<br>`options`*: options<br>`on`: events {change: actionName} | segmented toggle bound to a state key |

### Actions

| Type | Props (* required) | Effect |
|---|---|---|
| `prompt` | `text`*: text<br>`send`: boolean<br>`confirm`: text | put text in the chat composer for the user to send (send:true asks the user to confirm, then sends); every action accepts confirm:"question" for sensitive steps |
| `tool` | `tool`*: tool<br>`args`: args<br>`text`*: text<br>`send`: boolean<br>`confirm`: text | ask the assistant to run a tool available in this chat (refresh data, fetch detail); becomes a chat message, so the user's tool permissions and approvals apply |
| `setState` | `key`*: key<br>`value`*: json<br>`confirm`: text | set a local state key |
| `reset` | `confirm`: text | restore the initial state |
| `link` | `url`*: url<br>`confirm`: text | open an https URL in a new tab |
| `copy` | `text`*: text<br>`confirm`: text | copy text to the clipboard |

Prop types:

| Type | Accepted values |
|---|---|
| `text` | A string up to `maxString` characters (longer text is cut off), or a number. Supports `{{key}}` templates. |
| `markdown` | A string up to `maxMarkdown` characters. |
| `string` | A short string (≤200 characters). |
| `url` | An https URL without credentials. |
| `image` | An https URL, or `data:image/(png\|jpeg\|gif\|webp);base64`. SVG is not accepted. |
| `key` | A state key name. |
| `date` | `YYYY-MM`, `YYYY-MM-DD`, an ISO date-time, or `HH:MM`. |
| `cols` | A number 1–6, meaning "up to N" and responsive. Or `{base, sm, md, lg}`, applied at container widths of 0, 24rem, 32rem and 42rem. |
| `strings` | An array of labels. |
| `values` | An array of numbers or `null`, or `[x, y]` pairs (scatter), up to `maxPoints`. Numeric strings are coerced. |
| `rows` | An array of arrays, up to `maxRows`. Object rows use their values; nested objects are shown as JSON text. |
| `options` | Strings, or `{label, value}` objects (≤50). |
| `json` | Any JSON value. Used by `setState`. |
| `tool` | A tool name matching `[A-Za-z0-9_.:-]{1,128}`. |
| `args` | A JSON object of tool arguments, ≤4 KB and nesting depth ≤3. String values may contain `{{key}}` templates; a value that is exactly `"{{key}}"` keeps the state value's type. Invalid arguments drop the whole action. |

## Bindings and templates

Wherever the prop type is text, markdown, number, boolean, strings, values, rows, list, options
or json, a value may be a binding instead of a literal:

| Binding | Reads |
|---|---|
| `{"$state": "key"}` | The current local state value |
| `{"$data": "/json/pointer"}` | An RFC 6901 pointer into the envelope's `data` |
| `{"$tool": "name", "path": "/pointer", "call": -1}` | The JSON result of a tool call **in the same assistant message**. The name matches exactly, or as the suffix `_<name>` of an MCP tool `<server>_<tool>`. `call` indexes repeated calls; -1, the newest, is the default. |
| `{"$expr": "formula"}` | A calculation over local state (see [Calculations](#calculations-expr)). Allowed only for text, number, boolean, strings and values props. |

- Bound values are sanitised again against the target prop's type. Tool data cannot inject
  invalid tones, URLs, nodes or further bindings, and a value that fails is shown as `—`.
- Tab panels cannot be bound.
- `{{key}}` inside text props, prompt text and confirm text is replaced with the state value.
  Only plain keys are allowed; calculations use `$expr`, never templates.

## Calculations (`$expr`)

`$expr` gives views local interactivity (calculators, unit conversion, totals, what-if
sliders) without a model call. It is a closed, bounded language implemented by a hand-written
parser in `protocol/expr.ts` and mirrored in `genui/expr.py`; shared test vectors
(`backend/tests/genui_expr_cases.json`) keep the two in step.

| Element | Syntax |
|---|---|
| Literals | numbers (`3`, `0.25`, `1e6`), `true`, `false`; constants `PI`, `E` |
| Variables | state keys only (numeric strings from inputs are coerced; anything else is `null`) |
| Operators | `+ - * / % ^` (power, right associative), `== != < <= > >=`, `&& \|\| !`, `cond ? a : b` |
| Functions | `min max abs round(x, digits) floor ceil sqrt pow exp log log10 clamp(x, lo, hi) if(c, a, b) sum avg count at(list, i) range(start, stop, step)` |
| Lists | `range()` and list-valued state produce lists; arithmetic and functions apply per item (`round(p * (1 + r/100) ^ range(0, n + 1))` is a series for a chart) |

- There are no strings, member access, indexing syntax, assignment, loops, lambdas or
  user-defined functions. Options that a formula depends on use numeric values (`unit == 1`).
- Bounds: ≤500 characters, ≤200 syntax nodes, lists ≤2,000 items. Division by zero, overflow,
  NaN and missing variables yield `null`, which renders as `—`; one bad formula never breaks a
  view. Results are tidied to 12 significant digits.
- `when` also accepts `{"$expr": "rate > 7"}` (optionally with `"not": true`).
- The result is sanitised against the target prop like any other binding.

```json
{"type":"metric","label":"Monthly payment","format":"currency","unit":"USD",
 "value":{"$expr":"round(loan*(rate/1200)/(1-(1+rate/1200)^-(years*12)), 2)"}}
```

## Local state and inputs

- `state` is per rendered block and is not persisted. It resets on reload.
- Inputs write it through `bind`: checkbox (boolean), slider (number), select, segmented, date
  and input (string, or number when `inputType: number`), plus tabs (selected index) and calendar
  (selected date).
- Other nodes react through `$state` bindings, `when`, and `{{key}}` templates.

## Events and actions

- Components declare `on: {"click"|"change"|"submit": "<actionName>"}`, which must name an action
  in `actions`.
- Events that name an unknown or disallowed action are dropped. A button without a usable action
  renders disabled.
- Every action type accepts `confirm: "question"`, which shows a confirmation dialog first.

| Action | Effect | Policy |
|---|---|---|
| `prompt` | Puts `text` into the chat composer; the user sends it. With `send: true` and admin mode `fill_or_send`, a dialog shows the exact text and sends it only on confirmation. | `actions.prompt`: off \| fill \| fill_or_send. Disabled in read-only views. |
| `setState` | Sets `key` to `value`. | Always allowed; also in read-only views |
| `reset` | Restores the initial state. | Always allowed |
| `link` | Opens an https URL in a new tab (`noopener,noreferrer`). | `actions.link`: off \| allowlist \| confirm (asks for hosts outside the allowlist) \| allow |
| `copy` | Copies interpolated text to the clipboard. | `actions.copy` |
| `tool` | Composes a chat message: `text`, a blank line, then `[tool: <name> <args JSON>]`. It is filled into the composer (or, with `send: true` and `fill_or_send`, sent after the user confirms the exact text). The model then calls the tool through the normal tool loop. | `actions.tools` (and `actions.prompt` not `off`). Disabled in read-only views. |

Views can never call tools, fetch URLs or run code. Server-backed interactions (refreshing data,
more detail, running an approved MCP tool) go through a chat message, so the user's model and
tool permissions, Open WebUI's tool-approval mode and the model's own judgement all still apply.
See [ADR 0011](adr/0011-server-backed-interactions.md).

## Accessibility

- `a11y` labels nodes as groups.
- Charts render with `role="img"`, an aria summary and a "View as table" toggle.
- Progress uses `role="progressbar"`; the gauge uses `role="meter"`.
- Tabs follow the ARIA tabs pattern with RTL-aware arrow keys; segmented controls are a
  radiogroup.
- Inputs are labelled with `<label for>`.
- Icons are decorative unless given `label`.
- The whole view is a `section` named by `title`, and has a "View as text" toggle.

## Limits (protocol ceilings; admins may only lower them)

| Limit | Default | Behaviour |
|---|---|---|
| maxBytes | 65536 | The block shows the error card |
| maxNodes | 300 | Further nodes are dropped |
| maxDepth | 12 | Deeper nodes are dropped |
| maxString / maxMarkdown | 2000 / 8000 | Text is cut off |
| maxRows / maxPoints / maxListItems | 500 / 2000 / 200 | Arrays are cut off |
| maxActions / maxStateKeys | 30 / 50 | The rest are ignored |
| maxBlocksPerMessage | 8 | Later blocks in the same message render as text |

## Validation and degradation

1. **Parse** (`parse.ts`). Enforces the size limit and `JSON.parse`, then rebuilds the value
   into fresh objects, rejecting `__proto__`, `constructor` and `prototype` keys. Any failure
   shows a card with "This view couldn't be displayed" and a Details disclosure with the reason.
   The block's source is never shown.
2. **Validate** (`validate.ts`). Produces a normalised spec, warnings and errors.
   - Unknown props are dropped.
   - Invalid optional props are dropped.
   - A node that is unknown, disabled by policy, or missing a required prop is replaced by a
     `stack` of its valid children, or by a `text` node built from its `text`, `value`,
     `label` or `title`; otherwise it is removed.
   - Only a missing or unsupported `v`, or an unusable root, fails the whole block. Such a block
     that still parses as an object with a `root` renders as its text projection, ordinary
     Markdown, instead of the error card (`GenUIBlock.svelte` `recover`).
   - Recovery for slips seen in evaluation (both validators): when a finished block (ending in
     `}` or `]`) fails to parse, its trailing closing brackets are rebuilt from the bracket
     stack once; a truncated block is never completed. Physical alignment words map to logical
     values (`left`→`start`, `right`→`end`, `middle`→`center`), and component type names are
     trimmed. Recovered specs go through the same validation as any other.
3. **Render.** A Svelte error boundary falls back to the text projection
   (`projection.ts`, also reachable through "View as text"). If the admin disables Generative UI,
   every block renders as that text.

## Versioning

- The major version lives in `v`. A future `v: 2` needs a new catalog and validator branch, and
  v1 blocks keep rendering.
- Within v1 all changes are additive: new components, props, enum values or actions.
- Older renderers ignore unknown props, and degrade unknown components as described above.
- The catalog is shared by the frontend and backend (ADR 0004), so the instructions never
  advertise something the renderer lacks.

## Examples

### 1. Weather dashboard composed from primitives

`src/lib/genui/__tests__/fixtures/weather.json`:

```genui
{
	"v": 1,
	"title": "Tehran weather today",
	"state": { "view": "hourly", "unit": "c" },
	"data": {
		"hours": ["09", "12", "15", "18", "21"],
		"temps": [14, 19, 21, 17, 12],
		"rain": [0, 10, 40, 60, 20]
	},
	"actions": {
		"week": { "type": "prompt", "text": "Show the 7-day forecast for Tehran" },
		"alerts": { "type": "prompt", "text": "Are there weather alerts for Tehran today?", "send": true },
		"source": { "type": "link", "url": "https://example.org/weather/tehran" }
	},
	"root": {
		"type": "card",
		"title": "Tehran",
		"subtitle": "Partly cloudy",
		"icon": "cloud-sun",
		"children": [
			{
				"type": "grid",
				"cols": { "base": 2, "md": 4 },
				"children": [
					{ "type": "metric", "label": "Now", "value": 19, "unit": "°C", "icon": "thermometer", "delta": "+3° vs yesterday", "trend": "up" },
					{ "type": "metric", "label": "Feels like", "value": 18, "unit": "°C" },
					{ "type": "metric", "label": "Humidity", "value": 42, "format": "percent", "icon": "droplet" },
					{ "type": "metric", "label": "Wind", "value": 12, "unit": "km/h", "icon": "wind" }
				]
			},
			{
				"type": "segmented",
				"bind": "view",
				"options": [
					{ "label": "Temperature", "value": "hourly" },
					{ "label": "Rain chance", "value": "rain" }
				]
			},
			{
				"type": "chart",
				"kind": "area",
				"title": "Temperature",
				"labels": { "$data": "/hours" },
				"series": [{ "name": "°C", "data": { "$data": "/temps" } }],
				"when": { "$state": "view", "eq": "hourly" },
				"a11y": { "label": "Hourly temperature chart" }
			},
			{
				"type": "chart",
				"kind": "bar",
				"title": "Rain chance",
				"labels": { "$data": "/hours" },
				"series": [{ "name": "%", "data": { "$data": "/rain" }, "tone": "info" }],
				"when": { "$state": "view", "eq": "rain" }
			},
			{
				"type": "row",
				"children": [
					{ "type": "button", "label": "7-day forecast", "icon": "calendar", "variant": "primary", "on": { "click": "week" } },
					{ "type": "button", "label": "Weather alerts", "icon": "alert", "on": { "click": "alerts" } },
					{ "type": "link", "text": "Source", "url": "https://example.org/weather/tehran" }
				]
			}
		]
	}
}
```

### 2. Comparison table and form

```genui
{"v":1,"title":"Laptop comparison","state":{"budget":1500,"use":"work"},
 "actions":{"ask":{"type":"prompt","text":"Recommend a laptop for {{use}} under ${{budget}}"}},
 "root":{"type":"stack","children":[
  {"type":"table","columns":[{"label":"Model"},{"label":"Price","format":"currency","align":"end"},{"label":"Backlit","align":"center"}],
   "rows":[["Model A",1299,true],["Model B",999,false]]},
  {"type":"form","submitLabel":"Ask","on":{"submit":"ask"},"children":[
   {"type":"slider","label":"Budget","bind":"budget","min":500,"max":3000,"step":100,"format":"currency"},
   {"type":"segmented","bind":"use","options":[{"label":"Work","value":"work"},{"label":"Gaming","value":"gaming"}]}]}]}}
```

### 3. View bound to a tool result

This assumes the same message called a tool `weather_get_forecast` that returned
`{"city":"Shiraz","labels":[…],"highs":[…]}`:

```genui
{"v":1,"root":{"type":"card","title":{"$tool":"get_forecast","path":"/city"},"children":[
 {"type":"chart","kind":"line","labels":{"$tool":"get_forecast","path":"/labels"},
  "series":[{"name":"High","data":{"$tool":"get_forecast","path":"/highs"}}],"unit":"°C"}]}}
```
