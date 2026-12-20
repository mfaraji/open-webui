// The "+" menu of the agent's composer: only ways of giving it context. Chat keeps its own menu.
// Labels are literal keys so the i18n parser sees them.

export type AgentMenuId =
	| 'upload'
	| 'library'
	| 'webpage'
	| 'capture'
	| 'chats'
	| 'knowledge'
	| 'files';

export type AgentMenuItem =
	| { id: AgentMenuId; label: string; tab: string | null }
	| { id: 'divider' };

/** What this person and this admin's setup offer (each already combines permission and visibility). */
export type AgentMenuAvailability = {
	library: boolean;
	webpage: boolean;
	capture: boolean;
	chats: boolean;
	knowledge: boolean;
	files: boolean;
};

type Translate = (key: string) => string;

export const agentMenuItems = (available: AgentMenuAvailability, t: Translate): AgentMenuItem[] => {
	const own: AgentMenuItem[] = [{ id: 'upload', label: t('Upload files or photos'), tab: null }];
	if (available.library) own.push({ id: 'library', label: t('Add from Library'), tab: 'library' });
	if (available.webpage) own.push({ id: 'webpage', label: t('Attach webpage'), tab: null });
	if (available.capture) own.push({ id: 'capture', label: t('Capture'), tab: 'capture' });

	const earlier: AgentMenuItem[] = [];
	if (available.chats) earlier.push({ id: 'chats', label: t('Reference conversation'), tab: 'chats' });
	if (available.knowledge) earlier.push({ id: 'knowledge', label: t('Knowledge base'), tab: 'knowledge' });
	if (available.files) earlier.push({ id: 'files', label: t('Previous uploads'), tab: 'files' });

	return earlier.length ? [...own, { id: 'divider' }, ...earlier] : own;
};

/** The composer's placeholder in the agent: asks the agent by name. */
export const agentPlaceholder = (name: string | null | undefined, t: (key: string, o?: Record<string, unknown>) => string) =>
	t('Ask {{name}} anything or delegate work…', { name: name?.trim() || t('Dana') });
