<script lang="ts">
	/**
	 * A bottom sheet on phones and a centred dialog on larger screens: scrim, grabber, Escape,
	 * focus moved in and restored, background scroll locked. Content goes in the default slot.
	 */
	import { createEventDispatcher, getContext, onDestroy, tick } from 'svelte';
	import { fade, fly } from 'svelte/transition';
	import { mobile } from '$lib/stores';

	export let show = false;
	export let title = '';
	/** Optional second line under the title. */
	export let subtitle = '';
	export let label = '';

	const i18n: any = getContext('i18n');
	const dispatch = createEventDispatcher();
	let sheet: HTMLElement;
	let opener: HTMLElement | null = null;

	const reduced = () =>
		typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
	const duration = () => (reduced() ? 0 : 220);

	const close = () => {
		show = false;
		dispatch('close');
	};

	const onKeydown = (event: KeyboardEvent) => {
		if (!show) return;
		if (event.key === 'Escape') {
			event.stopPropagation();
			close();
			return;
		}
		if (event.key !== 'Tab' || !sheet) return;
		const focusable = [
			...sheet.querySelectorAll<HTMLElement>(
				'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
			)
		];
		if (focusable.length === 0) return;
		const first = focusable[0];
		const last = focusable[focusable.length - 1];
		if (event.shiftKey && document.activeElement === first) {
			event.preventDefault();
			last.focus();
		} else if (!event.shiftKey && document.activeElement === last) {
			event.preventDefault();
			first.focus();
		}
	};

	$: if (typeof document !== 'undefined') {
		if (show) {
			opener = document.activeElement as HTMLElement | null;
			document.body.style.overflow = 'hidden';
			tick().then(() => {
				const target =
					sheet?.querySelector<HTMLElement>('[aria-current="true"], [data-autofocus]') ??
					sheet?.querySelector<HTMLElement>('button, a[href], input');
				target?.focus({ preventScroll: true });
			});
		} else {
			document.body.style.overflow = '';
			opener?.focus?.({ preventScroll: true });
			opener = null;
		}
	}

	onDestroy(() => {
		if (typeof document !== 'undefined') document.body.style.overflow = '';
	});

	/** Moves the element to <body> so no transformed ancestor can trap `position: fixed`. */
	const portal = (node: HTMLElement) => {
		document.body.appendChild(node);
		return { destroy: () => node.remove() };
	};
</script>

<svelte:window on:keydown={onKeydown} />

{#if show}
	<div use:portal class="dana-sheet-root" dir={document.documentElement.dir === 'rtl' ? 'rtl' : 'ltr'}>
		<button
			type="button"
			class="dana-sheet-scrim"
			tabindex="-1"
			aria-label={$i18n.t('Close')}
			on:click={close}
			transition:fade={{ duration: duration() }}
		></button>
		<section
			bind:this={sheet}
			class="dana-sheet {$mobile ? 'is-sheet' : 'is-dialog'}"
			role="dialog"
			aria-modal="true"
			aria-label={label || title}
			transition:fly={{ y: $mobile ? 320 : 12, duration: duration() }}
		>
			{#if $mobile}<div class="dana-sheet-grabber" aria-hidden="true"></div>{/if}
			{#if title}
				<header class="dana-sheet-head">
					<h2>{title}</h2>
					{#if subtitle}<p>{subtitle}</p>{/if}
				</header>
			{/if}
			<slot {close} />
		</section>
	</div>
{/if}
