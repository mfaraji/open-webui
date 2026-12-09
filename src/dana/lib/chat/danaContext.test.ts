import { describe, expect, it } from 'vitest';
import { isWorking, scopeLabel, splitDanaContext, statusKey, statusLabel } from './danaContext';

const block = (transcript: string, source = 'Trip plan', chat = 'abc-123') =>
	`<dana-context source="${source}" chat="${chat}">\n${transcript}\n</dana-context>`;

describe('splitDanaContext', () => {
	it('separates the instruction from the context block', () => {
		const result = splitDanaContext(`Turn these into tasks\n\n${block('Gemini:\nBook a hotel')}`);
		expect(result.instruction).toBe('Turn these into tasks');
		expect(result.context).toEqual({
			source: 'Trip plan',
			chatId: 'abc-123',
			transcript: 'Gemini:\nBook a hotel',
			raw: block('Gemini:\nBook a hotel')
		});
	});

	it('returns the text untouched when there is no block', () => {
		expect(splitDanaContext('Just a message')).toEqual({
			instruction: 'Just a message',
			context: null
		});
		expect(splitDanaContext('')).toEqual({ instruction: '', context: null });
		expect(splitDanaContext(undefined)).toEqual({ instruction: '', context: null });
	});

	it('tolerates CRLF line endings', () => {
		const text = `Do it\r\n\r\n<dana-context source="S" chat="c1">\r\nline one\r\nline two\r\n</dana-context>\r\n`;
		const result = splitDanaContext(text);
		expect(result.instruction).toBe('Do it');
		expect(result.context?.transcript).toBe('line one\r\nline two');
		expect(result.context?.chatId).toBe('c1');
	});

	it('keeps Persian text and the escaped closing tag inside the transcript', () => {
		const transcript = 'دانا:\nسلام </dana-context >\nادامه';
		const result = splitDanaContext(`این را وظیفه کن\n\n${block(transcript, 'برنامه سفر')}`);
		expect(result.instruction).toBe('این را وظیفه کن');
		expect(result.context?.source).toBe('برنامه سفر');
		expect(result.context?.transcript).toBe(transcript);
	});

	it('handles an empty instruction and an empty source', () => {
		const result = splitDanaContext(block('x', ''));
		expect(result.instruction).toBe('');
		expect(result.context).toMatchObject({ source: '', chatId: 'abc-123', transcript: 'x' });
	});

	it('does not match a block that is not at the end', () => {
		const text = `${block('x')}\n\nand then more text`;
		expect(splitDanaContext(text).context).toBeNull();
	});
});

describe('labels', () => {
	const tr = (key: string, options?: Record<string, unknown>) =>
		key.replace('{{n}}', String(options?.n ?? ''));

	it('maps every status to a key and treats queued and running as working', () => {
		expect(statusKey('needs_approval')).toBe('Needs your approval');
		expect(statusKey('queued')).toBe(statusKey('running'));
		expect(statusKey('failed')).toBe('{{name}} could not finish this');
		expect(isWorking('queued')).toBe(true);
		expect(isWorking('running')).toBe(true);
		expect(isWorking('done')).toBe(false);
		expect(isWorking('needs_approval')).toBe(false);
	});

	it('puts the agent name into the status text', () => {
		const withName = (key: string, options?: Record<string, unknown>) =>
			key.replace('{{name}}', String(options?.name ?? ''));
		expect(statusLabel('running', withName, 'Sara')).toBe('Sara is working…');
		expect(statusLabel('failed', withName, 'دانا')).toBe('دانا could not finish this');
		expect(statusLabel('done', withName, 'Sara')).toBe('Done');
	});

	it('labels the scope chip', () => {
		expect(scopeLabel('reply', 2, tr)).toBe('This reply');
		expect(scopeLabel('conversation', 6, tr)).toBe('Whole conversation · 6 messages');
		expect(scopeLabel('conversation', 6, tr, (n) => `#${n}`)).toBe(
			'Whole conversation · #6 messages'
		);
	});
});
