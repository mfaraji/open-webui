<script lang="ts">
	import { getContext } from 'svelte';

	import type { GenUINode, ResolvedProps } from '../../protocol/types';
	import { composeAnswers, normalizeQuestions, type Question } from '../../protocol/answers';
	import type { GenUIRuntime } from '../../runtime';
	import { uid } from './uid';

	export let node: GenUINode;
	export let props: ResolvedProps;
	$: void node;

	const rt = getContext<GenUIRuntime>('genui');
	const t = rt.host.t;
	const base = uid('questions');

	$: questions = normalizeQuestions((props.items ?? []) as Question[]);
	let dir: 'ltr' | 'rtl' | 'auto' = 'auto';
	$: dir = rt.host.direction
		? rt.host.direction(questions.map((question) => question.label).join(' '))
		: 'auto';

	// Answers live here, so a failed send leaves them in place.
	let answers: Record<string, string> = {};
	let status: 'idle' | 'sending' | 'sent' = 'idle';

	$: answered = questions.filter((question) => (answers[question.id] ?? '').trim());
	$: enabled = rt.canSendAnswers() && status === 'idle' && answered.length > 0;

	const submit = async (event: SubmitEvent) => {
		event.preventDefault();
		if (!enabled) return;
		status = 'sending';
		const outcome = await rt.sendAnswers(composeAnswers(questions, answers));
		if (outcome === 'sent') {
			status = 'sent';
			return;
		}
		status = 'idle';
		rt.host.notify(
			outcome === 'busy'
				? t('Wait for the reply to finish, then send your answers.')
				: t('Your answers could not be sent. Please try again.'),
			'error'
		);
	};
</script>

<form class="genui-questions flex flex-col gap-4" {dir} on:submit={submit} novalidate>
	{#each questions as question, index (question.id)}
		{@const id = `${base}-${index}`}
		{#if question.kind === 'choice'}
			<fieldset class="m-0 flex min-w-0 flex-col gap-2 border-0 p-0" disabled={status !== 'idle'}>
				<legend class="genui-question-label mb-2 p-0">{question.label}</legend>
				<div class="flex flex-wrap gap-2">
					{#each question.options ?? [] as option (option.value)}
						<label class="genui-choice" class:genui-choice-on={answers[question.id] === option.value}>
							<input
								type="radio"
								class="sr-only"
								name={id}
								value={option.value}
								bind:group={answers[question.id]}
							/>
							<bdi>{option.label}</bdi>
						</label>
					{/each}
				</div>
			</fieldset>
		{:else}
			<div class="flex flex-col gap-2">
				<label for={id} class="genui-question-label">{question.label}</label>
				<input
					{id}
					type="text"
					dir="auto"
					class="genui-field"
					maxlength="200"
					placeholder={question.placeholder ?? ''}
					disabled={status !== 'idle'}
					bind:value={answers[question.id]}
				/>
			</div>
		{/if}
	{/each}
	<button
		type="submit"
		class="genui-button genui-button-primary w-full"
		disabled={!enabled}
		aria-busy={status === 'sending'}
		title={rt.canSendAnswers() ? undefined : t('Not available here')}
		data-genui-questions-submit
	>
		<span dir="auto">
			{status === 'sent' ? t('Answers sent') : status === 'sending' ? t('Sending…') : (props.submitLabel ?? t('Send answers'))}
		</span>
	</button>
</form>
