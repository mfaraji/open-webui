// Pure helpers for the Connections and permissions section. The server decides what is allowed; these
// only choose what to offer and how to name it. Labels are literal keys so the i18n parser sees them.
import type { ConnectionApp, ConnectionTool, Mode } from '$dana/lib/apis/danaConnections';

type Translate = (key: string) => string;

/** The modes a capability can be set to, matching what the server accepts (utils/dana_policy.validate). */
export const modesFor = (scope: 'read' | 'change' | 'tool' | 'web_search'): Mode[] => {
	if (scope === 'web_search') return ['allow', 'never'];
	if (scope === 'change') return ['ask', 'never']; // never a blanket yes for changes
	return ['allow', 'ask', 'never'];
};

export const modeLabel = (mode: Mode, t: Translate): string =>
	mode === 'allow' ? t('Allowed') : mode === 'ask' ? t('Ask first') : t('Never');

/** Why a tool is treated the way it is, in plain words. */
export const toolNote = (tool: ConnectionTool, t: Translate): string =>
	tool.marked
		? t('The app says this only reads.')
		: t('The app does not say it only reads, so it counts as a change and asks first.');

/** The default mode of a tool, so the row can offer "back to default". */
export const defaultMode = (tool: Pick<ConnectionTool, 'kind'>): Mode =>
	tool.kind === 'read' ? 'allow' : 'ask';

/** Reading tools first, then changes; each by name. */
export const groupTools = (tools: ConnectionTool[] | null) => ({
	read: (tools ?? []).filter((tool) => tool.kind === 'read'),
	change: (tools ?? []).filter((tool) => tool.kind === 'change')
});

/** Whether the person can connect or disconnect this app here (a sign-in of its own). */
export const hasOwnSignIn = (app: Pick<ConnectionApp, 'auth_type'>): boolean =>
	['oauth_2.1', 'oauth_2.1_static', 'oauth_2.1_cimd'].includes(app.auth_type);

/** The id the OAuth endpoints use: the last part of a namespaced connection id. */
export const oauthServerId = (id: string): string => id.split(':').at(-1) ?? id;

/** One capability changed in a loaded list, for an optimistic update. */
export const withToolMode = (
	apps: ConnectionApp[],
	appId: string,
	name: string,
	mode: Mode | null
): ConnectionApp[] =>
	apps.map((app) =>
		app.id !== appId || !app.tools
			? app
			: {
					...app,
					tools: app.tools.map((tool) =>
						tool.name !== name
							? tool
							: { ...tool, mode: mode ?? defaultMode(tool), custom: mode !== null }
					)
				}
	);

/** A whole kind of an app changed: its tools that were not set one by one follow it. */
export const withClassMode = (
	apps: ConnectionApp[],
	appId: string,
	kind: 'read' | 'change',
	mode: Mode
): ConnectionApp[] =>
	apps.map((app) =>
		app.id !== appId
			? app
			: {
					...app,
					[kind]: mode,
					tools:
						app.tools?.map((tool) =>
							tool.kind === kind && !tool.custom ? { ...tool, mode } : tool
						) ?? null
				}
	);
