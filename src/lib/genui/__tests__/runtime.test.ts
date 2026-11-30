import { get } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';

import { DEFAULT_POLICY } from '../protocol/policy';
import type { GenUIPolicy, JsonValue } from '../protocol/types';
import { validateSpec } from '../protocol/validate';
import { createRuntime, verbatim, type ConfirmRequest, type GenUIHost } from '../runtime';

const SPEC = {
	v: 1,
	state: { city: 'Tabriz', view: 'a' },
	actions: {
		fill: { type: 'prompt', text: 'Forecast for {{city}}' },
		send: { type: 'prompt', text: 'Alerts for {{city}}', send: true },
		careful: { type: 'prompt', text: 'Cancel my booking', send: true, confirm: 'Cancel the booking?' },
		view: { type: 'setState', key: 'view', value: 'b' },
		reset: { type: 'reset' },
		open: { type: 'link', url: 'https://docs.example.com/x' },
		other: { type: 'link', url: 'https://elsewhere.net/' },
		copy: { type: 'copy', text: 'Copied {{city}}' },
		risky: { type: 'setState', key: 'view', value: 'c', confirm: 'Really?' }
	},
	root: { type: 'text', value: 'x' }
};

const setup = (options: { policy?: Partial<GenUIPolicy>; interactive?: boolean; confirmAnswer?: boolean } = {}) => {
	const policy: GenUIPolicy = {
		...DEFAULT_POLICY,
		...options.policy,
		actions: { ...DEFAULT_POLICY.actions, ...options.policy?.actions },
		resources: { ...DEFAULT_POLICY.resources, ...options.policy?.resources }
	};
	const spec = validateSpec(SPEC as unknown as JsonValue, policy).spec!;
	const host: GenUIHost = {
		t: (key) => key,
		locale: () => 'en-US',
		fillPrompt: vi.fn(),
		submitPrompt: vi.fn(),
		copy: vi.fn(async () => {}),
		notify: vi.fn(),
		openUrl: vi.fn(),
		components: {}
	};
	const requests: ConfirmRequest[] = [];
	const confirm = vi.fn(async (request: ConfirmRequest) => {
		requests.push(request);
		return options.confirmAnswer ?? true;
	});
	const rt = createRuntime({ spec, policy, host, tools: [], interactive: options.interactive ?? true, Node: null, confirm });
	return { rt, host, confirm, requests };
};

describe('prompt actions', () => {
	it('fill the composer by default and never send', async () => {
		const { rt, host, confirm } = setup();
		await rt.run('fill');
		await rt.run('send');
		expect(host.fillPrompt).toHaveBeenNthCalledWith(1, 'Forecast for Tabriz');
		expect(host.fillPrompt).toHaveBeenNthCalledWith(2, 'Alerts for Tabriz');
		expect(host.submitPrompt).not.toHaveBeenCalled();
		expect(confirm).not.toHaveBeenCalled();
	});

	it('send only after confirming the exact text when the admin allows sending', async () => {
		const { rt, host, requests } = setup({ policy: { actions: { ...DEFAULT_POLICY.actions, prompt: 'fill_or_send' } } });
		await rt.run('send');
		expect(requests[0].message).toBe(verbatim('Alerts for Tabriz'));
		expect(host.submitPrompt).toHaveBeenCalledWith('Alerts for Tabriz');
	});

	it('do nothing when the user declines', async () => {
		const { rt, host } = setup({ policy: { actions: { ...DEFAULT_POLICY.actions, prompt: 'fill_or_send' } }, confirmAnswer: false });
		await rt.run('careful');
		expect(host.submitPrompt).not.toHaveBeenCalled();
		expect(host.fillPrompt).not.toHaveBeenCalled();
	});

	it('use the model-provided confirmation title for sensitive sends', async () => {
		const { rt, requests } = setup({ policy: { actions: { ...DEFAULT_POLICY.actions, prompt: 'fill_or_send' } } });
		await rt.run('careful');
		expect(requests).toHaveLength(1);
		expect(requests[0].title).toBe('Cancel the booking?');
	});

	it('are unavailable in read-only views', async () => {
		const { rt, host } = setup({ interactive: false });
		expect(rt.canRun('fill')).toBe(false);
		await rt.run('fill');
		expect(host.fillPrompt).not.toHaveBeenCalled();
	});
});

describe('state actions', () => {
	it('set and reset local state, also in read-only views', async () => {
		const { rt } = setup({ interactive: false });
		await rt.run('view');
		expect(get(rt.state).view).toBe('b');
		await rt.run('reset');
		expect(get(rt.state)).toEqual({ city: 'Tabriz', view: 'a' });
	});

	it('honour a confirm prompt on non-prompt actions', async () => {
		const { rt, confirm } = setup({ confirmAnswer: false });
		await rt.run('risky');
		expect(confirm).toHaveBeenCalledOnce();
		expect(get(rt.state).view).toBe('a');
	});

	it('ignore unknown actions', async () => {
		const { rt } = setup();
		expect(rt.canRun('missing')).toBe(false);
		await expect(rt.run('missing')).resolves.toBeUndefined();
	});
});

