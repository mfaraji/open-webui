// @ts-nocheck -- compiled by the Playwright runner image, whose @playwright/test types are not installed in the app.
import type { Page, Route } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const appConfig = JSON.parse(readFileSync(join(__dirname, 'app-config.json'), 'utf8'));

export const PRIMARY = 'primary-chat-1';
export const REGULAR = 'regular-chat-1';
export const FITNESS = 'channel-chat-fitness';
/** The chat a Send to Dana ran in: the agent's, reached from its hand-off card, never listed. */
export const WORK = 'work-chat-1';
const NOW = Math.floor(Date.now() / 1000);

export type Workflow = Record<string, any>;

export const workflow = (patch: Workflow = {}): Workflow => ({
	id: 'wf-digest',
	name: 'Morning digest',
	objective: 'A short news digest every morning',
	status: 'active',
	failing: false,
	schedule: { type: 'daily', at: '08:00' },
	rrule: 'FREQ=DAILY;BYHOUR=8;BYMINUTE=0',
	next_run_at: NOW + 3600 * 5,
	last_run: {
		id: 'run-1',
		status: 'success',
		error: null,
		chat_id: 'run-chat-1',
		created_at: NOW - 3600 * 19,
		summary: 'Three stories about energy prices and a new metro line.',
		delivery: { card_status: 'posted', push_status: 'sent' }
	},
	created_at: NOW - 86400 * 3,
	updated_at: NOW - 3600,
	...patch
});

export type Options = {
	locale?: string;
	agentAvailable?: boolean;
	agentName?: string;
	workflows?: Workflow[];
	channels?: Channel[];
	/** Chat's history, as the server lists it: only regular chats (the agent's are filtered out there). */
	history?: boolean;
	/** Milliseconds before chat bodies arrive, to see what shows before a deep-linked chat has loaded. */
	slowChats?: number;
	/** Delay (ms) before the server answers which experience a chat belongs to. */
	slowExperience?: number;
	/** An approval card in the main conversation, served (and changed) by the mocked proposal routes. */
	proposal?: Record<string, any>;
	/** Text of your first message in the main conversation (default "Hello"). */
	ownText?: string;
};

export type Channel = Record<string, any>;

export const channel = (patch: Channel = {}): Channel => ({
	id: 'ch-fitness',
	name: 'Fitness',
	chat_id: FITNESS,
	archived: false,
	ongoing_work: 1,
	created_at: NOW - 86400,
	updated_at: NOW - 3600,
	...patch
});

export type Mock = {
	/** Every request the app made to the mocked workflow routes: `METHOD path`. */
	calls: string[];
	/** Requests no mock handled. */
	unmatched: string[];
	workflows: Workflow[];
	channels: Channel[];
};

const chatBody = (id: string, title: string, messages: any[], models: string[] = ['dana']) => {
	const map: Record<string, any> = {};
	messages.forEach((m, i) => {
		map[m.id] = {
			parentId: i === 0 ? null : messages[i - 1].id,
			childrenIds: i < messages.length - 1 ? [messages[i + 1].id] : [],
			done: true,
			timestamp: NOW - 600 + i,
			...m
		};
	});
	return {
		id,
		user_id: 'u1',
		title,
		chat: {
			title,
			models,
			history: { messages: map, currentId: messages[messages.length - 1].id },
			messages: [],
			tags: [],
			timestamp: NOW * 1000
		},
		updated_at: NOW,
		created_at: NOW - 3600,
		share_id: null,
		archived: false,
		pinned: false,
		meta: {},
		folder_id: null
	};
};

