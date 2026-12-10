/**
 * The experience on screen (Chat or the personal agent), shared by the sidebar, the phone tab bar and
 * the agent's shortcut, and the memory of the last place in each so switching returns there.
 */
import { derived, get } from 'svelte/store';

import { page } from '$app/stores';
import { danaAgent, danaAgentSettled, openChatIsDana } from '$dana/lib/stores/agent';
import { channelChatIds } from '$dana/lib/stores/channels';
import { classifyChat, knownExperiences } from '$dana/lib/stores/chatClassification';
import {
	experienceOfPath,
	lastAgentDestination,
	lastRegularChat,
	settledExperience,
	type ExperienceOptions,
	type PhoneTab
} from '$dana/lib/stores/phoneNav';

export const experienceOptions = derived(
	[danaAgent, openChatIsDana, channelChatIds, knownExperiences],
	([$agent, $isDana, $channels, $known]): ExperienceOptions => ({
		isDana: $isDana,
		primaryChatId: $agent?.primary_chat_id,
		channelChatIds: $channels,
		known: $known
	})
);

/**
 * 'agent' while the agent (its conversations, channels or pages) is open and the person has one,
 * 'chat' otherwise, and null while that is not known yet (the agent or the conversation's
 * classification is still loading): experience-specific navigation waits rather than guessing.
 */
export const activeExperience = derived(
	[page, danaAgent, danaAgentSettled, experienceOptions],
	([$page, $agent, $settled, options]): PhoneTab | null =>
		settledExperience($page.url.pathname, options, {
			settled: $settled,
			available: !!$agent?.available
		})
);

/**
 * Keeps the last place in each experience up to date and asks the server about chats it does not know
 * yet. A chat is only remembered once its experience is certain, so the agent's conversations never
 * become Chat's last place and the other way round. Returns the unsubscribe function.
 */
export const trackDestinations = (): (() => void) =>
	derived([page, danaAgent, experienceOptions], (values) => values).subscribe(
		([$page, $agent, options]) => {
			if (!$agent?.available) return;
			const path = $page.url.pathname;
			const experience = experienceOfPath(path, options);
			if (experience === 'agent') {
				if (get(lastAgentDestination) !== path) lastAgentDestination.set(path);
			} else if (experience === 'chat') {
				if (get(lastRegularChat) !== path) lastRegularChat.set(path);
			} else if (
				path.startsWith('/c/') &&
				path.length > 3 &&
				options.known?.[path.slice(3)] === undefined
			) {
				// Asked once per visit: a failed answer (null) falls back to the chat's look, not a retry loop.
				void classifyChat(path.slice(3));
			}
		}
	);
