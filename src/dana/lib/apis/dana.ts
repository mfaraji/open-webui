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
export type ProposalItemKind =
	| 'task'
	| 'event_create'
	| 'event_update'
	| 'event_delete'
	/** A workflow run asking to change something through an external integration. */
	| 'integration_call'
	/** Deleting one of the agent's channels (its ongoing work moves to the main conversation). */
	| 'channel_delete';
/** `executing`: being made now. `unverified`: it may or may not have happened (no confirmation came
 *  back); it is only sent again when the person chooses to, after checking. */
export type ProposalItemStatus =
	| 'proposed'
	| 'executing'
	| 'done'
	| 'failed'
	| 'unverified'
	| 'skipped';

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
	/** integration_call: the integration, its tool, the exact arguments (JSON), the workflow. */
	integration?: string;
	tool?: string;
	details?: string;
	workflow?: string;
	/** integration_call: what the call will do, read from the request; missing for tools it does not recognise. */
	effects?: CallEffects | null;
	/** channel_delete: names of the ongoing work that will move to the main conversation. */
	workflows?: string[];
};

/** What an external call will do, as the server read it from the request (never guessed). */
export type CallEffects = {
	kind: 'message' | 'calendar';
	verb: 'send' | 'draft' | 'reply' | 'forward' | 'create' | 'update' | 'delete' | 'respond';
	recipients: string[];
	/** Which parts of the request carry content (subject, body, attachments...). */
	fields: string[];
	preview: string;
	/** Text fields the person may change before approving. */
	editable: string[];
};

export type ProposalItem = {
	id: string;
	kind: ProposalItemKind;
	status: ProposalItemStatus;
	error?: string | null;
	result?: { task_id?: string; event_id?: string } | null;
	/** What confirms it happened: an id or link from the integration, or the person's own word. */
	evidence?: { id?: string; link?: string; status?: string; confirmed_by_person?: boolean } | null;
	show: ProposalShow;
	/** The person changed the text before approving. */
	edited?: boolean;
};

export type DanaProposal = {
	id: string;
	title: string;
	time_zone: string | null;
	status: ProposalStatus;
	chat_id: string | null;
	/** The message that asked for it, when known. */
	message_id?: string | null;
	/** Nanoseconds since the epoch. */
	created_at?: number;
	updated_at?: number;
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

/** The person's proposals, newest first (optionally one status). */
export const listDanaProposals = async (
	token: string,
	status?: ProposalStatus
): Promise<DanaProposal[]> =>
	parse(
		await fetch(`${BASE_URL}/proposals${status ? `?status=${encodeURIComponent(status)}` : ''}`, {
			headers: headers(token)
		})
	);

export const getDanaProposal = async (token: string, id: string): Promise<DanaProposal> =>
	parse(
		await fetch(`${BASE_URL}/proposals/${encodeURIComponent(id)}`, { headers: headers(token) })
	);

/** Omit `selected` to apply every item still waiting, or (on a partial proposal) retry the failed ones. */
/** Settle a change whose outcome was not confirmed: it went through (`done`) or it did not (`failed`). */
export const resolveDanaProposalItem = async (
	token: string,
	id: string,
	itemId: string,
	outcome: 'done' | 'failed'
): Promise<DanaProposal> =>
	parse(
		await fetch(
			`${BASE_URL}/proposals/${encodeURIComponent(id)}/items/${encodeURIComponent(itemId)}/resolve`,
			{
				method: 'POST',
				headers: headers(token, true),
				body: JSON.stringify({ outcome })
			}
		)
	);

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
	/** The channel its outcome is reported in, if one was picked. */
	channel_id?: string | null;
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
	channel_id?: string | null;
	/** The summary the person reviewed; none sends the plain handoff. */
	summary?: HandoffSummary | null;
};

export type HandoffSummary = {
	context?: string;
	outcome?: string;
	decisions?: string[];
	open_questions?: string[];
	next_steps?: string[];
	monitoring?: string[];
};

export type HandoffDraft = { summary: HandoffSummary; message_count: number; files: string[] };

