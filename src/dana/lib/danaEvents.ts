import type { Socket } from 'socket.io-client';

export type DanaEvent =
	| { type: 'dana:proposal:changed'; data: { id?: string; chat_id?: string | null } }
	| { type: 'dana:tasks:changed'; data: Record<string, never> }
	| { type: 'dana:delegation:changed'; data: { id?: string; chat_id?: string | null } }
	| { type: 'dana:agent:changed'; data: Record<string, never> };

type RawEvent = { data?: { type?: string; data?: Record<string, unknown> } };

/**
 * Listens on the app's shared `events` socket for the server's Dana messages. Returns the
 * function that stops listening. Other event types are ignored.
 */
export const listenDanaEvents = (
	socket: Socket | null | undefined,
	handler: (event: DanaEvent) => void
): (() => void) => {
	if (!socket) return () => {};
	const listener = (event: RawEvent) => {
		const type = event?.data?.type;
		if (
			type === 'dana:proposal:changed' ||
			type === 'dana:tasks:changed' ||
			type === 'dana:delegation:changed' ||
			type === 'dana:agent:changed'
		) {
			handler({ type, data: event?.data?.data ?? {} } as DanaEvent);
		}
	};
	socket.on('events', listener);
	return () => socket.off('events', listener);
};
