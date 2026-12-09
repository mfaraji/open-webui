<script lang="ts">
	// Sidebar icon for Tasks, same props as the other sidebar icons: a rounded box with a check.
	export let className = 'size-4';
	export let strokeWidth = '1.5';
</script>

<svg
	class={className}
	aria-hidden="true"
	xmlns="http://www.w3.org/2000/svg"
	viewBox="0 0 24 24"
	stroke-width={strokeWidth}
	fill="none"
>
	<rect x="4" y="4" width="16" height="16" rx="3" stroke="currentColor" />
	<path
		d="m8.5 12.3 2.4 2.4 4.6-5"
		stroke="currentColor"
		stroke-linecap="round"
		stroke-linejoin="round"
	/>
</svg>
