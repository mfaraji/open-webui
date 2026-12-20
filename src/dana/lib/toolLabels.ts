// Labels for the assistant's own tools, so a conversation reads "Proposed changes for your
// approval" and never "propose_actions". Unknown tools (an MCP server's, a user's) are never shown
// as a raw identifier either: `humanToolName` turns the identifier into words.
// Every t() call is a literal key so the i18n parser picks it up.

type Translate = (key: string) => string;
type Labels = [running: string, done: string, failed: string];

export const danaToolLabels = (t: Translate, name: string | undefined | null): Labels | null => {
	switch (name) {
		// Tasks and calendar
		case 'propose_actions':
			return [
				t('Preparing changes for your approval'),
				t('Proposed changes for your approval'),
				t('Failed to prepare changes')
			];
		case 'list_my_tasks':
			return [t('Checking your tasks'), t('Checked your tasks'), t('Failed to check your tasks')];
		case 'update_my_task':
			return [t('Updating a task'), t('Updated a task'), t('Failed to update the task')];
		case 'find_free_slots':
			return [
				t('Finding free time'),
				t('Found free time'),
				t('Failed to find free time')
			];
		case 'delegate_task':
			return [t('Handing off work'), t('Handed off work'), t('Failed to hand off work')];

		// Ongoing work
		case 'create_workflow':
			return [
				t('Setting up ongoing work'),
				t('Set up ongoing work'),
				t('Failed to set up ongoing work')
			];
		case 'find_workflows':
			return [
				t('Looking up ongoing work'),
				t('Looked up ongoing work'),
				t('Failed to look up ongoing work')
			];
		case 'update_workflow':
			return [
				t('Changing ongoing work'),
				t('Changed ongoing work'),
				t('Failed to change ongoing work')
			];
		case 'get_workflow_history':
			return [
				t('Reading past runs'),
				t('Read past runs'),
				t('Failed to read past runs')
			];
		case 'pause_workflow':
			return [t('Pausing ongoing work'), t('Paused ongoing work'), t('Failed to pause ongoing work')];
		case 'resume_workflow':
			return [
				t('Resuming ongoing work'),
				t('Resumed ongoing work'),
				t('Failed to resume ongoing work')
			];
		case 'stop_workflow':
			return [t('Stopping ongoing work'), t('Stopped ongoing work'), t('Failed to stop ongoing work')];
		case 'run_workflow_now':
			return [t('Starting a run'), t('Started a run'), t('Failed to start a run')];

		// Channels
		case 'list_channels':
			return [t('Listing channels'), t('Listed channels'), t('Failed to list channels')];
		case 'create_channel':
			return [t('Creating a channel'), t('Created a channel'), t('Failed to create the channel')];
		case 'rename_channel':
			return [t('Renaming a channel'), t('Renamed a channel'), t('Failed to rename the channel')];
		case 'archive_channel':
			return [t('Archiving a channel'), t('Archived a channel'), t('Failed to archive the channel')];
	}
	return null;
};

/**
 * An internal tool identifier as words: `mcp-web_web_search` is "Web web search", `get_x` "Get x".
 * Used where no label is known, so a conversation never shows a snake_case name. Names that already
 * read as words (spaces, non-Latin script) are left as they are.
 */
export const humanToolName = (name: string | undefined | null): string => {
	const raw = (name ?? '').trim();
	if (!raw) return '';
	if (/\s/.test(raw) || /[^\x00-\x7f]/.test(raw)) return raw;
	const words = raw
		.replace(/^(?:builtin|server|mcp|tool)[:]/i, '')
		.replace(/^mcp[-_]/i, '')
		.replace(/([a-z0-9])([A-Z])/g, '$1 $2')
		.split(/[_\-.:/]+/)
		.filter(Boolean)
		.join(' ')
		.toLowerCase();
	return words ? words.charAt(0).toUpperCase() + words.slice(1) : raw;
};
