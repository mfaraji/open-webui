import { describe, expect, it } from 'vitest';
import { agentMenuItems, agentPlaceholder } from './composerMenu';
import { capabilitiesFor } from './experience';

const t = (key: string) => key;
const all = { library: true, webpage: true, capture: true, chats: true, knowledge: true, files: true };

describe('the agent plus menu', () => {
	it('only gives context, in the owner order, with one divider', () => {
		expect(agentMenuItems(all, t).map((item) => (item.id === 'divider' ? '---' : (item as any).label))).toEqual([
			'Upload files or photos',
			'Add from Library',
			'Attach webpage',
			'Capture',
			'---',
			'Reference conversation',
			'Knowledge base',
			'Previous uploads'
		]);
	});

	it('has no tools, machine, model or connected-apps entries', () => {
		const text = JSON.stringify(agentMenuItems(all, t));
		for (const word of ['Tool', 'Machine', 'Model', 'Connected', 'Integrations', 'Generative', 'Code']) {
			expect(text).not.toContain(word);
		}
	});

	it('drops what is not offered and the divider with its group', () => {
		const none = { library: false, webpage: false, capture: false, chats: false, knowledge: false, files: false };
		expect(agentMenuItems(none, t).map((i) => i.id)).toEqual(['upload']);
		expect(agentMenuItems({ ...none, chats: true }, t).map((i) => i.id)).toEqual(['upload', 'divider', 'chats']);
		expect(agentMenuItems({ ...all, chats: false, knowledge: false, files: false }, t).some((i) => i.id === 'divider')).toBe(false);
	});

	it('opens internal lists through the existing tabs', () => {
		const tabs = Object.fromEntries(agentMenuItems(all, t).map((i) => [i.id, (i as any).tab]));
		expect(tabs).toMatchObject({ library: 'library', capture: 'capture', chats: 'chats', knowledge: 'knowledge', files: 'files', upload: null, webpage: null });
	});

	it('asks the agent by its own name, or Dana', () => {
		const tr = (key: string, o?: Record<string, unknown>) => (o?.name ? `${key}|${o.name}` : key);
		expect(agentPlaceholder('Sam', tr)).toBe('Ask {{name}} anything or delegate work…|Sam');
		expect(agentPlaceholder(null, tr)).toBe('Ask {{name}} anything or delegate work…|Dana');
	});

	it('hides the Chat-only composer controls in the agent and keeps them in Chat', () => {
		for (const key of ['toolPicker', 'machinePicker', 'modelControls', 'approvalModePicker'] as const) {
			expect(capabilitiesFor('agent')[key]).toBe(false);
			expect(capabilitiesFor('chat')[key]).toBe(true);
		}
	});
});
