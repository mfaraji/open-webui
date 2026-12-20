/**
 * The on-screen keyboard on browsers that do not resize the page for it (iOS Safari): the layout
 * viewport keeps its height while the visual viewport shrinks. `--dana-kb` carries that difference
 * so the app shell can end above the keyboard. Where the page does resize (Android Chrome with
 * `interactive-widget=resizes-content`) both heights shrink together and the inset stays 0.
 */

/** Smaller differences are browser chrome (address bar), not a keyboard. */
export const KEYBOARD_MIN_INSET = 120;

export const keyboardInset = (
	layoutHeight: number,
	visual: { height: number; offsetTop?: number; scale?: number } | null | undefined
): number => {
	if (!visual || !Number.isFinite(layoutHeight) || !Number.isFinite(visual.height)) return 0;
	// A pinch-zoomed page also has a shorter visual viewport; that is not a keyboard.
	if ((visual.scale ?? 1) > 1.01) return 0;
	const inset = layoutHeight - visual.height - (visual.offsetTop ?? 0);
	return inset >= KEYBOARD_MIN_INSET ? Math.round(inset) : 0;
};

/** Keeps `--dana-kb` (px) and `html.dana-kb-on` current; returns the stop function. */
export const watchKeyboard = (): (() => void) => {
	if (typeof window === 'undefined' || !window.visualViewport) return () => {};
	const visual = window.visualViewport;
	const root = document.documentElement;
	const update = () => {
		const inset = keyboardInset(window.innerHeight, visual);
		root.style.setProperty('--dana-kb', `${inset}px`);
		root.classList.toggle('dana-kb-on', inset > 0);
	};
	update();
	visual.addEventListener('resize', update);
	visual.addEventListener('scroll', update);
	return () => {
		visual.removeEventListener('resize', update);
		visual.removeEventListener('scroll', update);
		root.style.removeProperty('--dana-kb');
		root.classList.remove('dana-kb-on');
	};
};
