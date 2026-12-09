import { describe, expect, it } from 'vitest';

import type { DanaTask } from '$dana/lib/apis/dana';
import { TASK_TITLE_MAX, cleanTaskTitle, splitTasks } from '$dana/lib/tasksFormat';

const task = (id: string, extra: Partial<DanaTask> = {}): DanaTask => ({
	id,
	title: id,
	notes: null,
	status: 'open',
	due_at: null,
	source_chat_id: null,
	proposal_id: null,
	completed_at: null,
	created_at: 1,
	updated_at: 1,
	...extra
});

describe('splitTasks', () => {
	it('puts open tasks by due date, undated last, newest first among equals', () => {
		const { open } = splitTasks([
			task('none-old', { created_at: 1 }),
			task('late', { due_at: 300 }),
			task('none-new', { created_at: 9 }),
			task('soon', { due_at: 100 })
		]);
		expect(open.map((item) => item.id)).toEqual(['soon', 'late', 'none-new', 'none-old']);
	});

	it('keeps done and cancelled tasks together, latest finished first', () => {
		const { open, closed } = splitTasks([
			task('a', { status: 'done', completed_at: 10 }),
			task('b', { status: 'cancelled', completed_at: null, updated_at: 30 }),
			task('c', { status: 'done', completed_at: 20 }),
			task('d')
		]);
		expect(open.map((item) => item.id)).toEqual(['d']);
		expect(closed.map((item) => item.id)).toEqual(['b', 'c', 'a']);
	});

	it('does not change its input', () => {
		const input = [task('x', { due_at: 2 }), task('y', { due_at: 1 })];
		splitTasks(input);
		expect(input.map((item) => item.id)).toEqual(['x', 'y']);
	});
});

describe('cleanTaskTitle', () => {
	it('trims and rejects empty or too long titles', () => {
		expect(cleanTaskTitle('  Call Sara  ')).toBe('Call Sara');
		expect(cleanTaskTitle('   ')).toBeNull();
		expect(cleanTaskTitle(null)).toBeNull();
		expect(cleanTaskTitle('x'.repeat(TASK_TITLE_MAX))).toHaveLength(TASK_TITLE_MAX);
		expect(cleanTaskTitle('x'.repeat(TASK_TITLE_MAX + 1))).toBeNull();
	});
});
