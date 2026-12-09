import { describe, expect, it } from 'vitest';
import { get } from 'svelte/store';
import { capabilitiesFor, chatPickable, chatExperience, experienceCapabilities } from './experience';
import { openChatIsDana } from '$dana/lib/stores/agent';

describe('chat experiences', () => {
	it('keeps every Chat control in Chat and hides them in the agent', () => {
		expect(Object.values(capabilitiesFor('chat')).every(Boolean)).toBe(true);
		expect(Object.values(capabilitiesFor('agent')).some(Boolean)).toBe(false);
	});

	it('follows the open chat', () => {
		openChatIsDana.set(true);
		expect(get(chatExperience)).toBe('agent');
		expect(get(experienceCapabilities).regenerate).toBe(false);
		openChatIsDana.set(false);
		expect(get(chatExperience)).toBe('chat');
		expect(get(experienceCapabilities).modelSelection).toBe(true);
	});

	it('never offers the agent engine as a Chat model', () => {
		expect(chatPickable([{ id: 'dana' }, { id: 'gemini' }]).map((m) => m.id)).toEqual(['gemini']);
		expect(chatPickable(null)).toEqual([]);
	});
});
