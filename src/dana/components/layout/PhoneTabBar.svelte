<script lang="ts">
	// Phone bottom tab bar: "Chat" and the agent's name, always one tap apart, no drawer. Shown on
	// phones for chats and the agent's pages while the person has an agent; it steps aside while a
	// text field has focus (the keyboard is up) and reserves its height at the bottom of the app
	// shell so the composer sits above it.
	import { getContext, onDestroy, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import { mobile, showSidebar } from '$lib/stores';
	import Icon from '$dana/components/ui/Icon.svelte';
	import { openAgentExperience } from '$dana/lib/openPrimary';
	import { watchKeyboard } from '$dana/lib/utils/viewport';
	import { activeExperience } from '$dana/lib/stores/activeExperience';
	import { danaAgent, displayAgentName } from '$dana/lib/stores/agent';
	import {
		chatTabTarget,
		isTextEntry,
		lastRegularChat,
		showsPhoneTabBar,
		type PhoneTab
	} from '$dana/lib/stores/phoneNav';

	const i18n = getContext<Writable<i18nType>>('i18n');
	const appLayout = getContext<{ initNewChat?: (options?: object) => unknown } | undefined>('appLayout');

	let typing = false;
	let opening = false;

	$: path = $page.url.pathname;
	$: name = displayAgentName($danaAgent, (key) => $i18n.t(key) as string);
	$: visible =
		$mobile && !!$danaAgent?.available && showsPhoneTabBar(path) && !typing && !$showSidebar;
	$: active = $activeExperience;

	// The shell's bottom padding is tied to this class (see the style block).
	$: if (typeof document !== 'undefined') {
		document.documentElement.classList.toggle('dana-tabbar-on', visible);
	}
	onDestroy(() => {
		if (typeof document !== 'undefined') document.documentElement.classList.remove('dana-tabbar-on');
	});

	let blurTimer: ReturnType<typeof setTimeout>;
	const onFocusIn = (event: FocusEvent) => {
		clearTimeout(blurTimer);
		typing = isTextEntry(event.target as Element | null);
	};
	const onFocusOut = () => {
		// Focus moving between two fields passes through nothing for a moment.
		clearTimeout(blurTimer);
		blurTimer = setTimeout(() => {
			typing = isTextEntry(document.activeElement);
		}, 80);
	};
	onMount(() => {
		typing = isTextEntry(document.activeElement);
		const stopKeyboard = watchKeyboard();
		return () => {
			clearTimeout(blurTimer);
			stopKeyboard();
		};
	});

	const openChat = async () => {
		// While the experience is still loading, Chat means "back to the last chat", not a new one.
		const target = chatTabTarget(active ?? 'agent', $lastRegularChat);
		if (target === '/' && path === '/') return;
		if (target === '/' && appLayout?.initNewChat) {
			await appLayout.initNewChat({ preserveTabs: true });
			return;
		}
		await goto(target);
	};

	const openAgent = async () => {
		if (opening) return;
		opening = true;
		try {
			await openAgentExperience();
		} catch (error) {
			toast.error(error instanceof Error ? error.message : String(error));
		} finally {
			opening = false;
		}
	};

	$: tabs = [
		{ id: 'chat' as PhoneTab, label: $i18n.t('Chat') as string, icon: 'chat' as const, go: openChat },
		{ id: 'agent' as PhoneTab, label: name, icon: 'sparkle' as const, go: openAgent }
	];
</script>

<svelte:window on:focusin={onFocusIn} on:focusout={onFocusOut} />

{#if visible}
	<nav class="dana-tabbar" aria-label={$i18n.t('Main sections')}>
		<div role="tablist" class="dana-tabbar-list">
			{#each tabs as tab (tab.id)}
				{@const selected = active === tab.id}
				<button
					type="button"
					role="tab"
					id="dana-phone-tab-{tab.id}"
					class="dana-tabbar-tab"
					class:is-selected={selected}
					aria-selected={selected}
					aria-busy={tab.id === 'agent' && opening}
					on:click={tab.go}
				>
					<Icon name={tab.icon} size={22} strokeWidth={selected ? 2 : 1.6} />
					<bdi dir="auto" class="dana-tabbar-label">{tab.label}</bdi>
				</button>
			{/each}
		</div>
	</nav>
{/if}

<style>
	:global(:root) {
		--dana-tabbar-h: 3.5rem;
		--dana-nav-h: 0px;
		--dana-kb: 0px;
	}
	:global(html.dana-tabbar-on) {
		--dana-nav-h: calc(var(--dana-tabbar-h) + env(safe-area-inset-bottom, 0px));
	}

	/* The bar lives outside the shell, fixed to the bottom. The shell and the chat inside it are each
	   sized to the full screen (`h-screen max-h-[100dvh]`), so both end above the bar (--dana-nav-h)
	   and above the keyboard where the browser does not resize the page for it (--dana-kb, iOS). */
	:global(html:is(.dana-tabbar-on, .dana-kb-on) .app .h-screen.max-h-\[100dvh\]) {
		height: calc(100dvh - var(--dana-nav-h) - var(--dana-kb));
		max-height: calc(100dvh - var(--dana-nav-h) - var(--dana-kb));
	}

	.dana-tabbar {
		position: fixed;
		inset-inline: 0;
		bottom: 0;
		z-index: 40;
		padding-bottom: env(safe-area-inset-bottom, 0px);
		background: var(--dana-surface);
		border-top: 1px solid var(--dana-border);
	}

	.dana-tabbar-list {
		display: grid;
		grid-template-columns: 1fr 1fr;
		height: var(--dana-tabbar-h);
	}

	.dana-tabbar-tab {
		position: relative;
		display: flex;
		min-width: 0;
		min-height: 44px;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 0.125rem;
		padding-inline: 0.5rem;
		color: var(--dana-muted);
		font-size: 0.6875rem;
		font-weight: 500;
		line-height: 1rem;
		-webkit-tap-highlight-color: transparent;
		transition: color 120ms ease;
	}

	.dana-tabbar-tab.is-selected {
		color: var(--dana-primary);
		font-weight: 600;
	}

	/* A bar above the selected tab, so the state does not rest on colour alone. */
	.dana-tabbar-tab.is-selected::before {
		content: '';
		position: absolute;
		top: -1px;
		inset-inline: 25%;
		height: 2px;
		border-radius: 0 0 2px 2px;
		background: var(--dana-primary);
	}

	.dana-tabbar-tab:focus-visible {
		outline: 2px solid var(--dana-focus);
		outline-offset: -3px;
		border-radius: 0.75rem;
	}

	.dana-tabbar-label {
		max-width: 100%;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	@media (prefers-reduced-motion: reduce) {
		.dana-tabbar-tab {
			transition: none;
		}
	}
</style>
