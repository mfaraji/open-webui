// Pure helpers for the agent settings page.
import type { AgentLimits, AgentUpdate, DanaAgent } from '$dana/lib/apis/dana';

export type AgentForm = {
	name: string;
	/** "" means "use the default model". */
	baseModelId: string;
	personality: string;
	instructions: string;
};

export const DEFAULT_LIMITS: AgentLimits = { name: 40, personality: 2000, instructions: 4000 };

/** The form's starting values for an agent. */
export const formFromAgent = (agent: DanaAgent | null | undefined): AgentForm => ({
	name: agent?.name ?? '',
	baseModelId: agent?.base_model_id ?? '',
	personality: agent?.personality ?? '',
	instructions: agent?.instructions ?? ''
});

const clean = (value: string) => value.trim();

/** Only the fields that differ from the saved agent; a cleared field is sent as null. */
export const buildAgentUpdate = (
	form: AgentForm,
	agent: DanaAgent | null | undefined
): AgentUpdate => {
	const saved = formFromAgent(agent);
	const update: AgentUpdate = {};
	if (clean(form.name) !== clean(saved.name)) update.name = clean(form.name) || null;
	if (form.baseModelId !== saved.baseModelId) update.base_model_id = form.baseModelId || null;
	if (clean(form.personality) !== clean(saved.personality))
		update.personality = clean(form.personality) || null;
	if (clean(form.instructions) !== clean(saved.instructions))
		update.instructions = clean(form.instructions) || null;
	return update;
};

export const isDirty = (form: AgentForm, agent: DanaAgent | null | undefined) =>
	Object.keys(buildAgentUpdate(form, agent)).length > 0;

/** A model was chosen earlier, but the server now uses another one (it is no longer allowed). */
export const modelUnavailable = (agent: DanaAgent | null | undefined): boolean =>
	!!agent?.base_model_id && agent.effective_base_model_id !== agent.base_model_id;

/** Whether a field is over its limit (the counter turns red). */
export const overLimit = (value: string, limit: number) => value.length > limit;

/** The default model's display name for the "Default (…)" option. */
export const defaultModelName = (agent: DanaAgent | null | undefined): string => {
	const id = agent?.default_base_model_id;
	if (!id) return '';
	return agent?.models?.find((model) => model.id === id)?.name || id;
};
