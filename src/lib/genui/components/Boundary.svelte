<script lang="ts">
	// Error boundary kept in its own file: the repo's eslint Svelte parser predates
	// <svelte:boundary>, and isolating it keeps the rest of the renderer linted.
	export let onerror: (error: unknown) => void = () => {};
</script>

<svelte:boundary {onerror}>
	<slot />
</svelte:boundary>
