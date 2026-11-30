<script lang="ts">
	// Dev-only playground: renders fixture messages through the real chat Markdown pipeline
	// (Markdown -> MarkdownTokens -> GenUIFence), optionally simulating token streaming.
	import { onDestroy, onMount, setContext } from 'svelte';
	import { page } from '$app/stores';

	import Markdown from '$lib/components/chat/Messages/Markdown.svelte';

	const fixtures = import.meta.glob('/src/lib/genui/__tests__/fixtures/*.md', {
		query: '?raw',
		import: 'default',
		eager: true
	}) as Record<string, string>;
	const outputs = import.meta.glob('/src/lib/genui/__tests__/fixtures/*.output.json', {
		import: 'default',
		eager: true
	}) as Record<string, unknown>;

	const params = $page.url.searchParams;
	const name = params.get('fixture') ?? 'weather';
	const stream = params.get('stream') === '1';
	const interactive = params.get('interactive') !== '0';
	// Evaluation mode: tests/genui-e2e/eval.e2e.ts injects a recorded model response.
	const evalInput = (window as unknown as { __genuiEvalInput?: { content: string; output: unknown[] } })
		.__genuiEvalInput;
	const full = evalInput
		? evalInput.content
		: (fixtures[`/src/lib/genui/__tests__/fixtures/${name}.md`] ?? `Unknown fixture ${name}`);
	const output = evalInput
		? evalInput.output
		: (outputs[`/src/lib/genui/__tests__/fixtures/${name}.output.json`] ?? []);

	setContext('genui-message', { output, interactive });

	let content = stream ? '' : full;
	let done = !stream;
	let timer: ReturnType<typeof setInterval> | undefined;

	// Test hooks read by tests/genui-e2e.
	const hooks = window as unknown as {
		__genuiMessages?: unknown[];
		__genuiStreamed?: number;
		__genuiDone?: boolean;
	};

	// Records what generated UI posts to the chat (Chat.svelte is not mounted here).
	const messages: unknown[] = [];
	const onMessage = (event: MessageEvent) => {
		if (event.origin === window.origin && typeof event.data?.type === 'string') {
			messages.push(event.data);
			hooks.__genuiMessages = messages;
		}
	};

	onMount(() => {
		hooks.__genuiMessages = messages;
		window.addEventListener('message', onMessage);
		if (stream) {
			const step = Number(params.get('chunk') ?? 24);
			let index = 0;
			timer = setInterval(() => {
				index = Math.min(full.length, index + step);
				content = full.slice(0, index);
				hooks.__genuiStreamed = index;
				if (index >= full.length) {
					clearInterval(timer);
					done = true;
					hooks.__genuiDone = true;
				}
			}, Number(params.get('interval') ?? 30));
		} else {
			hooks.__genuiDone = true;
		}
	});

	onDestroy(() => {
		clearInterval(timer);
		window.removeEventListener('message', onMessage);
	});
</script>

<main class="mx-auto w-full max-w-3xl p-4 text-gray-900 dark:text-gray-100" data-testid="playground">
	<div class="markdown-prose w-full" id="message">
		<Markdown id="playground-message" {content} {done} save={false} preview={interactive} />
	</div>
</main>
