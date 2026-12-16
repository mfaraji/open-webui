import { toast } from 'svelte-sonner';
import { enable, type PushStatus } from '$dana/lib/push';

/** Turn phone notifications on from a tap, and say how it went. Call straight from the click handler. */
export const turnOnNotifications = async (
	t: (key: string) => string
): Promise<PushStatus | null> => {
	try {
		const status = await enable();
		if (status === 'on') toast.success(t('Notifications are on'));
		else if (status === 'blocked')
			toast.info(t("Notifications are blocked. Allow them for Dana in your phone's settings."));
		return status;
	} catch (error) {
		console.warn('Turning on notifications failed', error);
		toast.error(t('Could not turn on notifications'));
		return null;
	}
};
