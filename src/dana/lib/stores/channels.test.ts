import { describe, expect, it, vi } from 'vitest';

import type { DanaChannel } from '$dana/lib/apis/dana';
import * as api from '$dana/lib/apis/dana';
import {
	activeChannels,
	archivedChannels,
	channelNameProblem,
	channelOfChat,
	ensureEverythingChannel,
	withDisplayNames
} from '$dana/lib/stores/channels';
import { activePhoneTab } from '$dana/lib/stores/phoneNav';

const channel = (id: string, name: string, archived = false): DanaChannel => ({
	id,
	name,
	chat_id: `chat-${id}`,
	archived,
	ongoing_work: 0,
	created_at: 0,
	updated_at: 0
});

const list = [channel('a', 'Fitness'), channel('b', 'سفر'), channel('c', 'Old', true)];

describe('channel lists', () => {
	it('splits active and archived, keeping their order', () => {
		expect(activeChannels(list).map((c) => c.name)).toEqual(['Fitness', 'سفر']);
		expect(archivedChannels(list).map((c) => c.name)).toEqual(['Old']);
		expect(activeChannels(null)).toEqual([]);
	});

	it('finds the channel of a chat, archived ones too', () => {
		expect(channelOfChat(list, 'chat-b')?.name).toBe('سفر');
		expect(channelOfChat(list, 'chat-c')?.name).toBe('Old');
		expect(channelOfChat(list, 'main')).toBeNull();
		expect(channelOfChat(list, null)).toBeNull();
	});
});

describe('channelNameProblem', () => {
	it('accepts a short new name, Persian included', () => {
		expect(channelNameProblem('Cooking', list)).toBeNull();
		expect(channelNameProblem('  #ورزش ', list)).toBeNull();
	});

	it('refuses empty, long, unsafe and duplicate names', () => {
		expect(channelNameProblem('   ', list)).toBe('A channel needs a name');
		expect(channelNameProblem('#', list)).toBe('A channel needs a name');
		expect(channelNameProblem('x'.repeat(61), list)).toBe('Keep the channel name short');
		expect(channelNameProblem('a{b}', list)).toBe('A channel name cannot contain < > { }');
		expect(channelNameProblem('fitness', list)).toBe('There is already a channel with this name');
		expect(channelNameProblem('#Fitness!', list)).toBe('There is already a channel with this name');
		expect(channelNameProblem('old', list)).toBe('There is already a channel with this name');
	});

	it('lets a channel keep its own name when renamed', () => {
		expect(channelNameProblem('FITNESS', list, 'a')).toBeNull();
	});
});

describe('agent navigation for channels', () => {
	it('counts a channel as the agent before its chat has loaded', () => {
		const ids = new Set(list.map((c) => c.chat_id));
		expect(activePhoneTab('/c/chat-a', { channelChatIds: ids })).toBe('agent');
		expect(activePhoneTab('/c/other', { channelChatIds: ids })).toBe('chat');
		expect(activePhoneTab('/c/other', { channelChatIds: ids, isDana: true })).toBe('agent');
	});
});


describe('ensureEverythingChannel', () => {
	const made = { ...channel('e', 'Everything'), default: true };

	it('asks the server for the channel only when the list was read and has none', async () => {
		const ensure = vi.spyOn(api, 'ensureDefaultChannel').mockResolvedValue(made);
		vi.spyOn(api, 'listChannels').mockResolvedValue([...list, made]);
		await ensureEverythingChannel(null, 'Everything');
		await ensureEverythingChannel([...list, made], 'Everything');
		expect(ensure).not.toHaveBeenCalled();
		await ensureEverythingChannel(list, 'Everything');
		expect(ensure).toHaveBeenCalledTimes(1);
		expect(ensure.mock.calls[0][1]).toBe('Everything');
	});

	it('never asks twice at once, and a failure leaves the sidebar as it was', async () => {
		let release: (value: DanaChannel) => void = () => {};
		const ensure = vi
			.spyOn(api, 'ensureDefaultChannel')
			.mockReset()
			.mockImplementation(() => new Promise<DanaChannel>((resolve) => (release = resolve)));
		vi.spyOn(api, 'listChannels').mockResolvedValue(list);
		const first = ensureEverythingChannel(list, 'Everything');
		const second = ensureEverythingChannel(list, 'Everything');
		expect(ensure).toHaveBeenCalledTimes(1);
		release(made);
		await Promise.all([first, second]);
		ensure.mockRejectedValueOnce(new Error('offline'));
		await expect(ensureEverythingChannel(list, 'Everything')).resolves.toBeUndefined();
	});
});

describe('withDisplayNames', () => {
	it('shows the default channel under its old stored name as General, leaving the rest alone', () => {
		const shown = withDisplayNames(
			[
				{ ...channel('e', 'Everything'), default: true },
				{ ...channel('f', 'همه‌چیز'), default: true },
				{ ...channel('g', 'Everything (Dana)'), default: true },
				channel('h', 'Everything'), // a person's own channel with that name is not the default
				{ ...channel('i', 'Trips'), default: true }
			],
			'General'
		);
		expect(shown.map((c) => c.name)).toEqual(['General', 'General', 'General', 'Everything', 'Trips']);
	});
});
