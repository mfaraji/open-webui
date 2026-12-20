<script lang="ts">
	/**
	 * Line icons on a 24px grid with round ends (the design system's icon set).
	 * Only direction-bearing icons mirror in RTL: pass `directional` for menu and forward chevrons.
	 */
	export let name: keyof typeof icons;
	export let size = 22;
	export let strokeWidth = 1.8;
	export let directional = false;
	export let fill = false;
	let className = '';
	export { className as class };

	// Two hemispheres with a centre line and folds.
	const brain =
		'<path d="M12 5.8A3 3 0 0 0 6.8 4.6A3.2 3.2 0 0 0 4.8 8.3A3.2 3.2 0 0 0 4.8 13.7A3.2 3.2 0 0 0 7.4 18.6A3 3 0 0 0 12 18.6"/><path d="M12 5.8A3 3 0 0 1 17.2 4.6A3.2 3.2 0 0 1 19.2 8.3A3.2 3.2 0 0 1 19.2 13.7A3.2 3.2 0 0 1 16.6 18.6A3 3 0 0 1 12 18.6"/><path d="M12 5.8v12.8M8.6 10.2c1.2 0 2.2.5 3.4 1.2M15.4 10.2c-1.2 0-2.2.5-3.4 1.2"/>';

	const icons = {
		menu: '<path d="M4 8h16M4 16h10"/>',
		compose:
			'<path d="M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6"/><path d="M17.5 3.5a2.1 2.1 0 0 1 3 3L13 14l-4 1 1-4Z"/>',
		dots: '<circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/>',
		plus: '<path d="M12 5v14M5 12h14"/>',
		mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
		wave: '<path d="M7 10v4M10.3 7v10M13.7 9v6M17 11v2"/>',
		send: '<path d="M12 19V5M6 11l6-6 6 6"/>',
		stop: '<rect x="7" y="7" width="10" height="10" rx="2"/>',
		close: '<path d="M6 6l12 12M18 6 6 18"/>',
		search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
		check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
		'chevron-down': '<path d="m6 9 6 6 6-6"/>',
		'chevron-right': '<path d="m9 6 6 6-6 6"/>',
		copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/>',
		'thumb-up':
			'<path d="M7 10v11M7 10l4-7a2 2 0 0 1 3 2l-1 5h6a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 17.8 21H7"/>',
		'thumb-down':
			'<path d="M17 14V3M17 14l-4 7a2 2 0 0 1-3-2l1-5H5a2 2 0 0 1-2-2.3l1.2-7A2 2 0 0 1 6.2 3H17"/>',
		speaker:
			'<path d="M11 5 6 9H3v6h3l5 4Z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>',
		refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
		share: '<path d="M12 15V3M7 8l5-5 5 5"/><path d="M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/>',
		rename: '<path d="M12 20h8"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
		pin: '<path d="M9 4h6l-1 6 4 4H6l4-4Z"/><path d="M12 14v7"/>',
		folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
		download: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M5 21h14"/>',
		archive:
			'<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/>',
		trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
		camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4Z"/><circle cx="12" cy="13" r="3.5"/>',
		image:
			'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 16-5-5-9 9"/>',
		paperclip:
			'<path d="M20 11.5 12.5 19a5 5 0 0 1-7-7l8-8a3.5 3.5 0 0 1 5 5l-8 8a2 2 0 0 1-3-3l7-7"/>',
		globe:
			'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
		sparkle:
			'<path d="M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8Z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"/>',
		code: '<path d="m8 9-3 3 3 3M16 9l3 3-3 3M13.5 6l-3 12"/>',
		send2: '<path d="M21 4 3 11l7 2.5L12.5 21l3-5 5 3.5Z"/>',
		chart: '<path d="M4 19V5M4 19h16M8 15l4-4 3 3 5-6"/>',
		mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
		doc: '<path d="M6 3h9l4 4v14H6Z"/><path d="M14 3v5h5"/>',
		workspace:
			'<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><path d="M16.5 13v7M13 16.5h7"/>',
		sliders:
			'<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
		chat: '<path d="M12 4a8 8 0 0 0-7 11.9L4 20l4.2-1A8 8 0 1 0 12 4Z"/>',
		'chat-dotted':
			'<path d="M12 4a8 8 0 0 0-7 11.9L4 20l4.2-1A8 8 0 1 0 12 4Z" stroke-dasharray="3 3"/>',
		calendar:
			'<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
		tasks: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="m8.5 12.3 2.4 2.4 4.6-5"/>',
		alert: '<path d="M12 4 2.8 19.5h18.4Z"/><path d="M12 10v4.5M12 17.2v.1"/>',
		handoff: '<path d="m15 4 5 5-5 5"/><path d="M20 9H10a6 6 0 0 0-6 6v5"/>',
		pause: '<path d="M9 5v14M15 5v14"/>',
		play: '<path d="M8 5.5v13l10.5-6.5Z"/>',
		overview:
			'<rect x="4" y="4" width="7" height="7" rx="2"/><rect x="13" y="4" width="7" height="7" rx="2"/><rect x="4" y="13" width="7" height="7" rx="2"/><rect x="13" y="13" width="7" height="7" rx="2"/>',
		inbox:
			'<path d="M4 13 6.5 5.6A2 2 0 0 1 8.4 4.2h7.2a2 2 0 0 1 1.9 1.4L20 13"/><path d="M4 13v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5h-4.5a2.5 2.5 0 0 1-5 0Z"/>',
		clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
		hash: '<path d="M5 9h14M5 15h14M10 4 8 20M16 4l-2 16"/>',
		memory: brain,
		'memory-off': `${brain}<path d="M4 4l16 16"/>`
	};
</script>

<svg
	class="{directional ? 'dana-flip' : ''} {className}"
	width={size}
	height={size}
	viewBox="0 0 24 24"
	fill={fill ? 'currentColor' : 'none'}
	stroke="currentColor"
	stroke-width={strokeWidth}
	stroke-linecap="round"
	stroke-linejoin="round"
	aria-hidden="true"
>
	{@html icons[name]}
</svg>
