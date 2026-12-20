import { danaToken } from '$dana/lib/auth';
import { WEBUI_API_BASE_URL } from '$lib/constants';

export interface GenUISettings {
	enabled: boolean;
	mode: 'auto' | 'on_request';
	components: string[] | null;
	limits: Record<string, number>;
	actions: { prompt: 'off' | 'fill' | 'fill_or_send'; link: 'off' | 'allowlist' | 'confirm' | 'allow'; copy: boolean; forms: boolean; tools: boolean };
	resources: { images: 'off' | 'allowlist' | 'https'; domains: string[] };
	compact_history: boolean;
	app_servers: string[];
	presentation: {
		enabled: boolean;
		model_id: string;
		mode: 'repair' | 'delegate';
		delegate_models: string[];
		timeout: number;
	};
	default_models: string[];
}

export interface GenUIStatus {
	filter_installed?: boolean;
	filter_active?: boolean;
	models_attached?: string[];
	skipped_models?: string[];
	error?: string;
}

export interface GenUISettingsResponse {
	settings: GenUISettings;
	status: GenUIStatus;
}

const request = async <T>(path: string, init: RequestInit = {}): Promise<T> => {
	const response = await fetch(`${WEBUI_API_BASE_URL}/genui${path}`, {
		...init,
		headers: {
			'Content-Type': 'application/json',
			Authorization: `Bearer ${danaToken()}`,
			...(init.headers ?? {})
		}
	});
	const body = await response.json().catch(() => null);
	if (!response.ok) throw body?.detail ?? `Request failed (${response.status})`;
	return body as T;
};

export const getGenUISettings = () => request<GenUISettingsResponse>('/settings');

export const saveGenUISettings = (settings: GenUISettings) =>
	request<GenUISettingsResponse>('/settings', { method: 'POST', body: JSON.stringify({ settings }) });

export const getGenUIInstructions = () => request<{ text: string; approx_tokens: number }>('/instructions');