describe('links and resources', () => {
	it('confirm external links by default, skipping allowlisted domains', async () => {
		const { rt, host, confirm } = setup({ policy: { resources: { images: 'https', domains: ['example.com'] } } });
		await rt.run('open');
		expect(confirm).not.toHaveBeenCalled();
		expect(host.openUrl).toHaveBeenCalledWith('https://docs.example.com/x');
		await rt.run('other');
		expect(confirm).toHaveBeenCalledOnce();
	});

	it('block non-allowlisted links in allowlist mode', async () => {
		const { rt, host } = setup({ policy: { actions: { ...DEFAULT_POLICY.actions, link: 'allowlist' }, resources: { images: 'https', domains: ['example.com'] } } });
		await rt.run('other');
		expect(host.openUrl).not.toHaveBeenCalled();
		expect(host.notify).toHaveBeenCalled();
	});

	it('drop link actions entirely when links are off', () => {
		const { rt } = setup({ policy: { actions: { ...DEFAULT_POLICY.actions, link: 'off' } } });
		expect(rt.spec.actions.open).toBeUndefined();
	});

	it('apply the image policy', () => {
		expect(setup().rt.imageAllowed('https://img.example.com/a.png')).toBe(true);
		expect(setup().rt.imageAllowed('http://img.example.com/a.png')).toBe(false);
		const off = setup({ policy: { resources: { images: 'off', domains: [] } } }).rt;
		expect(off.imageAllowed('data:image/png;base64,AAAA')).toBe(false);
		const allow = setup({ policy: { resources: { images: 'allowlist', domains: ['example.com'] } } }).rt;
		expect(allow.imageAllowed('https://cdn.example.com/a.png')).toBe(true);
		expect(allow.imageAllowed('https://tracker.net/a.png')).toBe(false);
	});

	it('copy interpolated text', async () => {
		const { rt, host } = setup();
		await rt.run('copy');
		expect(host.copy).toHaveBeenCalledWith('Copied Tabriz');
	});
});

describe('tool requests', () => {
	const TOOL_SPEC = {
		v: 1,
		state: { city: 'Tabriz', days: 3 },
		actions: {
			refresh: { type: 'tool', tool: 'get_forecast', args: { city: '{{city}}', days: '{{days}}', note: 'for {{city}}' }, text: 'Refresh the forecast' },
			sendRefresh: { type: 'tool', tool: 'get_forecast', args: { city: '{{city}}' }, text: 'Refresh', send: true }
		},
		root: { type: 'text', value: 'x' }
	};

	const build = (policy: Partial<GenUIPolicy['actions']> = {}, interactive = true) => {
		const merged: GenUIPolicy = { ...DEFAULT_POLICY, actions: { ...DEFAULT_POLICY.actions, ...policy } };
		const spec = validateSpec(TOOL_SPEC as unknown as JsonValue, merged).spec!;
		const host: GenUIHost = {
			t: (key) => key,
			locale: () => 'en-US',
			fillPrompt: vi.fn(),
			submitPrompt: vi.fn(),
			copy: vi.fn(async () => {}),
			notify: vi.fn(),
			openUrl: vi.fn(),
			components: {}
		};
		const confirm = vi.fn(async () => true);
		return { spec, host, confirm, rt: createRuntime({ spec, policy: merged, host, tools: [], interactive, Node: null, confirm }) };
	};

	it('compose a chat message with the tool and typed arguments, filled not sent', async () => {
		const { rt, host, confirm } = build();
		await rt.run('refresh');
		expect(host.fillPrompt).toHaveBeenCalledWith('Refresh the forecast\n\n[tool: get_forecast {"city":"Tabriz","days":3,"note":"for Tabriz"}]');
		expect(host.submitPrompt).not.toHaveBeenCalled();
		expect(confirm).not.toHaveBeenCalled();
	});

	it('send only after confirmation when the admin allows sending', async () => {
		const { rt, host, confirm } = build({ prompt: 'fill_or_send' });
		await rt.run('sendRefresh');
		expect(confirm).toHaveBeenCalledOnce();
		expect(host.submitPrompt).toHaveBeenCalledWith('Refresh\n\n[tool: get_forecast {"city":"Tabriz"}]');
	});

	it('are removed when tool requests or prompts are disabled, and unavailable read-only', () => {
		expect(build({ tools: false }).spec.actions.refresh).toBeUndefined();
		expect(build({ prompt: 'off' }).spec.actions.refresh).toBeUndefined();
		expect(build({}, false).rt.canRun('refresh')).toBe(false);
	});

	it('reject invalid tool names and oversized arguments', () => {
		const bad = validateSpec(
			{ v: 1, actions: { a: { type: 'tool', tool: 'rm -rf', text: 'x' }, b: { type: 'tool', tool: 'ok', text: 'x', args: { blob: 'x'.repeat(5000) } } }, root: { type: 'text', value: 'x' } } as unknown as JsonValue,
			DEFAULT_POLICY
		);
		expect(bad.spec!.actions).toEqual({});
	});
});
