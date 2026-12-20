import { evaluateWhen, resolveProp, type BindingContext } from './bindings';
import { catalog } from './catalog';
import { formatValue, showsUnit } from './format';
import type { GenUINode, GenUISpec, ResolvedProps } from './types';

const MAX_PROJECTION = 4000;
const MAX_TABLE_ROWS = 20;
const MAX_CHART_POINTS = 24;

type Props = ResolvedProps;

const resolved = (node: GenUINode, ctx: BindingContext): Props => {
	const def = catalog.components[node.type];
	const out: Props = {};
	if (!def) return out;
	for (const [key, value] of Object.entries(node)) {
		const propDef = def.props[key];
		if (propDef) out[key] = resolveProp(value, propDef, ctx);
	}
	return out;
};

const str = (value: unknown) => (value === null || value === undefined ? '' : String(value));

const cellText = (value: unknown, locale: string, format?: string) => {
	if (value === true) return '✓';
	if (value === false) return '✗';
	return format ? formatValue(value, format, locale) : str(value);
};

const escapeCell = (text: string) => text.replace(/\|/g, '\\|').replace(/\n/g, ' ');

/**
 * Deterministic plain-text/Markdown view of a spec: the fallback when rendering is disabled or
 * fails, the text placed on the clipboard, and what screen readers get for charts.
 */
export const projectSpec = (spec: GenUISpec, ctx: BindingContext, locale = 'en-US'): string => {
	const lines: string[] = [];
	if (spec.title) lines.push(`**${spec.title}**`);

	const walk = (node: GenUINode, depth: number) => {
		if (!evaluateWhen(node.when, ctx.state)) return;
		const p = resolved(node, ctx);
		const indent = '  '.repeat(Math.max(0, depth - 1));
		switch (node.type) {
			case 'card':
			case 'collapsible':
				if (p.title) lines.push(`${indent}**${str(p.title)}**${p.subtitle ? ` — ${str(p.subtitle)}` : ''}`);
				break;
			case 'heading':
				lines.push(`${'#'.repeat(Math.min(6, (p.level ?? 3) + 1))} ${str(p.text)}`);
				break;
			case 'text':
				lines.push(`${indent}${str(p.value)}`);
				break;
			case 'markdown':
				lines.push(str(p.text));
				break;
			case 'metric': {
				const value = formatValue(p.value, p.format, locale, p.unit);
				const unit = p.unit && showsUnit(p.format) ? ` ${str(p.unit)}` : '';
				lines.push(`${indent}- ${str(p.label)}: ${value}${unit}${p.delta ? ` (${str(p.delta)})` : ''}`);
				break;
			}
			case 'progress':
			case 'gauge': {
				const max = p.max ?? 100;
				lines.push(`${indent}- ${str(p.label) || 'Value'}: ${formatValue(p.value, p.format, locale)}${p.unit ? ` ${str(p.unit)}` : ''} / ${formatValue(max, p.format, locale)}`);
				break;
			}
			case 'badge':
				lines.push(`${indent}[${str(p.text)}]`);
				break;
			case 'link':
				lines.push(`${indent}[${str(p.text)}](${str(p.url)})`);
				break;
			case 'image':
				lines.push(`${indent}[${p.alt ? `Image: ${str(p.alt)}` : 'Image'}]`);
				break;
			case 'code':
				lines.push('```' + str(p.lang) + '\n' + str(p.code) + '\n```');
				break;
			case 'diagram':
				lines.push(`[${str(p.syntax)} diagram]`);
				break;
			case 'kv':
				for (const item of p.items ?? []) lines.push(`${indent}- ${str(item.label)}: ${str(item.value)}`);
				break;
			case 'timeline':
				for (const item of p.items ?? []) {
					lines.push(`${indent}- ${item.time ? `${str(item.time)} — ` : ''}${str(item.title)}${item.description ? `: ${str(item.description)}` : ''}`);
				}
				break;
			case 'causes':
				(p.items ?? []).forEach((item: Record<string, unknown>, index: number) => {
					lines.push(`${indent}${index + 1}. **${str(item.title)}** — ${str(item.detail)}`);
					if (item.sign) lines.push(`${indent}   ${str(item.sign)}`);
				});
				break;
			case 'questions':
				for (const item of p.items ?? []) {
					const options = (item.options ?? []).map((option: { label: unknown }) => str(option.label));
					lines.push(`${indent}- ${str(item.label)}${options.length ? ` (${options.join(' / ')})` : ''}`);
				}
				break;
			case 'calendar':
				for (const event of p.events ?? []) {
					lines.push(`${indent}- ${formatValue(event.date, 'date', locale)}${event.time ? ` ${str(event.time)}` : ''}: ${str(event.title)}`);
				}
				break;
			case 'table': {
				const columns: Props[] = p.columns ?? [];
				const rows: unknown[][] = Array.isArray(p.rows) ? p.rows : [];
				if (p.caption) lines.push(`${indent}${str(p.caption)}`);
				if (columns.length) {
					lines.push(`| ${columns.map((column) => escapeCell(str(column.label))).join(' | ')} |`);
					lines.push(`| ${columns.map(() => '---').join(' | ')} |`);
					for (const row of rows.slice(0, MAX_TABLE_ROWS)) {
						lines.push(`| ${columns.map((column, index) => escapeCell(cellText(row[index], locale, column.format))).join(' | ')} |`);
					}
					if (rows.length > MAX_TABLE_ROWS) lines.push(`(${rows.length - MAX_TABLE_ROWS} more rows)`);
				}
				break;
			}
			case 'chart': {
				const labels: string[] = Array.isArray(p.labels) ? p.labels : [];
				if (p.title) lines.push(`${indent}${str(p.title)}`);
				for (const series of p.series ?? []) {
					const data: unknown[] = Array.isArray(series.data) ? series.data : [];
					const points = data.slice(0, MAX_CHART_POINTS).map((value, index) =>
						Array.isArray(value)
							? `(${value.join(', ')})`
							: `${labels[index] !== undefined ? `${labels[index]}: ` : ''}${formatValue(value, p.format, locale)}`
					);
					const more = data.length > MAX_CHART_POINTS ? ', …' : '';
					lines.push(`${indent}- ${series.name ? `${str(series.name)}: ` : ''}${points.join(', ')}${more}${p.unit ? ` ${str(p.unit)}` : ''}`);
				}
				break;
			}
			case 'tabs':
				for (const tab of p.tabs ?? []) {
					lines.push(`${indent}**${str(tab.label)}**`);
					for (const child of tab.children ?? []) walk(child, depth + 1);
				}
				return;
		}
		for (const child of node.children ?? []) walk(child, depth + 1);
	};

	walk(spec.root, 0);
	const text = lines.filter((line) => line.trim() !== '').join('\n');
	return text.length > MAX_PROJECTION ? `${text.slice(0, MAX_PROJECTION)}…` : text;
};
