// v0.14 keeps browser sign-ins in HTTP-only cookies, so `localStorage.token` is empty there. A request then
// sends no Authorization header and the cookie authenticates it; only API-token sessions have a bearer token.
import { getAccessToken, hasSession } from '$lib/stores/session';

/** The bearer token to send, or '' when the browser's cookie session does the work. */
export const danaToken = (): string =>
	getAccessToken() || (typeof localStorage !== 'undefined' ? (localStorage.token ?? '') : '') || '';

/** Whether anyone is signed in, by cookie or by token. */
export const danaSignedIn = (): boolean => hasSession() || !!danaToken();
