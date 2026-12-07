/** Wrap text in a Markdown code fence longer than any backtick run inside it. */
export const fenced = (text: string, lang = '') => {
	const longest = Math.max(2, ...(text.match(/`+/g) ?? []).map((run) => run.length));
	const fence = '`'.repeat(longest + 1);
	return `${fence}${lang}\n${text}\n${fence}`;
};

export const safeLang = (lang: unknown) =>
	typeof lang === 'string' ? lang.replace(/[^A-Za-z0-9_+#.-]/g, '').slice(0, 30) : '';
