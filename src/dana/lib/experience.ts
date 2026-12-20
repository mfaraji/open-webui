// The two experiences of the one chat renderer and composer: regular Chat, and the personal
// agent's own conversations. The agent's conversations hide the Chat-only controls; nothing else
// differs on the client (the server decides who may act as the agent).
import { derived } from 'svelte/store';
import { openChatIsDana } from '$dana/lib/stores/agent';

export type ChatExperience = 'chat' | 'agent';

export type ExperienceCapabilities = {
	/** Pick or switch the model of the conversation. */
	modelSelection: boolean;
	/** Ask several models side by side. */
	modelComparison: boolean;
	/** Edit a sent message into a new branch, or move between branches. */
	branching: boolean;
	/** Regenerate or continue a reply. */
	regenerate: boolean;
	/** Suggested follow-up prompts under a reply. */
	followUps: boolean;
	/** Choose tools, skills, filters and per-chat features in the "+" menu (the agent picks its own apps). */
	toolPicker: boolean;
	/** Choose a machine (the agent's browser is the server's call). */
	machinePicker: boolean;
	/** Model parameters and files-as-context controls in the composer toolbar. */
	modelControls: boolean;
	/** Per-chat tool approval mode (the agent's approvals are fixed and kept in its settings). */
	approvalModePicker: boolean;
};

export const capabilitiesFor = (experience: ChatExperience): ExperienceCapabilities => {
	const chat = experience === 'chat';
	return {
		modelSelection: chat,
		modelComparison: chat,
		branching: chat,
		regenerate: chat,
		followUps: chat,
		toolPicker: chat,
		machinePicker: chat,
		modelControls: chat,
		approvalModePicker: chat
	};
};

/** The engine of the personal agent: never offered as a Chat model. */
export const AGENT_ENGINE_ID = 'dana';

/** Model lists for Chat pickers: the agent's engine is left out even if a list still carries it. */
export const chatPickable = <T extends { id?: string }>(models: T[] | null | undefined): T[] =>
	(models ?? []).filter((model) => model?.id !== AGENT_ENGINE_ID);

/** The open conversation's experience (set by the chat navbar from the open chat). */
export const chatExperience = derived(openChatIsDana, ($isAgent): ChatExperience =>
	$isAgent ? 'agent' : 'chat'
);

export const experienceCapabilities = derived(chatExperience, capabilitiesFor);
