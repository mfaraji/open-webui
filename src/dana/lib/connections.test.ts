import { describe, expect, it } from 'vitest';
import type { ConnectionApp, ConnectionTool } from '$dana/lib/apis/danaConnections';
import { defaultMode, groupTools, hasOwnSignIn, withClassMode, modesFor, oauthServerId, toolNote, withToolMode } from './connections';

const tool = (over: Partial<ConnectionTool>): ConnectionTool => ({
	name: 'x',
	description: '',
	kind: 'change',
	marked: false,
	mode: 'ask',
	custom: false,
	...over
});
const app = (tools: ConnectionTool[] | null): ConnectionApp => ({
	id: 'tg',
	name: 'Telegram',
	description: '',
	connected: true,
	auth_type: 'none',
	read: 'allow',
	change: 'ask',
	tools
});

describe('connections and permissions', () => {
	it('offers only the modes the server accepts', () => {
		expect(modesFor('change')).toEqual(['ask', 'never']);
		expect(modesFor('read')).toEqual(['allow', 'ask', 'never']);
		expect(modesFor('tool')).toEqual(['allow', 'ask', 'never']);
		expect(modesFor('web_search')).toEqual(['allow', 'never']);
	});

	it('defaults reads to allowed and changes to asking', () => {
		expect(defaultMode({ kind: 'read' })).toBe('allow');
		expect(defaultMode({ kind: 'change' })).toBe('ask');
	});

	it('says why an unmarked tool asks first', () => {
		const t = (k: string) => k;
		expect(toolNote(tool({ marked: true, kind: 'read' }), t)).toMatch(/only reads/);
		expect(toolNote(tool({}), t)).toMatch(/asks first/);
	});

	it('groups reading before changes and copes with an unreachable app', () => {
		const grouped = groupTools([tool({ name: 'a', kind: 'read' }), tool({ name: 'b' })]);
		expect(grouped.read.map((x) => x.name)).toEqual(['a']);
		expect(grouped.change.map((x) => x.name)).toEqual(['b']);
		expect(groupTools(null)).toEqual({ read: [], change: [] });
	});

	it('updates one tool and puts it back to its default', () => {
		const apps = [app([tool({ name: 'send' }), tool({ name: 'other' })])];
		const allowed = withToolMode(apps, 'tg', 'send', 'allow');
		expect(allowed[0].tools?.map((x) => [x.name, x.mode, x.custom])).toEqual([
			['send', 'allow', true],
			['other', 'ask', false]
		]);
		expect(withToolMode(allowed, 'tg', 'send', null)[0].tools?.[0]).toMatchObject({ mode: 'ask', custom: false });
		expect(withToolMode(apps, 'nope', 'send', 'never')).toEqual(apps);
	});

	it('moves tools that follow their kind and leaves the ones set one by one', () => {
		const apps = [app([tool({ name: 'a', kind: 'read', mode: 'allow' }), tool({ name: 'b', kind: 'read', mode: 'allow', custom: true }), tool({ name: 'c' })])];
		const moved = withClassMode(apps, 'tg', 'read', 'never')[0];
		expect(moved.read).toBe('never');
		expect(moved.tools?.map((x) => x.mode)).toEqual(['never', 'allow', 'ask']);
	});

	it('connects only apps with a sign-in of their own', () => {
		expect(hasOwnSignIn({ auth_type: 'oauth_2.1' })).toBe(true);
		expect(hasOwnSignIn({ auth_type: 'system_oauth' })).toBe(false);
		expect(hasOwnSignIn({ auth_type: 'none' })).toBe(false);
		expect(oauthServerId('a:b:c')).toBe('c');
	});
});
