import { describe, expect, it } from 'vitest';

import type { DanaAgent } from '$dana/lib/apis/dana';
import {
	buildAgentUpdate,
	defaultModelName,
	formFromAgent,
	isDirty,
	modelUnavailable
} from './agentSettings';

const agent = (patch: Partial<DanaAgent> = {}): DanaAgent => ({
	available: true,
	name: 'Sara',
	base_model_id: null,
	effective_base_model_id: 'm1',
	default_base_model_id: 'm1',
	personality: null,
	instructions: null,
	primary_chat_id: null,
	models: [
		{ id: 'm1', name: 'Model One' },
		{ id: 'm2', name: 'Model Two' }
	],
	limits: { name: 40, personality: 2000, instructions: 4000 },
	...patch
});

describe('buildAgentUpdate', () => {
	it('sends nothing when nothing changed', () => {
		const saved = agent();
		expect(buildAgentUpdate(formFromAgent(saved), saved)).toEqual({});
		expect(isDirty(formFromAgent(saved), saved)).toBe(false);
	});

	it('sends only the changed fields, trimmed', () => {
		const saved = agent();
		const form = { ...formFromAgent(saved), name: ' Mina ', baseModelId: 'm2' };
		expect(buildAgentUpdate(form, saved)).toEqual({ name: 'Mina', base_model_id: 'm2' });
	});

	it('clears a field with null (empty model means the default)', () => {
		const saved = agent({ base_model_id: 'm2', personality: 'Calm' });
		const form = { ...formFromAgent(saved), name: '  ', baseModelId: '', personality: '' };
		expect(buildAgentUpdate(form, saved)).toEqual({
			name: null,
			base_model_id: null,
			personality: null
		});
	});

	it('ignores whitespace-only differences', () => {
		const saved = agent({ instructions: 'Be brief' });
		expect(
			buildAgentUpdate({ ...formFromAgent(saved), instructions: 'Be brief \n' }, saved)
		).toEqual({});
	});

	it('starts from empty values without an agent', () => {
		expect(formFromAgent(null)).toEqual({
			name: '',
			baseModelId: '',
			personality: '',
			instructions: ''
		});
	});
});

describe('modelUnavailable', () => {
	it('is true only when a chosen model is no longer the effective one', () => {
		expect(modelUnavailable(agent())).toBe(false);
		expect(modelUnavailable(agent({ base_model_id: 'm2', effective_base_model_id: 'm2' }))).toBe(
			false
		);
		expect(modelUnavailable(agent({ base_model_id: 'gone', effective_base_model_id: 'm1' }))).toBe(
			true
		);
		expect(modelUnavailable(null)).toBe(false);
	});
});

describe('defaultModelName', () => {
	it('names the default model, else shows its id', () => {
		expect(defaultModelName(agent())).toBe('Model One');
		expect(defaultModelName(agent({ default_base_model_id: 'x' }))).toBe('x');
		expect(defaultModelName(agent({ default_base_model_id: null }))).toBe('');
	});
});
