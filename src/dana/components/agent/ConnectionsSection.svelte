<script lang="ts">
	// What the assistant may do with each connected app. Every mode shown here is enforced by the server
	// (utils/dana_policy.py): Never removes the action from the assistant, Ask first puts it on an approval
	// card, Allowed runs it. Scheduled work never runs a change without asking, whatever is set here.
	import { getContext, onMount } from 'svelte';
	import type { Writable } from 'svelte/store';
	import type { i18n as i18nType } from 'i18next';
	import { toast } from 'svelte-sonner';

	import { danaToken } from '$dana/lib/auth';
	import { deleteOAuthSession } from '$lib/apis/auths';
	import { initiateOAuthRedirect } from '$lib/apis/configs';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import { humanToolName } from '$dana/lib/toolLabels';
	import {
		getConnections,
		setConnectionMode,
		type ConnectionApp,
		type Mode
	} from '$dana/lib/apis/danaConnections';
	import {
		groupTools,
		hasOwnSignIn,
		modeLabel,
		modesFor,
		oauthServerId,
		toolNote,
		withClassMode,
		withToolMode
	} from '$dana/lib/connections';

	export let sectionClass = '';
	export let sectionTitle = '';

	const i18n = getContext<Writable<i18nType>>('i18n');

	let apps: ConnectionApp[] = [];
	let webSearch: Mode = 'allow';
	let loading = true;
	let failed = false;
	let busy = '';

	const selectClass =
		'min-h-9 rounded-lg border border-border bg-surface px-2 text-xs focus-visible:outline-2 focus-visible:outline-(--dana-focus) pointer-coarse:min-h-11';
	const buttonClass =
		'inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-xs font-medium transition hover:bg-black/[0.035] disabled:opacity-60 dark:hover:bg-white/[0.045] pointer-coarse:min-h-11 focus-ring';

	const load = async () => {
		loading = true;
		failed = false;
		try {
			const result = await getConnections(danaToken());
			apps = result.apps;
			webSearch = result.web_search;
		} catch {
			failed = true;
		} finally {
			loading = false;
		}
	};

	// Shown at once, saved on the server, and put back from the server if saving fails.
	const save = async (serverId: string, scope: string, mode: Mode | null, update: () => void) => {
		update();
		try {
			await setConnectionMode(danaToken(), serverId, scope, mode);
		} catch (error) {
			toast.error(`${error instanceof Error ? error.message : $i18n.t('Could not save')}`);
			await load();
		}
	};

	const onClass = (app: ConnectionApp, kind: 'read' | 'change', event: Event) => {
		const mode = (event.currentTarget as HTMLSelectElement).value as Mode;
		return save(app.id, kind, mode, () => (apps = withClassMode(apps, app.id, kind, mode)));
	};

	const onTool = (app: ConnectionApp, name: string, event: Event) => {
		const value = (event.currentTarget as HTMLSelectElement).value;
		const mode = (value || null) as Mode | null;
		return save(app.id, `tool:${name}`, mode, () => (apps = withToolMode(apps, app.id, name, mode)));
	};

	const onWeb = (event: Event) => {
		const mode = (event.currentTarget as HTMLSelectElement).value as Mode;
		return save('builtin', 'web_search', mode, () => (webSearch = mode));
	};

	const connect = (app: ConnectionApp) =>
		initiateOAuthRedirect({
			id: `server:mcp:${app.id}`,
			serverId: oauthServerId(app.id),
			authType: 'mcp'
		});

	const disconnect = async (app: ConnectionApp) => {
		busy = app.id;
		try {
			await deleteOAuthSession(danaToken(), `mcp:${oauthServerId(app.id)}`);
			toast.success($i18n.t('Disconnected'));
			await load();
		} catch (error) {
			toast.error(`${error || $i18n.t('Failed to disconnect')}`);
		} finally {
			busy = '';
		}
	};

	onMount(load);
</script>

