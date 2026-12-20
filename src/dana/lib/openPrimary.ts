import { danaToken } from '$dana/lib/auth';
import { goto } from '$app/navigation';
import { mobile, showSidebar } from '$lib/stores';
import { get } from 'svelte/store';

import { ensurePrimaryChat } from '$dana/lib/apis/dana';
import { prefillComposer } from '$dana/lib/stores/composerPrefill';

/**
 * Opens the agent's primary conversation (creating or repairing it first) and returns its chat id.
 * `prefill` puts text in its composer; on phones the drawer is closed first.
 */
export const openPrimaryConversation = async (
	options: {
		prefill?: string;
		/** Send the prefilled text as the person's message instead of leaving it in the composer. */
		send?: boolean;
		closeDrawer?: boolean;
		replaceState?: boolean;
	} = {}
): Promise<string> => {
	const { chat_id } = await ensurePrimaryChat(danaToken());
	if (options.prefill) prefillComposer(chat_id, options.prefill, options.send);
	if (options.closeDrawer !== false && get(mobile)) showSidebar.set(false);
	await goto(`/c/${chat_id}`, { replaceState: options.replaceState });
	return chat_id;
};

/**
 * Switches to the agent: back to the last of its conversations or pages this session, else its
 * Overview (the landing page; the main conversation is one tap away).
 */
export const openAgentExperience = async (): Promise<void> => {
	const { experienceOptions } = await import('$dana/lib/stores/activeExperience');
	const { agentEntryTarget, lastAgentDestination } = await import('$dana/lib/stores/phoneNav');
	const target = agentEntryTarget(get(lastAgentDestination), get(experienceOptions));
	if (get(mobile)) showSidebar.set(false);
	await goto(target);
};
