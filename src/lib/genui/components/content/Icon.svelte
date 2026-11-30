<script lang="ts">
	import { ICONS } from './icons';

	export let name: string | undefined = undefined;
	export let size: 'sm' | 'md' | 'lg' | 'xl' | number = 'md';
	export let tone: string | undefined = undefined;
	/** Without a label the icon is decorative and hidden from assistive technology. */
	export let label: string | undefined = undefined;
	export let className = '';

	const SIZES = { sm: 16, md: 20, lg: 28, xl: 40 };
	$: px = typeof size === 'number' ? size : (SIZES[size] ?? 20);
	$: path = name ? ICONS[name] : undefined;
</script>

{#if path}
	<svg
		class="shrink-0 {tone ? `genui-tone-${tone} genui-toned` : ''} {className}"
		width={px}
		height={px}
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		stroke-width="1.75"
		stroke-linecap="round"
		stroke-linejoin="round"
		role={label ? 'img' : undefined}
		aria-label={label || undefined}
		aria-hidden={label ? undefined : 'true'}
		focusable="false"
	>
		<path d={path} />
	</svg>
{/if}
