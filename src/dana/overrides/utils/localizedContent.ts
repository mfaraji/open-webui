// Override of $lib/utils/localizedContent: upstream's module plus
//  - Persian-first / translated prompt suggestions
//  - model names with friendly aliases for raw model IDs ("picker names")
// Everything else is re-exported from upstream unchanged.
export * from '$lib/utils/localizedContent?upstream';
export { resolveLocalizedPromptSuggestions } from '$dana/lib/utils/promptSuggestions';
export { modelPickerName as resolveLocalizedModelName } from '$dana/lib/utils/modelNames';
