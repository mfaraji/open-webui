import { GenUIParseError, parseSpecText } from './parse';
import type { JsonValue, ToolResult } from './types';

const MAX_TOOL_OUTPUT_BYTES = 1_000_000;
const cache = new WeakMap<object, ToolResult[]>();

const parseOutput = (text: string): JsonValue => {
	const trimmed = text.trim();
	if (!trimmed.startsWith('{') && !trimmed.startsWith('[')) return text;
	try {
		return parseSpecText(trimmed, MAX_TOOL_OUTPUT_BYTES);
	} catch (error) {
		if (error instanceof GenUIParseError) return text;
		throw error;
	}
};

const outputText = (output: unknown): string => {
	if (typeof output === 'string') return output;
	if (!Array.isArray(output)) return '';
	return output
		.filter((part) => part && typeof part === 'object' && part.type === 'input_text' && typeof part.text === 'string')
		.map((part) => part.text as string)
		.join('\n');
};

/**
 * Tool results stored on the same assistant message (Responses-style `output` items), so UI
 * blocks can bind to data the model already received instead of re-emitting it as tokens.
 */
export const collectToolResults = (output: unknown): ToolResult[] => {
	if (!Array.isArray(output)) return [];
	const cached = cache.get(output);
	if (cached) return cached;
	const names = new Map<string, string>();
	for (const item of output) {
		if (item?.type === 'function_call' && typeof item.call_id === 'string') {
			names.set(item.call_id, typeof item.name === 'string' ? item.name : '');
		}
	}
	const results: ToolResult[] = [];
	for (const item of output) {
		if (item?.type !== 'function_call_output' || typeof item.call_id !== 'string') continue;
		const text = outputText(item.output);
		if (!text) continue;
		results.push({ name: names.get(item.call_id) ?? '', callId: item.call_id, value: parseOutput(text) });
	}
	cache.set(output, results);
	return results;
};

/**
 * Find a tool's result by name. MCP tools are exposed as "<server>_<tool>", so a bare tool name
 * also matches that suffix. `call` indexes repeated calls; -1 (default) is the most recent.
 */
export const lookupTool = (results: ToolResult[], name: string, call = -1): JsonValue | undefined => {
	let matches = results.filter((result) => result.name === name);
	if (!matches.length) matches = results.filter((result) => result.name.endsWith(`_${name}`));
	return matches.at(call)?.value;
};
