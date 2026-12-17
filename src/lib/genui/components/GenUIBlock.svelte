<script context="module" lang="ts">
	// Interactive blocks per chat message, in mount order (= document order while streaming).
	const slots = new WeakMap<object, string[]>();
</script>

<script lang="ts">
	import '../genui.css';

	import { getContext, onDestroy, onMount, setContext } from 'svelte';
	import { get } from 'svelte/store';

	import { createOpenWebUIHost, genuiPolicy, loadPolicy } from '../adapter/openwebui';
	import { stripGenUIFences } from '../fence';
	import { GenUIParseError, parseSpecText } from '../protocol/parse';
	import { projectSpec } from '../protocol/projection';
	import { collectToolResults } from '../protocol/refs';
	import type { GenUIPolicy, GenUISpec, ValidationIssue } from '../protocol/types';
	import { validateSpec } from '../protocol/validate';
	import { createRuntime, type ConfirmRequest, type GenUIRuntime } from '../runtime';
	import Boundary from './Boundary.svelte';
	import Icon from './content/Icon.svelte';
	import Node from './Node.svelte';

	export let id = '';
	export let code = '';

	/** Provided by ContentRenderer for chat messages; absent in notes and other previews. */
	const message = getContext<{ output: unknown; interactive: boolean } | undefined>('genui-message');
	const host = createOpenWebUIHost(getContext('i18n'));
	const t = host.t;

	// Only enforced inside chat messages; other Markdown surfaces have no message context.
	let slotIndex = 0;
	if (message) {
		const ids = slots.get(message) ?? [];
		if (!ids.includes(id)) ids.push(id);
		slots.set(message, ids);
		slotIndex = ids.indexOf(id);
		onDestroy(() => {
			const current = slots.get(message);
			if (current) slots.set(message, current.filter((item) => item !== id));
		});
	}

	let policy: GenUIPolicy | null = get(genuiPolicy);
	onMount(() => {
		const unsubscribe = genuiPolicy.subscribe((value) => (policy = value));
		loadPolicy();
		return unsubscribe;
	});

	interface Parsed {
		spec: GenUISpec | null;
		issues: ValidationIssue[];
		error: string | null;
		/** Readable Markdown recovered from a block that failed validation, if any. */
		fallback: string;
	}

	let parsedCode: string | null = null;
	let parsedPolicy: GenUIPolicy | null = null;
	let parsed: Parsed = { spec: null, issues: [], error: null, fallback: '' };

	// Best effort: whatever text a broken block still carries, as Markdown, so the reader gets the
	// content instead of an error and never the protocol JSON.
	function recover(raw: unknown, active: GenUIPolicy): string {
		if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return '';
		const candidate = raw as Partial<GenUISpec>;
		if (!candidate.root || typeof candidate.root !== 'object') return '';
		try {
			const spec = { state: {}, data: {}, actions: {}, ...candidate } as GenUISpec;
			const text = projectSpec(spec, { state: spec.state ?? {}, data: spec.data ?? {}, tools: [], policy: active }, host.locale());
			return stripGenUIFences(text).trim();
		} catch {
			return '';
		}
	}
	$: if (policy && (code !== parsedCode || policy !== parsedPolicy)) {
		// Parse and validate once per (text, policy); later re-lexes of the message are no-ops.
		parsedCode = code;
		parsedPolicy = policy;
		parsed = parse(code, policy);
	}

	function parse(text: string, active: GenUIPolicy): Parsed {
		try {
			const raw = parseSpecText(text, active.limits.maxBytes);
			const result = validateSpec(raw, active);
			return {
				spec: result.spec,
				issues: result.issues,
				error: result.ok ? null : (result.issues.find((issue) => issue.severity === 'error')?.message ?? 'Invalid UI'),
				fallback: result.ok ? '' : recover(raw, active)
			};
		} catch (error) {
			return {
				spec: null,
				issues: [],
				error: error instanceof GenUIParseError ? error.message : 'Could not read this UI block',
				fallback: ''
			};
		}
	}

	// Confirmation dialog shared by every action in this block.
	let confirmShow = false;
	let confirmRequest: ConfirmRequest = { title: '', message: '' };
	let confirmResolve: ((ok: boolean) => void) | null = null;
	const confirm = (request: ConfirmRequest) =>
		new Promise<boolean>((resolve) => {
			confirmResolve?.(false);
			confirmRequest = request;
			confirmResolve = resolve;
			confirmShow = true;
		});
	const settleConfirm = (ok: boolean) => {
		confirmResolve?.(ok);
		confirmResolve = null;
	};
	// ConfirmDialog hides itself, awaits a tick, then calls onConfirm. Any other close (Cancel,
	// Escape, backdrop) never calls it, so settle as cancelled once that window has passed.
	$: if (!confirmShow && confirmResolve) {
		const pendingResolve = confirmResolve;
		setTimeout(() => {
			if (confirmResolve === pendingResolve) settleConfirm(false);
		}, 150);
	}

	let runtime: GenUIRuntime | null = null;
	let runtimeSpec: GenUISpec | null = null;
	$: if (policy && parsed.spec && parsed.spec !== runtimeSpec) {
		runtimeSpec = parsed.spec;
		runtime = createRuntime({
			spec: parsed.spec,
			policy,
			host,
			tools: collectToolResults(message?.output),
			interactive: message?.interactive ?? false,
			Node,
			confirm
		});
	}

	// The context object is stable; its runtime is swapped when the spec changes.
	const contextProxy = new Proxy({} as GenUIRuntime, {
		get: (_target, key) => (runtime ? Reflect.get(runtime, key) : undefined)
	});
	setContext('genui', contextProxy);

	let view: 'ui' | 'text' = 'ui';
	let renderFailed = false;

	$: projection =
		runtime && parsed.spec
			? stripGenUIFences(projectSpec(parsed.spec, runtime.context(get(runtime.state)), host.locale()))
			: '';

	const copyText = async () => {
		if (!projection) return;
		try {
			await host.copy(projection);
			host.notify(t('Copied to clipboard'), 'success');
		} catch {
			host.notify(t('Could not copy'), 'error');
		}
	};

	$: overLimit = !!policy && slotIndex >= policy.limits.maxBlocksPerMessage;
	$: showUI = policy?.enabled && !overLimit && view === 'ui' && !renderFailed && runtime;
	$: errorIssues = parsed.issues.filter((issue) => issue.severity === 'error');