/** A model-written draft of what is being handed over, to read and edit. Creates nothing. */
export const draftHandoffSummary = async (
	token: string,
	body: { source_chat_id: string; source_message_id: string; scope: DelegationScope }
): Promise<HandoffDraft> =>
	parse(
		await fetch(`${BASE_URL}/delegations/summary`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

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
	parse(
		await fetch(`${BASE_URL}/delegations/${encodeURIComponent(id)}`, { headers: headers(token) })
	);

/** Only for a failed delegation. Returns the new delegation. */
export const retryDelegation = async (token: string, id: string): Promise<Delegation> =>
	parse(
		await fetch(`${BASE_URL}/delegations/${encodeURIComponent(id)}/retry`, {
			method: 'POST',
			headers: headers(token)
		})
	);

export type AgentModelOption = { id: string; name: string };

export type AgentLimits = { name: number; personality: number; instructions: number };

/** The person's own agent. `available: false` means Dana is not set up for them: hide the agent UI. */
export type DanaAgent = {
	available: boolean;
	name: string | null;
	base_model_id: string | null;
	effective_base_model_id: string | null;
	default_base_model_id: string | null;
	personality: string | null;
	instructions: string | null;
	primary_chat_id: string | null;
	models: AgentModelOption[];
	limits: AgentLimits;
};

/** Any subset; a key that is present sets the value, `null` or "" clears it (null model = default). */
export type AgentUpdate = Partial<
	Pick<DanaAgent, 'name' | 'base_model_id' | 'personality' | 'instructions'>
>;

export type AgentCandidate = { id: string; name: string; compatible: boolean };

export type AgentAdminConfig = {
	allowed_models: string[];
	default_base_model_id: string | null;
	candidates: AgentCandidate[];
};

export const getDanaAgent = async (token: string): Promise<DanaAgent> =>
	parse(await fetch(`${BASE_URL}/agent`, { headers: headers(token) }));

export const updateDanaAgent = async (token: string, body: AgentUpdate): Promise<DanaAgent> =>
	parse(
		await fetch(`${BASE_URL}/agent`, {
			method: 'PUT',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

/** The persistent primary conversation, or null when it has not been created yet (404). */
export const getPrimaryChat = async (token: string): Promise<{ chat_id: string } | null> => {
	const response = await fetch(`${BASE_URL}/agent/primary`, { headers: headers(token) });
	if (response.status === 404) return null;
	return parse(response);
};

/** Creates the primary conversation, or repairs it when its chat was deleted. */
export const ensurePrimaryChat = async (token: string): Promise<{ chat_id: string }> =>
	parse(await fetch(`${BASE_URL}/agent/primary`, { method: 'POST', headers: headers(token) }));

export type Experience = 'chat' | 'agent';

/** Which experience a conversation belongs to, as the server classifies it. */
export const getChatExperience = async (token: string, chatId: string): Promise<Experience> =>
	(
		(await parse(
			await fetch(`${BASE_URL}/chats/${encodeURIComponent(chatId)}/experience`, {
				headers: headers(token)
			})
		)) as { experience: Experience }
	).experience;

export const getAgentAdminConfig = async (token: string): Promise<AgentAdminConfig> =>
	parse(await fetch(`${BASE_URL}/admin/agent-config`, { headers: headers(token) }));

export const setAgentAdminConfig = async (
	token: string,
	body: { allowed_models: string[] }
): Promise<AgentAdminConfig> =>
	parse(
		await fetch(`${BASE_URL}/admin/agent-config`, {
			method: 'PUT',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

export type WorkflowStatus = 'active' | 'paused' | 'ended';
export type WorkflowFilter = WorkflowStatus | 'all';

/** The structured schedule the server builds the repeat rule from (times are in the person's timezone). */
export type WorkflowSchedule = {
	type: 'once' | 'hourly' | 'daily' | 'weekly' | 'monthly';
	/** `HH:MM`. */
	at?: string;
	/** `mo`, `tu`, `we`, `th`, `fr`, `sa`, `su`. */
	days?: string[];
	day_of_month?: number;
	interval?: number;
	/** `YYYY-MM-DD`. */
	start_date?: string;
	end_date?: string;
	count?: number;
};

export type WorkflowDelivery = {
	card_status: 'posted' | 'failed' | null;
	push_status: 'sent' | 'failed' | 'no_device' | 'skipped' | null;
};

export type WorkflowRun = {
	id: string;
	status: 'success' | 'error';
	error: string | null;
	chat_id: string | null;
	/** Seconds since the epoch. */
	created_at: number;
	summary: string;
	/** What became of the approvals this run asked for, from their current state; null: it asked for none. */
	outcome?: 'awaiting_approval' | 'approved' | 'rejected' | 'expired' | 'failed' | null;
	delivery: WorkflowDelivery | null;
};

/** One of the agent's ongoing workflows. Times are seconds since the epoch. */
export type AgentWorkflow = {
	id: string;
	name: string;
	objective: string;
	status: WorkflowStatus;
	failing: boolean;
	/** A run is going right now (it never runs twice at once). */
	running?: boolean;
	/** Proposals from its recent runs that still wait for the person's decision. */
	approvals_waiting?: number;
	approval_proposal_ids?: string[];
	/** The channel its results report in; null: the main conversation. */
	channel?: { id: string; name: string; chat_id: string } | null;
	/** Where results go: conversation, conversation_silent, origin or notification. */
	deliver?: 'conversation' | 'conversation_silent' | 'origin' | 'notification';
	schedule: WorkflowSchedule | null;
	rrule: string;
	next_run_at: number | null;
	last_run: WorkflowRun | null;
	created_at: number;
	updated_at: number;
};

export type WorkflowAction = 'pause' | 'resume' | 'run' | 'stop';

export const listAgentWorkflows = async (
	token: string,
	status: WorkflowFilter = 'all'
): Promise<AgentWorkflow[]> =>
	parse(
		await fetch(`${BASE_URL}/workflows?status=${encodeURIComponent(status)}`, {
			headers: headers(token)
		})
	);

export const listWorkflowRuns = async (
	token: string,
	id: string,
	limit = 10
): Promise<WorkflowRun[]> =>
	parse(
		await fetch(`${BASE_URL}/workflows/${encodeURIComponent(id)}/runs?limit=${limit}`, {
			headers: headers(token)
		})
	);

/** Pause, resume, stop or start a run of one workflow; answers with the workflow (a run happens in the background). */
export const actOnWorkflow = async (
	token: string,
	id: string,
	action: WorkflowAction,
	idempotencyKey?: string
): Promise<AgentWorkflow & { run_started?: boolean; already_running?: boolean }> =>
	parse(
		await fetch(`${BASE_URL}/workflows/${encodeURIComponent(id)}/${action}`, {
			method: 'POST',
			headers: {
				...headers(token),
				// One key per tap: a retried request never starts a second run.
				...(action === 'run' && idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {})
			}
		})
	);

export type MemoryVisibility = 'shared' | 'agent_only';

/** A memory with who may see it. Times are seconds since the epoch. */
export type DanaMemory = {
	id: string;
	type: 'user' | 'context';
	path: string | null;
	content: string;
	visibility: MemoryVisibility;
	created_by: string | null;
	created_at: number;
	updated_at: number;
};

export type MemoryForm = {
	content: string;
	type?: 'user' | 'context';
	path?: string | null;
	visibility?: MemoryVisibility;
};

/** The person's own memories, newest first, whichever scope. */
export const listMemories = async (
	token: string,
	visibility: 'all' | MemoryVisibility = 'all'
): Promise<DanaMemory[]> =>
	parse(await fetch(`${BASE_URL}/memories?visibility=${visibility}`, { headers: headers(token) }));

export const createMemory = async (token: string, form: MemoryForm): Promise<DanaMemory> =>
	parse(
		await fetch(`${BASE_URL}/memories`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(form)
		})
	);

export const setMemoryVisibility = async (
	token: string,
	id: string,
	visibility: MemoryVisibility
): Promise<DanaMemory> =>
	parse(
		await fetch(`${BASE_URL}/memories/${encodeURIComponent(id)}/visibility`, {
			method: 'PUT',
			headers: headers(token, true),
			body: JSON.stringify({ visibility })
		})
	);

/** Whether memory is switched off for one chat (nothing is read from or saved to memory there). */
export const getChatMemory = async (
	token: string,
	chatId: string
): Promise<{ chat_id: string; off: boolean }> =>
	parse(
		await fetch(`${BASE_URL}/chats/${encodeURIComponent(chatId)}/memory`, {
			headers: headers(token)
		})
	);

export const setChatMemory = async (
	token: string,
	chatId: string,
	off: boolean
): Promise<{ chat_id: string; off: boolean }> =>
	parse(
		await fetch(`${BASE_URL}/chats/${encodeURIComponent(chatId)}/memory`, {
			method: 'PUT',
			headers: headers(token, true),
			body: JSON.stringify({ off })
		})
	);

/** One of the agent's channels: a named conversation with the same agent. Times are seconds. */
export type DanaChannel = {
	id: string;
	name: string;
	chat_id: string;
	archived: boolean;
	/** Workflows (not ended) that report in this channel. */
	ongoing_work: number;
	/** The "Everything" channel: it can be archived, not renamed or deleted. */
	default?: boolean;
	created_at: number;
	updated_at: number;
};

export type ChannelDeleted = {
	deleted: string;
	workflows: { id: string; name: string }[];
	tasks: number;
};

export const listChannels = async (token: string): Promise<DanaChannel[]> =>
	parse(await fetch(`${BASE_URL}/channels`, { headers: headers(token) }));

export const createChannel = async (token: string, name: string): Promise<DanaChannel> =>
	parse(
		await fetch(`${BASE_URL}/channels`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify({ name })
		})
	);

export const updateChannel = async (
	token: string,
	id: string,
	body: { name?: string; archived?: boolean }
): Promise<DanaChannel> =>
	parse(
		await fetch(`${BASE_URL}/channels/${encodeURIComponent(id)}`, {
			method: 'PATCH',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

/** Deletes the channel and its conversation; its ongoing work moves to the main conversation. */
export const deleteChannel = async (token: string, id: string): Promise<ChannelDeleted> =>
	parse(
		await fetch(`${BASE_URL}/channels/${encodeURIComponent(id)}`, {
			method: 'DELETE',
			headers: headers(token)
		})
	);

/** The "Everything" channel, made the first time and the same one every time after. */
export const ensureDefaultChannel = async (token: string, name?: string): Promise<DanaChannel> =>
	parse(
		await fetch(`${BASE_URL}/channels/default`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify({ name })
		})
	);

/** Changes the text of an external call that has not been sent yet, before it is approved. */
export const editProposalItem = async (
	token: string,
	proposalId: string,
	itemId: string,
	argumentsToChange: Record<string, string>
): Promise<DanaProposal> =>
	parse(
		await fetch(
			`${BASE_URL}/proposals/${encodeURIComponent(proposalId)}/items/${encodeURIComponent(itemId)}/edit`,
			{
				method: 'POST',
				headers: headers(token, true),
				body: JSON.stringify({ arguments: argumentsToChange })
			}
		)
	);

// Needs attention: what the person snoozed or dismissed.

export type SnoozePreset = 'later_today' | 'tomorrow_morning' | 'next_week';

export type AttentionStateEntry = {
	item_key: string;
	state: 'snoozed' | 'dismissed';
	/** Nanoseconds since the epoch; snoozed only. */
	until: number | null;
	updated_at: number;
};

export type AttentionStates = { states: AttentionStateEntry[]; restore_days: number };

export const getAttentionStates = async (token: string): Promise<AttentionStates> =>
	parse(await fetch(`${BASE_URL}/attention`, { headers: headers(token) }));

const attentionPost = async (token: string, action: string, body: object) =>
	parse(
		await fetch(`${BASE_URL}/attention/${action}`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

export const snoozeAttention = (token: string, itemKey: string, preset: SnoozePreset) =>
	attentionPost(token, 'snooze', { item_key: itemKey, preset });

/** Failures and notices only; an approval cannot be dismissed. */
export const dismissAttention = (token: string, itemKey: string) =>
	attentionPost(token, 'dismiss', { item_key: itemKey });

export const restoreAttention = (token: string, itemKey: string) =>
	attentionPost(token, 'restore', { item_key: itemKey });
