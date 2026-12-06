/*
 * Ashpazi pre-paint bootstrap. Loaded by one hook line in src/app.html, right after
 * upstream's own theme script, so it can correct what that script set.
 *
 *  - locale / direction / lang before Svelte and i18next start (no LTR or fallback-font flash)
 *  - data-theme (light | dark | oled) and the browser theme-color
 *  - splash-screen colours
 */
(() => {
	const root = document.documentElement;

	// --- locale and direction ---
	// Only a deliberate choice is trusted this early; the full resolution, including the
	// one-time migration, runs once the backend config loads.
	const queryLocale = new URLSearchParams(window.location.search).get('lang');
	const explicit = localStorage.getItem('localeChoice') === 'explicit';
	const savedLocale = explicit ? localStorage.getItem('locale') : null;
	const deploymentLocale = localStorage.getItem('deploymentLocale');
	const browserLocale = (navigator.languages && navigator.languages[0]) || navigator.language;
	const locale = queryLocale || savedLocale || deploymentLocale || browserLocale || 'en-US';
	const language = locale.toLowerCase().split('-')[0];
	const rtlLanguages = ['ar', 'fa', 'he', 'ku', 'ps', 'sd', 'ug', 'ur', 'yi'];
	root.lang = locale;
	root.dir = rtlLanguages.includes(language) ? 'rtl' : 'ltr';

	// --- theme ---
	const COLORS = { light: '#F8F6F1', dark: '#151918', oled: '#000000' };
	const syncTheme = () => {
		const choice = localStorage.theme;
		if (choice === 'her') {
			delete root.dataset.theme;
			return;
		}
		const dark = root.classList.contains('dark');
		const name = dark && choice === 'oled-dark' ? 'oled' : dark ? 'dark' : 'light';
		if (root.dataset.theme !== name) root.dataset.theme = name;
		const meta = document.querySelector('meta[name="theme-color"]');
		if (meta && meta.getAttribute('content') !== COLORS[name]) {
			meta.setAttribute('content', COLORS[name]);
		}
	};
	syncTheme();
	// setTheme(), Settings and the system-theme listener all change the class on <html>.
	new MutationObserver(syncTheme).observe(root, { attributes: true, attributeFilter: ['class'] });

	// --- splash screen (raised specificity: upstream's <style> comes later in the document) ---
	const style = document.createElement('style');
	style.textContent = [
		"html:root #splash-screen { background: #f8f6f1; }",
		"html:root.dark #splash-screen { background: #151918; }",
		"html:root[data-theme='oled'] #splash-screen { background: #000; }"
	].join('\n');
	document.head.appendChild(style);
})();
