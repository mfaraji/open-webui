// Research tool calls (web search, page fetch, clock) from MCP servers read as what they did,
// not as raw identifiers like "mcp-web_web_search". The raw name stays in the expanded trace.
// Every t() call is a literal key so the i18n parser picks it up.

type Translate = (key: string) => string;
export type ResearchKind = 'search' | 'page' | 'time';

/** The tool's own name without an MCP server prefix ("mcp-web_web_search" → "web_search"). */
const bareName = (name: string) => name.replace(/^mcp[-_][a-z0-9-]+?_(?=[a-z])/i, '').toLowerCase();

export const researchKind = (name: string | undefined | null): ResearchKind | null => {
	const tool = bareName(name ?? '');
	if (/(^|_)(web_search|search_web|news_search|search_news|web_search_\w+)$/.test(tool)) return 'search';
	if (/(^|_)(fetch_page|fetch_url|read_page|read_url|fetch_webpage|scrape_page)$/.test(tool)) return 'page';
	if (/(^|_)(get_current_time|current_time|get_time|now)$/.test(tool)) return 'time';
	return null;
};

/** [running, done, failed] for a research tool, or null. */
export const researchLabels = (t: Translate, name: string | undefined | null): [string, string, string] | null => {
	switch (researchKind(name)) {
		case 'search':
			return [t('Searching the web'), t('Searched the web'), t('Failed to search the web')];
		case 'page':
			return [t('Reading web page'), t('Read web page'), t('Failed to read web page')];
		case 'time':
			return [t('Checking the time'), t('Checked the time'), t('Failed to check the time')];
	}
	return null;
};

type TraceToken = { attributes?: { type?: string; name?: string; done?: string; status?: string } };

/**
 * One short line for a group of tool calls that searched or read the web: the running step
 * while research is under way, then "Search details". Empty when the group is not research.
 */
export const researchGroupLabel = (tokens: TraceToken[], t: Translate): string => {
	const calls = tokens.filter((token) => token?.attributes?.type === 'tool_calls');
	const kinds = calls.map((token) => researchKind(token.attributes?.name));
	if (!calls.length || kinds.some((kind) => kind === null) || !kinds.some((kind) => kind !== 'time'))
		return '';
	const running = calls.find(
		(token) =>
			token.attributes?.done !== 'true' &&
			!['failed', 'rejected', 'incomplete', 'pending', 'queued'].includes(token.attributes?.status ?? '')
	);
	if (running) return researchLabels(t, running.attributes?.name)?.[0] ?? t('Searching the web');
	return t('Search details');
};
