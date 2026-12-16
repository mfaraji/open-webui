import { WEBUI_API_BASE_URL } from '$lib/constants';

const BASE_URL = `${WEBUI_API_BASE_URL}/push`;

export type PushConfig = { enabled: boolean; public_key: string | null };

export type PushSubscriptionPayload = {
	endpoint: string;
	keys: { p256dh: string; auth: string };
	user_agent: string | null;
};

export type PushDevice = {
	id: string;
	user_agent: string | null;
	created_at: number | null;
	last_success_at: number | null;
	last_failure_at: number | null;
	last_error: string | null;
};

export type PushTestResult = { sent: number; failed: number; no_device: boolean };

export type PushDelivery = {
	id: string;
	kind: 'reminder' | 'test' | 'workflow' | 'chat';
	title: string | null;
	occurrence_at: number | null;
	status: 'sent' | 'failed' | 'no_device';
	error: string | null;
	created_at: number;
	event_id: string | null;
};

const headers = (token: string, json = false) => ({
	Accept: 'application/json',
	...(json ? { 'Content-Type': 'application/json' } : {}),
	...(token ? { Authorization: `Bearer ${token}` } : {})
});

const parse = async (response: Response) => {
	const payload = await response.json().catch(() => ({}));
	if (!response.ok) {
		const detail = payload?.detail;
		throw new Error(typeof detail === 'string' ? detail : 'Push request failed.');
	}
	return payload;
};

export const getPushConfig = async (token: string): Promise<PushConfig> =>
	parse(await fetch(`${BASE_URL}/config`, { headers: headers(token) }));

export const savePushSubscription = async (token: string, body: PushSubscriptionPayload) =>
	parse(
		await fetch(`${BASE_URL}/subscriptions`, {
			method: 'POST',
			headers: headers(token, true),
			body: JSON.stringify(body)
		})
	);

export const deletePushSubscription = async (token: string, endpoint: string) =>
	parse(
		await fetch(`${BASE_URL}/subscriptions`, {
			method: 'DELETE',
			headers: headers(token, true),
			body: JSON.stringify({ endpoint })
		})
	);

export const getPushDevices = async (token: string): Promise<PushDevice[]> =>
	parse(await fetch(`${BASE_URL}/subscriptions`, { headers: headers(token) }));

export const sendPushTest = async (token: string): Promise<PushTestResult> =>
	parse(await fetch(`${BASE_URL}/test`, { method: 'POST', headers: headers(token) }));

export const getPushDeliveries = async (token: string, limit = 50): Promise<PushDelivery[]> =>
	parse(await fetch(`${BASE_URL}/deliveries?limit=${limit}`, { headers: headers(token) }));