</script>

<section
	class="genui-root not-prose"
	aria-label={parsed.spec?.title || t('Interactive view')}
	data-genui-id={id}
	data-genui-state={!policy ? 'loading' : parsed.error ? 'error' : showUI ? 'ready' : 'text'}
>
	{#if !policy}
		<div class="genui-skeleton h-24 w-full" role="status" aria-label={t('Loading view')}></div>
	{:else if (parsed.error || !parsed.spec) && parsed.fallback && host.components.Markdown}
		<!-- An invalid block still reads as ordinary Markdown; the problem is only noted quietly. -->
		<div class="genui-fallback" data-genui-fallback>
			<svelte:component this={host.components.Markdown} id={`${id}-fallback`} content={parsed.fallback} done={true} />
			<p class="sr-only">{t("This view couldn't be displayed")}</p>
		</div>
	{:else if parsed.error || !parsed.spec}
		<div class="genui-surface px-4 py-3 text-sm" role="note">
			<div class="flex items-center gap-2 font-medium">
				<Icon name="alert" size="sm" tone="warning" />
				{t("This view couldn't be displayed")}
			</div>
			<details class="mt-2">
				<summary class="cursor-pointer genui-muted text-xs">{t('Details')}</summary>
				<p class="mt-1 text-xs genui-muted">{parsed.error}</p>
			</details>
		</div>
	{:else if showUI && runtime}
		<Boundary
			onerror={(error) => {
				console.error('Generative UI render failed', error);
				renderFailed = true;
			}}
		>
			<svelte:component this={Node} node={runtime.spec.root} />
		</Boundary>
		<div class="mt-1 flex justify-end gap-1 opacity-60 transition-opacity hover:opacity-100 focus-within:opacity-100">
			<button
				type="button"
				class="genui-button genui-button-ghost !min-h-7 !px-2 !py-0.5 text-xs"
				on:click={() => (view = 'text')}
				aria-label={t('View as text')}
				title={t('View as text')}
			>
				<Icon name="list" size="sm" />
			</button>
			<button
				type="button"
				class="genui-button genui-button-ghost !min-h-7 !px-2 !py-0.5 text-xs"
				on:click={copyText}
				aria-label={t('Copy as text')}
				title={t('Copy as text')}
			>
				<Icon name="file" size="sm" />
			</button>
		</div>
		{#if errorIssues.length}
			<p class="sr-only">{t('Some parts of this view were left out because they were invalid.')}</p>
		{/if}
	{:else}
		<div class="genui-surface px-4 py-3">
			{#if host.components.Markdown && projection}
				<svelte:component this={host.components.Markdown} id={`${id}-text`} content={projection} done={true} />
			{:else}
				<p class="whitespace-pre-wrap text-sm">{projection}</p>
			{/if}
			{#if policy.enabled && !renderFailed && !overLimit}
				<button type="button" class="genui-button genui-button-ghost mt-2 text-xs" on:click={() => (view = 'ui')}>
					<Icon name="grid" size="sm" />
					{t('Show interactive view')}
				</button>
			{/if}
		</div>
	{/if}
</section>

{#if host.components.ConfirmDialog}
	<svelte:component
		this={host.components.ConfirmDialog}
		bind:show={confirmShow}
		title={confirmRequest.title}
		message={confirmRequest.message}
		confirmLabel={confirmRequest.confirmLabel}
		onConfirm={() => settleConfirm(true)}
	/>
{/if}
