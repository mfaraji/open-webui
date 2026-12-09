import { WEBUI_API_BASE_URL } from '$lib/constants';

const BASE_URL = `${WEBUI_API_BASE_URL}/dana`;

export type TaskStatus = 'open' | 'done' | 'cancelled';

export type DanaTask = {
	id: string;
	title: string;
	notes: string | null;
	status: TaskStatus;
	/** Nanoseconds since the epoch, or null. */
	due_at: number | null;
	source_chat_id: string | null;
	proposal_id: string | null;
	completed_at: number | null;
	created_at: number;
	updated_at: number;
};

export type TaskUpdate = {
	title?: string;
	notes?: string | null;
	status?: TaskStatus;
	due_at?: number | null;
};

export type ProposalStatus = 'pending' | 'applying' | 'applied' | 'partial' | 'rejected';
export type ProposalItemKind = 'task' | 'event_create' | 'event_update' | 'event_delete';
export type ProposalItemStatus = 'proposed' | 'done' | 'failed' | 'skipped';

export type EventSnapshot = {
	title: string;
	start: string | null;
	end: string | null;
	repeat: string | null;
};

/** What the card shows for an item; which fields exist depends on the item kind. */
export type ProposalShow = {
	title?: string;
	notes?: string | null;
	due?: string | null;
	start?: string | null;
	end?: string | null;
	all_day?: boolean;
	repeat?: string | null;
	next?: string[] | null;
	reminder_minutes?: number | null;
	location?: string | null;
	before?: EventSnapshot;
};

export type ProposalItem = {
	id: string;
	kind: ProposalItemKind;
	status: ProposalItemStatus;
	error?: string | null;
	result?: { task_id?: string; event_id?: string } | null;
	show: ProposalShow;
};

export type DanaProposal = {
	id: string;
	title: string;
	time_zone: string | null;
	status: ProposalStatus;
	chat_id: string | null;
	items: ProposalItem[];
};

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

export const getDanaTasks = async (token: string, status?: TaskStatus): Promise<DanaTask[]> =>
	parse(
		await fetch(`${BASE_URL}/tasks${status ? `?status=${status}` : ''}`, {
			headers: headers(token)
		})
	);

export const createDanaTask = async (
	token: string,
	body: { title: string; notes?: string; due_at?: number | null }
): Promise<DanaTask> =>
	parse(
		await fetch(`${BASE_URL}/tasks`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

export const updateDanaTask = async (
	token: string,
	id: string,
	body: TaskUpdate
): Promise<DanaTask> =>
	parse(
		await fetch(`${BASE_URL}/tasks/${encodeURIComponent(id)}`, {
			method: 'PATCH',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

export const deleteDanaTask = async (token: string, id: string) =>
	parse(
		await fetch(`${BASE_URL}/tasks/${encodeURIComponent(id)}`, {
			method: 'DELETE',
			headers: headers(token)
		})
	);

export const getDanaProposal = async (token: string, id: string): Promise<DanaProposal> =>
	parse(
		await fetch(`${BASE_URL}/proposals/${encodeURIComponent(id)}`, { headers: headers(token) })
	);

/** Omit `selected` to apply every item still waiting, or (on a partial proposal) retry the failed ones. */
export const applyDanaProposal = async (
	token: string,
	id: string,
	selected?: string[]
): Promise<DanaProposal> =>
	parse(
		await fetch(`${BASE_URL}/proposals/${encodeURIComponent(id)}/apply`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(selected ? { selected } : {})
		})
	);

export const rejectDanaProposal = async (token: string, id: string): Promise<DanaProposal> =>
	parse(
		await fetch(`${BASE_URL}/proposals/${encodeURIComponent(id)}/reject`, {
			method: 'POST',
			headers: headers(token)
		})
	);

export type DelegationScope = 'reply' | 'conversation';
export type DelegationMode = 'send' | 'continue';
export type DelegationStatus = 'queued' | 'running' | 'needs_approval' | 'done' | 'failed';

export type Delegation = {
	id: string;
	source_chat_id: string;
	source_message_id: string;
	scope: DelegationScope;
	mode: DelegationMode;
	instruction: string;
	source_title: string;
	message_count: number;
	files: { id: string; name: string }[];
	dana_chat_id: string | null;
	status: DelegationStatus;
	proposal_id: string | null;
	summary: string | null;
	error: string | null;
	/** Nanoseconds since the epoch. */
	created_at: number;
	updated_at: number;
};

export type DelegationRequest = {
	source_chat_id: string;
	source_message_id: string;
	scope: DelegationScope;
	mode: DelegationMode;
	instruction: string;
};

export const createDelegation = async (
	token: string,
	body: DelegationRequest
): Promise<Delegation> =>
	parse(
		await fetch(`${BASE_URL}/delegations`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

/** The delegations of a source chat (oldest first), or the one a linked Dana chat came from. */
export const listDelegations = async (token: string, chatId: string): Promise<Delegation[]> =>
	parse(
		await fetch(`${BASE_URL}/delegations?chat_id=${encodeURIComponent(chatId)}`, {
			headers: headers(token)
		})
	);

export const getDelegation = async (token: string, id: string): Promise<Delegation> =>
	parse(await fetch(`${BASE_URL}/delegations/${encodeURIComponent(id)}`, { headers: headers(token) }));

/** Only for a failed delegation. Returns the new delegation. */
export const retryDelegation = async (token: string, id: string): Promise<Delegation> =>
	parse(
		await fetch(`${BASE_URL}/delegations/${encodeURIComponent(id)}/retry`, {
			method: 'POST',
			headers: headers(token)
		})
	);
