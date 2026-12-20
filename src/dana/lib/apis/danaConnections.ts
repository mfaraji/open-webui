// The apps the assistant can use and what it may do with each. The server enforces every mode saved here.
import { WEBUI_API_BASE_URL } from '$lib/constants';

const BASE_URL = `${WEBUI_API_BASE_URL}/dana/connections`;

export type Mode = 'allow' | 'ask' | 'never';
export type ToolKind = 'read' | 'change';

export type ConnectionTool = {
	name: string;
	description: string;
	kind: ToolKind;
	/** The app says this tool only reads. An unmarked tool is treated as a change. */
	marked: boolean;
	mode: Mode;
	/** The person chose this mode for this tool (rather than the default for its kind). */
	custom: boolean;
};

export type ConnectionApp = {
	id: string;
	name: string;
	description: string;
	connected: boolean;
	auth_type: string;
	read: Mode;
	change: Mode;
	/** null: the app could not be reached just now (or is not connected). */
	tools: ConnectionTool[] | null;
};

export type Connections = { apps: ConnectionApp[]; web_search: Mode };

const headers = (token: string, json = false) => ({
	Accept: 'application/json',
	...(json ? { 'Content-Type': 'application/json' } : {}),
	...(token ? { Authorization: `Bearer ${token}` } : {})
});

const parse = async (response: Response) => {
	const payload = await response.json().catch(() => ({}));
	if (!response.ok) {
		const detail = payload?.detail;
		throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`);
	}
	return payload;
};

export const getConnections = async (token: string): Promise<Connections> =>
	parse(await fetch(BASE_URL, { headers: headers(token) }));

/** mode null puts the capability back to its default. */
export const setConnectionMode = async (
	token: string,
	serverId: string,
	scope: string,
	mode: Mode | null
): Promise<void> => {
	await parse(
		await fetch(`${BASE_URL}/${encodeURIComponent(serverId)}/policy`, {
			method: 'PUT',
			headers: headers(token, true),
			body: JSON.stringify({ scope, mode })
		})
	);
};
