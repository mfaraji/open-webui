import { redirect } from '@sveltejs/kit';

// The workflows page became Ongoing work.
export const load = () => {
	redirect(307, '/agent/work');
};
