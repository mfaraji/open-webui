#!/usr/bin/env node
/**
 * Ashpazi RTL codemod: physical Tailwind classes -> logical ones, in upstream files.
 *
 *   node scripts/ashpazi/rtl-codemod.mjs            # rewrite every file listed in rtl-codemod.files.json
 *   node scripts/ashpazi/rtl-codemod.mjs --check    # list listed files that are not yet converted
 *   node scripts/ashpazi/rtl-codemod.mjs --list     # print the files
 *
 * Deterministic, so after an upstream merge: take upstream's version of each file, rerun this,
 * then re-apply the `ashpazi-hook` lines. Keep the whole change in one commit.
 *
 * Not touched on purpose: fractional offsets (`left-1/2`, used with translate for centring),
 * and anything outside class-like tokens (JS property access such as `rect.left`).
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const listPath = path.join(root, 'scripts', 'ashpazi', 'rtl-codemod.files.json');

/** Class-token rules. `(-?)` keeps a negative sign; variants (`sm:`, `rtl:`) stay in front. */
// Not after a word char, `.`, `$`, `/`, `-`; and not under an explicit `rtl:`/`ltr:` variant,
// where the physical side is the point.
const BEFORE = String.raw`(?<![\w.$/\-])(?<!\b(?:rtl|ltr):(?:[\w-]+:)*)`;
const VALUE = String.raw`(?=[\d\[(]|auto\b|px\b|full\b)(?![\d.]*\/\d)`; // not fractions like 1/2
export const RULES = [
	[new RegExp(`${BEFORE}(-?)ml-${VALUE}`, 'g'), '$1ms-'],
	[new RegExp(`${BEFORE}(-?)mr-${VALUE}`, 'g'), '$1me-'],
	[new RegExp(`${BEFORE}(-?)pl-${VALUE}`, 'g'), '$1ps-'],
	[new RegExp(`${BEFORE}(-?)pr-${VALUE}`, 'g'), '$1pe-'],
	[new RegExp(`${BEFORE}(-?)left-${VALUE}`, 'g'), '$1start-'],
	[new RegExp(`${BEFORE}(-?)right-${VALUE}`, 'g'), '$1end-'],
	[new RegExp(`${BEFORE}text-left(?![\\w-])`, 'g'), 'text-start'],
	[new RegExp(`${BEFORE}text-right(?![\\w-])`, 'g'), 'text-end'],
	[new RegExp(`${BEFORE}rounded-l(?=[-\\s"'\`}]|$)`, 'g'), 'rounded-s'],
	[new RegExp(`${BEFORE}rounded-r(?=[-\\s"'\`}]|$)`, 'g'), 'rounded-e'],
	[new RegExp(`${BEFORE}border-l(?=[-\\s"'\`}]|$)`, 'g'), 'border-s'],
	[new RegExp(`${BEFORE}border-r(?=[-\\s"'\`}]|$)`, 'g'), 'border-e']
];

const ICON = /\/components\/(icons\/|layout\/Sidebar\/icons\/)/;
// Directional chevrons/arrows get a slightly heavier default stroke (a design tweak, not RTL).
const HEAVY_STROKE = /\/components\/icons\/(ArrowLeft|ArrowRight|ChevronLeft|ChevronRight)\.svelte$/;

export function transform(file, source) {
	let out = source;
	for (const [re, to] of RULES) out = out.replace(re, to);
	if (ICON.test(file) && !out.includes('data-directional-icon')) {
		out = out.replace(/<svg(\s)/, '<svg data-directional-icon$1');
	}
	if (HEAVY_STROKE.test(file)) {
		out = out.replace("export let strokeWidth = '1.5';", "export let strokeWidth = '1.75';");
	}
	return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
	const files = JSON.parse(fs.readFileSync(listPath, 'utf8'));
	const mode = process.argv[2];
	if (mode === '--list') {
		console.log(files.join('\n'));
		process.exit(0);
	}
	let pending = 0;
	for (const rel of files) {
		const abs = path.join(root, rel);
		if (!fs.existsSync(abs)) {
			console.error(`missing: ${rel}`);
			pending++;
			continue;
		}
		const src = fs.readFileSync(abs, 'utf8');
		const out = transform(rel, src);
		if (out === src) continue;
		pending++;
		if (mode === '--check') console.log(`needs codemod: ${rel}`);
		else fs.writeFileSync(abs, out);
	}
	if (mode === '--check') process.exit(pending ? 1 : 0);
	console.log(`codemod applied to ${pending} file(s) of ${files.length}`);
}
