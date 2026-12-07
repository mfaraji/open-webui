import { dev } from '$app/environment';
import { error } from '@sveltejs/kit';

// Development-only harness for Generative UI (browser tests and manual QA). Not served in builds.
export const load = () => {
	if (!dev) throw error(404, 'Not found');
};
