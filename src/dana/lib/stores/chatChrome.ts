/**
 * State shared between the top bar, the composer and the sheets. The top bar shows the model
 * pill, the model picker lives with the composer's selection state, so they talk through here.
 */
import { writable } from 'svelte/store';

/** The models selected in the open chat, mirrored from the composer's picker. */
export const pickedModels = writable<string[]>([]);

/** The model picker sheet. The top bar's pill opens it. */
export const modelSheetOpen = writable(false);