<section class={sectionClass} aria-labelledby="settings-connections">
	<h2 id="settings-connections" class={sectionTitle}>{$i18n.t('Connections and permissions')}</h2>
	<p class="text-sm leading-6" dir="auto">
		{$i18n.t(
			'The assistant picks the connected apps a request needs. Reading is allowed by default. Anything that changes something outside Dana asks you first, unless you allow that one action.'
		)}
	</p>
	<p class="text-xs leading-5 text-muted" dir="auto">
		{$i18n.t('Scheduled work always asks before it changes anything outside Dana.')}
	</p>

	{#if loading}
		<Spinner className="size-4" />
	{:else if failed}
		<div class="flex items-center gap-3">
			<p class="text-sm text-muted">{$i18n.t('Could not load your apps.')}</p>
			<button type="button" class={buttonClass} on:click={load}>{$i18n.t('Try again')}</button>
		</div>
	{:else}
		<div class="flex items-center justify-between gap-3 rounded-xl border border-border p-3">
			<label for="conn-web" class="min-w-0 text-sm font-medium">{$i18n.t('Web search')}</label>
			<select id="conn-web" class={selectClass} value={webSearch} on:change={onWeb}>
				{#each modesFor('web_search') as mode (mode)}
					<option value={mode}>{modeLabel(mode, $i18n.t)}</option>
				{/each}
			</select>
		</div>

		{#if apps.length === 0}
			<p class="text-sm text-muted">{$i18n.t('No apps are available to you yet.')}</p>
		{/if}

		{#each apps as app (app.id)}
			{@const grouped = groupTools(app.tools)}
			<div class="flex flex-col gap-3 rounded-xl border border-border p-3">
				<div class="flex items-center justify-between gap-3">
					<div class="min-w-0">
						<p class="truncate text-sm font-medium" dir="auto">{app.name}</p>
						<p class="text-xs text-muted">
							{app.connected ? $i18n.t('Connected') : $i18n.t('Not connected')}
						</p>
					</div>
					{#if hasOwnSignIn(app)}
						{#if app.connected}
							<button type="button" class={buttonClass} disabled={busy === app.id} on:click={() => disconnect(app)}>
								{#if busy === app.id}<Spinner className="size-3.5" />{/if}
								{$i18n.t('Disconnect')}
							</button>
						{:else}
							<button type="button" class={buttonClass} on:click={() => connect(app)}>
								{$i18n.t('Connect')}
							</button>
						{/if}
					{/if}
				</div>

				{#if app.connected}
					<div class="flex items-center justify-between gap-3">
						<label for="conn-{app.id}-read" class="text-sm">{$i18n.t('Reading')}</label>
						<select id="conn-{app.id}-read" class={selectClass} value={app.read} on:change={(e) => onClass(app, 'read', e)}>
							{#each modesFor('read') as mode (mode)}
								<option value={mode}>{modeLabel(mode, $i18n.t)}</option>
							{/each}
						</select>
					</div>
					<div class="flex items-center justify-between gap-3">
						<label for="conn-{app.id}-change" class="text-sm">{$i18n.t('Making changes')}</label>
						<select id="conn-{app.id}-change" class={selectClass} value={app.change} on:change={(e) => onClass(app, 'change', e)}>
							{#each modesFor('change') as mode (mode)}
								<option value={mode}>{modeLabel(mode, $i18n.t)}</option>
							{/each}
						</select>
					</div>

					{#if app.tools === null}
						<p class="text-xs text-muted" dir="auto">
							{$i18n.t('This app did not answer, so its actions are not listed now.')}
						</p>
					{:else if app.tools.length > 0}
						<details class="text-sm">
							<summary class="cursor-pointer text-xs font-medium focus-ring">
								{$i18n.t('Actions one by one')}
							</summary>
							<p class="py-2 text-xs leading-5 text-muted" dir="auto">
								{$i18n.t('Allowing a change here lets the assistant do that one action without asking. Scheduled work still asks.')}
							</p>
							<ul class="flex flex-col gap-2">
								{#each [...grouped.read, ...grouped.change] as tool (tool.name)}
									<li class="flex items-center justify-between gap-3">
										<div class="min-w-0">
											<p class="truncate text-sm" dir="auto">{humanToolName(tool.name)}</p>
											<p class="text-xs text-muted" dir="auto">{toolNote(tool, $i18n.t)}</p>
										</div>
										<select
											class={selectClass}
											aria-label={humanToolName(tool.name)}
											value={tool.custom ? tool.mode : ''}
											on:change={(e) => onTool(app, tool.name, e)}
										>
											<option value="">{$i18n.t('Default')} · {modeLabel(tool.kind === 'read' ? 'allow' : 'ask', $i18n.t)}</option>
											{#each modesFor('tool') as mode (mode)}
												<option value={mode}>{modeLabel(mode, $i18n.t)}</option>
											{/each}
										</select>
									</li>
								{/each}
							</ul>
						</details>
					{/if}
				{/if}
			</div>
		{/each}
	{/if}
</section>
