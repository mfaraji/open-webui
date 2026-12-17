// The troubleshooting blocks: ranked causes and follow-up questions (catalog_v1.json).
import { describe, expect, it, vi } from 'vitest';

import { composeAnswers, normalizeQuestions, type Question } from '../protocol/answers';
import { DEFAULT_POLICY } from '../protocol/policy';
import { projectSpec } from '../protocol/projection';
import type { GenUIPolicy, JsonValue } from '../protocol/types';
import { validateSpec } from '../protocol/validate';
import { createRuntime, type GenUIHost } from '../runtime';

const NOT_SURE = 'مطمئن نیستم';

export const CAR = {
	v: 1,
	title: 'علت‌های احتمالی صدای جلوبندی',
	root: {
		type: 'stack',
		children: [
			{
				type: 'causes',
				items: [
					{
						title: 'میل موج‌گیر و بوش‌های آن',
						detail: 'روی دست‌اندازهای موج‌دار بیشترین تق‌تق را می‌دهد.',
						sign: 'صدا با پیچیدن فرمان تغییر نمی‌کند.',
						image: 'https://img.example.com/sway-bar-link.jpg',
						alt: 'میل موج‌گیر فرسوده'
					},
					{ title: 'سیبک‌ها', detail: 'سیبک فرسوده لقی ایجاد می‌کند.', image: 'http://insecure.example.com/x.jpg' }
				]
			},
			{
				type: 'questions',
				submitLabel: 'ارسال پاسخ‌ها',
				items: [
					{ id: 'car', label: 'خودرو، مدل و سال؟', kind: 'text', placeholder: 'مثلاً Toyota RAV4 2026' },
					{
						id: 'side',
						label: 'صدا از کدام سمت است؟',
						kind: 'choice',
						options: ['چپ', 'راست', 'هر دو', NOT_SURE]
					},
					{ id: 'turn', label: 'با پیچیدن یا ترمز تغییر می‌کند؟', kind: 'choice', options: [] },
					{ id: 'car', label: 'duplicate', kind: 'text' }
				]
			}
		]
	}
};

const policy = (patch: Partial<GenUIPolicy['actions']> = {}): GenUIPolicy => ({
	...DEFAULT_POLICY,
	actions: { ...DEFAULT_POLICY.actions, ...patch }
});

describe('causes and questions validation', () => {
	it('keeps the causes, drops an http image and keeps the questions', () => {
		const result = validateSpec(CAR as unknown as JsonValue, policy());
		expect(result.ok).toBe(true);
		const [causes, questions] = result.spec!.root.children!;
		const items = causes.items as Record<string, unknown>[];
		expect(items).toHaveLength(2);
		expect(items[0].image).toBe('https://img.example.com/sway-bar-link.jpg');
		expect(items[1].image).toBeUndefined();
		expect(questions.type).toBe('questions');
		const options = (questions.items as Question[])[1].options!;
		expect(options.map((option) => option.label)).toContain(NOT_SURE);
	});

	it('drops a cause without its required detail and questions when forms are off', () => {
		const raw = structuredClone(CAR);
		(raw.root.children[0].items as Record<string, unknown>[]).push({ title: 'no detail' });
		const result = validateSpec(raw as unknown as JsonValue, policy({ forms: false }));
		const children = result.spec!.root.children!;
		expect((children[0].items as unknown[]).length).toBe(2);
		expect(children.some((child) => child.type === 'questions')).toBe(false);
	});

	it('projects to readable Markdown without JSON', () => {
		const spec = validateSpec(CAR as unknown as JsonValue, policy()).spec!;
		const text = projectSpec(spec, { state: {}, data: {}, tools: [], policy: policy() }, 'fa-IR');
		expect(text).toContain('1. **میل موج‌گیر و بوش‌های آن** — روی دست‌اندازهای موج‌دار');
		expect(text).toContain('   صدا با پیچیدن فرمان تغییر نمی‌کند.');
		expect(text).toContain(`- صدا از کدام سمت است؟ (چپ / راست / هر دو / ${NOT_SURE})`);
		expect(text).not.toMatch(/[{}]|"type"/);
	});
});

describe('answers', () => {
	const questions = normalizeQuestions([
		{ id: 'car', label: 'خودرو، مدل و سال؟', kind: 'text' },
		{ id: 'side', label: 'صدا از کدام سمت است؟', kind: 'choice', options: [{ label: 'سمت راست', value: 'right' }] },
		{ id: 'turn', label: 'With braking:', kind: 'choice', options: [] },
		{ id: 'car', label: 'duplicate', kind: 'text' }
	]);

	it('keeps the first of duplicate ids and turns an empty choice into text', () => {
		expect(questions.map((question) => question.id)).toEqual(['car', 'side', 'turn']);
		expect(questions[2].kind).toBe('text');
	});

	it('sends one line per answered question, with option labels and mixed text intact', () => {
		const text = composeAnswers(questions, { car: ' Toyota RAV4 مدل ۲۰۲۶ ', side: 'right', turn: '' });
		expect(text).toBe('- خودرو، مدل و سال: Toyota RAV4 مدل ۲۰۲۶\n- صدا از کدام سمت است: سمت راست');
	});
});

describe('sending answers', () => {
	const make = (options: { interactive?: boolean; actions?: Partial<GenUIPolicy['actions']>; outcome?: 'sent' | 'busy' | 'failed' } = {}) => {
		const active = policy(options.actions);
		const host: GenUIHost = {
			t: (key) => key,
			locale: () => 'fa-IR',
			fillPrompt: vi.fn(),
			submitPrompt: vi.fn(),
			sendMessage: vi.fn(async () => options.outcome ?? 'sent'),
			copy: vi.fn(async () => {}),
			notify: vi.fn(),
			openUrl: vi.fn(),
			components: {}
		};
		const runtime = createRuntime({
			spec: validateSpec(CAR as unknown as JsonValue, active).spec!,
			policy: active,
			host,
			tools: [],
			interactive: options.interactive ?? true,
			Node: null,
			confirm: async () => true
		});
		return { runtime, host };
	};

	it('sends directly, without confirmation, even when prompts only fill the composer', async () => {
		const { runtime, host } = make({ actions: { prompt: 'fill' } });
		expect(runtime.canSendAnswers()).toBe(true);
		expect(await runtime.sendAnswers('- a: b')).toBe('sent');
		expect(host.sendMessage).toHaveBeenCalledWith('- a: b');
		expect(host.fillPrompt).not.toHaveBeenCalled();
	});

	it('reports busy and failed outcomes so the form keeps its answers', async () => {
		expect(await make({ outcome: 'busy' }).runtime.sendAnswers('x')).toBe('busy');
		expect(await make({ outcome: 'failed' }).runtime.sendAnswers('x')).toBe('failed');
	});

	it('never sends from read-only views or when the admin turned prompts or forms off', async () => {
		for (const options of [{ interactive: false }, { actions: { prompt: 'off' as const } }, { actions: { forms: false } }]) {
			const { runtime, host } = make(options);
			expect(runtime.canSendAnswers()).toBe(false);
			expect(await runtime.sendAnswers('x')).toBe('failed');
			expect(host.sendMessage).not.toHaveBeenCalled();
		}
	});
});