/** Mocks every /api request, signs in, and returns the log the tests assert on. */
export const mockApp = async (page: Page, options: Options = {}): Promise<Mock> => {
	const { locale = 'en-US', agentAvailable = true, agentName = 'Dana' } = options;
	const mock: Mock = {
		calls: [],
		unmatched: [],
		workflows: options.workflows ?? [workflow()],
		channels: options.channels ?? [channel()]
	};

	await page.addInitScript(
		({ locale }) => {
			localStorage.setItem('token', 'test-token');
			localStorage.setItem('locale', locale);
			localStorage.setItem('localeChoice', 'explicit');
			localStorage.setItem('localeDefaultMigrated', '1');
			// A fresh browser: keep the changelog, tour and PWA prompts out of the way.
			localStorage.setItem('version', '0.13.5');
			// Desktop starts with the sidebar open, as after a first visit.
			localStorage.setItem('sidebar', 'true');
			sessionStorage.clear();
		},
		{ locale }
	);

	const json = (route: Route, body: unknown, status = 200) => route.fulfill({ status, json: body });

	// Anything not handled below: record it and answer 404, as genui-e2e does.
	await page.route('**/api/**', (route) => {
		const url = new URL(route.request().url());
		mock.unmatched.push(`${route.request().method()} ${url.pathname}`);
		return json(route, { detail: 'mocked' }, 404);
	});

	await page.route('**/api/config', (route) => json(route, appConfig));
	await page.route('**/api/version/updates', (route) =>
		json(route, { current: '0.13.5', latest: '0.13.5' })
	);
	// v0.14 browser sessions: the shell renews its session before it draws.
	await page.route('**/api/v1/auths/sessions/refresh/browser', (route) =>
		json(route, { expires_at: Math.floor(Date.now() / 1000) + 3600 })
	);
	await page.route('**/api/v1/auths/', (route) =>
		json(route, {
			id: 'u1',
			email: 'sara@example.com',
			name: 'Sara',
			role: 'user',
			profile_image_url: '/user.png',
			token: 'test-token',
			token_type: 'Bearer',
			permissions: { chat: { delete: true, temporary: true }, features: {}, workspace: {} }
		})
	);
	await page.route('**/api/models**', (route) =>
		json(route, {
			data: [
				// The agent's engine: the server marks it hidden and internal; it must never be offered in Chat.
				{
					id: 'dana',
					name: 'Dana',
					object: 'model',
					owned_by: 'openai',
					info: { meta: { hidden: true, dana_internal: true } },
					tags: []
				},
				{
					id: 'gpt-mini',
					name: 'GPT Mini',
					object: 'model',
					owned_by: 'openai',
					info: { meta: {} },
					tags: []
				}
			]
		})
	);
	for (const empty of [
		'**/api/v1/chats/?**',
		'**/api/v1/chats/',
		'**/api/v1/chats/pinned',
		'**/api/v1/chats/all/tags',
		'**/api/v1/chats/folder/**',
		'**/api/v1/folders/',
		'**/api/v1/tools/',
		'**/api/v1/skills/',
		'**/api/v1/functions/',
		'**/api/v1/configs/banners',
		'**/api/v1/channels/',
		'**/api/v1/notes/**',
		'**/api/v1/machines/**',
		'**/api/v1/prompts/**',
		'**/api/v1/memories/**',
		'**/api/v1/dana/tasks**',
		'**/api/v1/notifications/**'
	])
		await page.route(empty, (route) => json(route, []));
	// The same lists asked for with a query string ("/tools/?"), which the globs above do not match.
	const emptyPaths = [
		'/api/v1/tools/',
		'/api/v1/skills/',
		'/api/v1/folders/active',
		'/api/v1/folders/shared'
	];
	await page.route(
		(url) => emptyPaths.includes(url.pathname),
		(route) => json(route, [])
	);
	await page.route('**/api/v1/auths/update/timezone', (route) => json(route, { status: true }));
	await page.route('**/api/v1/users/user/settings', (route) => json(route, { ui: {} }));

	await page.route('**/api/v1/dana/agent', (route) =>
		json(route, {
			available: agentAvailable,
			name: agentName,
			personality: '',
			instructions: '',
			base_model_id: null,
			default_base_model_id: 'gpt-mini',
			models: [],
			limits: { name: 60, personality: 500, instructions: 2000 },
			primary_chat_id: agentAvailable ? PRIMARY : null
		})
	);
	await page.route('**/api/v1/dana/agent/primary', (route) => {
		mock.calls.push(`${route.request().method()} /dana/agent/primary`);
		return json(route, { chat_id: PRIMARY });
	});
	await page.route('**/api/v1/dana/attention', (route) =>
		json(route, { states: [], restore_days: 30 })
	);
	// Channels: stateful, so a new, renamed or deleted channel shows up in the next list.
	await page.route(
		(url) => url.pathname.startsWith('/api/v1/dana/channels'),
		(route) => {
			const request = route.request();
			const path = new URL(request.url()).pathname.replace('/api/v1/dana', '');
			mock.calls.push(`${request.method()} ${path}`);
			const body = request.postData() ? JSON.parse(request.postData()!) : {};
			const id = path.split('/')[2];
			// "Everything" is made by the server on first use; here it is answered without joining the list,
			// so the other tests keep their channels.
			if (path === '/channels/default')
				return json(
					route,
					channel({
						id: 'ch-default',
						name: body.name || 'Everything',
						chat_id: 'channel-chat-default',
						default: true
					})
				);
			if (request.method() === 'GET') return json(route, mock.channels);
			if (request.method() === 'POST') {
				const made = channel({
					id: `ch-${mock.channels.length + 1}`,
					name: body.name.trim(),
					chat_id: `channel-chat-${mock.channels.length + 1}`,
					ongoing_work: 0
				});
				mock.channels.push(made);
				return json(route, made);
			}
			const target = mock.channels.find((c) => c.id === id);
			if (!target) return json(route, { detail: 'Not found' }, 404);
			if (request.method() === 'PATCH') {
				if (body.name !== undefined) target.name = body.name.trim();
				if (body.archived !== undefined) target.archived = body.archived;
				return json(route, target);
			}
			mock.channels = mock.channels.filter((c) => c.id !== id);
			return json(route, {
				deleted: target.name,
				workflows: [{ id: 'wf-workout', name: 'Workout plan' }],
				tasks: 0
			});
		}
	);

	// Any channel's conversation: an empty agent chat named after it (the Fitness one has a result).
	await page.route(
		(url) => /^\/api\/v1\/chats\/channel-chat-[^/]+$/.test(url.pathname),
		(route) => {
			const id = new URL(route.request().url()).pathname.split('/').pop()!;
			const found = mock.channels.find((c) => c.chat_id === id);
			if (!found) return json(route, { detail: 'Not found' }, 404);
			const body = chatBody(id, found.name, [
				{ id: `${id}-u`, role: 'user', content: 'Plan my week of workouts', models: ['dana'] },
				{
					id: `${id}-a`,
					role: 'assistant',
					model: 'dana',
					content: 'Done: three sessions, Sat, Mon and Wed.'
				}
			]);
			body.chat.meta = { dana: { channel: true } };
			return json(route, body);
		}
	);

	await page.route(`**/api/v1/chats/${PRIMARY}`, (route) =>
		json(
			route,
			chatBody(PRIMARY, 'Dana', [
				{ id: 'm1', role: 'user', content: options.ownText ?? 'Hello', models: ['dana'] },
				{
					id: 'm2',
					role: 'assistant',
					model: 'dana',
					content: 'Three stories about energy prices and a new metro line.',
					meta: {
						dana: {
							workflow_result: {
								automation_id: 'wf-digest',
								name: 'Morning digest',
								run_id: 'run-1',
								run_chat_id: 'run-chat-1',
								status: 'success',
								error: null
							}
						}
					}
				},
				...(options.proposal
					? [
							{
								id: 'm3',
								role: 'assistant',
								model: 'dana',
								content: 'Here is what happened.',
								meta: { dana: { channel_deleted: { proposals: [options.proposal.id] } } }
							}
						]
					: [])
			])
		)
	);
	if (options.proposal) {
		let proposal = options.proposal;
		await page.route(
			(url) => url.pathname.startsWith(`/api/v1/dana/proposals/${proposal.id}`),
			async (route) => {
				const request = route.request();
				const url = new URL(request.url());
				mock.calls.push(`${request.method()} ${url.pathname.replace('/api/v1', '')}`);
				const body = request.postDataJSON?.() ?? null;
				const resolved = url.pathname.match(/items\/([^/]+)\/resolve$/);
				if (resolved) {
					const status = body.outcome === 'done' ? 'done' : 'failed';
					proposal = {
						...proposal,
						items: proposal.items.map((item) =>
							item.id === resolved[1]
								? {
										...item,
										status,
										evidence: status === 'done' ? { confirmed_by_person: true } : null
									}
								: item
						)
					};
					proposal.status = proposal.items.some((i) => i.status !== 'done') ? 'partial' : 'applied';
				}
				return json(route, proposal);
			}
		);
	}
	await page.route(`**/api/v1/chats/${REGULAR}`, (route) =>
		json(
			route,
			chatBody(
				REGULAR,
				'Travel',
				[
					{ id: 'r1', role: 'user', content: 'Where should I go in May?', models: ['gpt-mini'] },
					{ id: 'r2', role: 'assistant', model: 'gpt-mini', content: 'Try Isfahan in May.' }
				],
				['gpt-mini']
			)
		)
	);
	await page.route('**/api/v1/chats/*/**', (route) => json(route, {}));

	// Work sent to the agent: its chat, slow when asked, so the sidebar must not wait for it.
	await page.route(`**/api/v1/chats/${WORK}`, async (route) => {
		if (options.slowChats) await new Promise((resolve) => setTimeout(resolve, options.slowChats));
		return json(
			route,
			chatBody(WORK, 'Plan the trip', [
				{ id: 'w1', role: 'user', content: 'Book the train for Isfahan', models: ['dana'] },
				{
					id: 'w2',
					role: 'assistant',
					model: 'dana',
					content: 'Train options for Friday are ready.'
				}
			])
		);
	});
	// Which experience a chat opens in, as the server classifies it.
	await page.route(
		(url) => /^\/api\/v1\/dana\/chats\/[^/]+\/experience$/.test(url.pathname),
		async (route) => {
			const id = new URL(route.request().url()).pathname.split('/')[5];
			mock.calls.push(`GET /dana/chats/${id}/experience`);
			if (options.slowExperience)
				await new Promise((resolve) => setTimeout(resolve, options.slowExperience));
			const agent = id === PRIMARY || id === WORK || mock.channels.some((c) => c.chat_id === id);
			return json(route, { experience: agent ? 'agent' : 'chat' });
		}
	);
	if (options.history) {
		const listed = [
			{ id: REGULAR, title: 'Travel', updated_at: NOW, created_at: NOW - 3600, last_read_at: NOW }
		];
		await page.route(
			(url) => url.pathname === '/api/v1/chats/' || url.pathname === '/api/v1/chats/list',
			(route) =>
				json(route, new URL(route.request().url()).searchParams.get('page') === '1' ? listed : [])
		);
	}

	// Workflows: stateful, so a pause shows up in the next list.
	await page.route(
		(url) => url.pathname.startsWith('/api/v1/dana/workflows'),
		(route) => {
			const request = route.request();
			const url = new URL(request.url());
			const path = url.pathname.replace('/api/v1/dana', '');
			mock.calls.push(`${request.method()} ${path}${url.search}`);
			const match = /^\/workflows\/([^/]+)\/(pause|resume|run|stop|runs)$/.exec(path);
			if (!match) {
				const status = url.searchParams.get('status') ?? 'all';
				return json(
					route,
					mock.workflows.filter((w) => status === 'all' || w.status === status)
				);
			}
			const [, id, action] = match;
			const target = mock.workflows.find((w) => w.id === id);
			if (!target) return json(route, { detail: 'Not found' }, 404);
			if (action === 'runs')
				return json(route, [
					target.last_run,
					{
						id: 'run-0',
						status: 'error',
						error: 'The news site did not answer.',
						chat_id: 'run-chat-0',
						created_at: NOW - 3600 * 43,
						summary: '',
						delivery: { card_status: 'posted', push_status: 'failed' }
					}
				]);
			if (action === 'pause') target.status = 'paused';
			if (action === 'resume') target.status = 'active';
			if (action === 'stop') target.status = 'ended';
			return json(route, target);
		}
	);

	return mock;
};

/** Waits for the shell and the agent to load. */
export const ready = async (page: Page) => {
	await page.waitForFunction(
		() => !!document.querySelector('#sidebar-new-chat-button, #sidebar-toggle-button')
	);
};
