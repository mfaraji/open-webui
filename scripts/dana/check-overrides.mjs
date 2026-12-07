#!/usr/bin/env node
/**
 * Dana override drift check.
 *
 *   node scripts/dana/check-overrides.mjs                 # report drift (exit 1 on problems)
 *   node scripts/dana/check-overrides.mjs --adopt <src/lib/path> [--reason "..."]
 *        [--from-ref <ref>] [--upstream-ref <ref>]
 *   node scripts/dana/check-overrides.mjs --rebase <src/lib/path>
 *        (3-way merge upstream's change since the recorded blob into the override; conflicts get markers)
 *   node scripts/dana/check-overrides.mjs --record <src/lib/path> [--reason "..."] [--upstream-ref <ref>]
 *        (register a hand-written override without copying anything)
 *
 * manifest.json maps an upstream path (src/lib/...) to the git blob of the
 * upstream file the override was copied from. If the file in the tree no longer
 * hashes to that blob, upstream changed it and the override must be reviewed.
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const overridesDir = path.join(root, 'src', 'dana', 'overrides');
const manifestPath = path.join(overridesDir, 'manifest.json');
const LIB = 'src/lib/';

const git = (...args) => execFileSync('git', args, { cwd: root, encoding: 'utf8' }).trim();
const readManifest = () =>
	fs.existsSync(manifestPath) ? JSON.parse(fs.readFileSync(manifestPath, 'utf8')) : {};
const writeManifest = (m) => {
	const sorted = Object.fromEntries(Object.keys(m).sort().map((k) => [k, m[k]]));
	fs.writeFileSync(manifestPath, JSON.stringify(sorted, null, '\t') + '\n');
};

const walk = (dir) =>
	fs.existsSync(dir)
		? fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
				const p = path.join(dir, e.name);
				return e.isDirectory() ? walk(p) : [p];
			})
		: [];

const args = process.argv.slice(2);
const flag = (name) => {
	const i = args.indexOf(name);
	return i === -1 ? undefined : args[i + 1];
};

/** Rewrite relative imports that point into src/lib to `$lib/...` so the copy type-checks. */
function relocateImports(source, upstreamPath) {
	const dir = path.posix.dirname(upstreamPath);
	return source.replace(
		/(\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)(['"])(\.{1,2}\/[^'"]*)\2/g,
		(m, pre, q, spec) => {
			const abs = path.posix.normalize(path.posix.join(dir, spec));
			return abs.startsWith(LIB) ? `${pre}${q}$lib/${abs.slice(LIB.length)}${q}` : m;
		}
	);
}

if (args[0] === '--rebase') {
	const rel = args[1];
	const { transform } = await import('./rtl-codemod.mjs');
	const m = readManifest();
	const entry = m[rel];
	if (!entry) {
		console.error(`${rel} is not in the manifest`);
		process.exit(2);
	}
	const target = path.join(overridesDir, rel.slice(LIB.length));
	const norm = (text) => transform(rel, relocateImports(text, rel));
	const oldUpstream = execFileSync('git', ['cat-file', 'blob', entry.upstreamBlob], {
		cwd: root,
		encoding: 'utf8',
		maxBuffer: 1 << 28
	});
	const newUpstream = fs.readFileSync(path.join(root, rel), 'utf8');
	const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'dana-rebase-'));
	fs.writeFileSync(path.join(tmp, 'base'), norm(oldUpstream));
	fs.writeFileSync(path.join(tmp, 'theirs'), norm(newUpstream));
	fs.copyFileSync(target, path.join(tmp, 'ours'));
	let conflicts = 0;
	try {
		execFileSync('git', ['merge-file', '-L', 'override', '-L', 'old upstream', '-L', 'new upstream',
			path.join(tmp, 'ours'), path.join(tmp, 'base'), path.join(tmp, 'theirs')]);
	} catch (e) {
		conflicts = e.status ?? 1;
	}
	fs.copyFileSync(path.join(tmp, 'ours'), target);
	m[rel] = { ...entry, upstreamBlob: git('hash-object', rel) };
	writeManifest(m);
	console.log(`${conflicts ? `CONFLICTS(${conflicts})` : 'merged   '} ${rel}`);
	process.exit(0);
}

if (args[0] === '--record') {
	const rel = args[1];
	if (!rel?.startsWith(LIB)) {
		console.error(`--record expects a path under ${LIB}`);
		process.exit(2);
	}
	const upstreamRef = flag('--upstream-ref');
	const blob = upstreamRef ? git('rev-parse', `${upstreamRef}:${rel}`) : git('hash-object', rel);
	const m = readManifest();
	m[rel] = { upstreamBlob: blob, reason: flag('--reason') ?? '' };
	writeManifest(m);
	console.log(`recorded ${rel} (${blob.slice(0, 10)})`);
	process.exit(0);
}

if (args[0] === '--adopt') {
	const rel = args[1];
	if (!rel?.startsWith(LIB)) {
		console.error(`--adopt expects a path under ${LIB}`);
		process.exit(2);
	}
	const fromRef = flag('--from-ref');
	const upstreamRef = flag('--upstream-ref');
	const reason = flag('--reason') ?? '';
	const content = fromRef
		? execFileSync('git', ['show', `${fromRef}:${rel}`], { cwd: root, maxBuffer: 1 << 28 })
		: fs.readFileSync(path.join(root, rel));
	const target = path.join(overridesDir, rel.slice(LIB.length));
	fs.mkdirSync(path.dirname(target), { recursive: true });
	const text = /\.(svelte|ts|js)$/.test(rel)
		? relocateImports(content.toString('utf8'), rel)
		: content;
	fs.writeFileSync(target, text);
	const blob = upstreamRef ? git('rev-parse', `${upstreamRef}:${rel}`) : git('hash-object', rel);
	const m = readManifest();
	m[rel] = { upstreamBlob: blob, reason };
	writeManifest(m);
	console.log(`adopted ${rel} (${blob.slice(0, 10)})`);
	process.exit(0);
}

// --- check ---
const manifest = readManifest();
const problems = [];
const drifted = [];

for (const [rel, { upstreamBlob }] of Object.entries(manifest)) {
	const override = path.join(overridesDir, rel.slice(LIB.length));
	if (!fs.existsSync(override)) {
		problems.push(`manifest entry without override file: ${rel}`);
		continue;
	}
	const upstream = path.join(root, rel);
	if (!fs.existsSync(upstream)) {
		problems.push(`UPSTREAM FILE GONE: ${rel} (override is dead code or must move)`);
		continue;
	}
	if (git('hash-object', rel) !== upstreamBlob) drifted.push(rel);
}

for (const file of walk(overridesDir)) {
	const rel = LIB + path.relative(overridesDir, file).split(path.sep).join('/');
	if (file === manifestPath) continue;
	if (!manifest[rel]) problems.push(`override missing from manifest: ${rel}`);
}

const count = Object.keys(manifest).length;
console.log(`dana overrides: ${count}`);

// Hook lines in upstream files (marked `dana-hook`), so growth is visible in review.
const hooks = new Map();
for (const dir of ['src/lib', 'src/routes', 'src/app.html', 'src/tailwind.css']) {
	const abs = path.join(root, dir);
	const files = fs.existsSync(abs) && fs.statSync(abs).isDirectory() ? walk(abs) : [abs];
	for (const file of files) {
		if (!fs.existsSync(file) || !/\.(svelte|ts|js|html|css)$/.test(file)) continue;
		const n = (fs.readFileSync(file, 'utf8').match(/dana-hook/g) ?? []).length;
		if (n) hooks.set(path.relative(root, file), n);
	}
}
const hookTotal = [...hooks.values()].reduce((a, b) => a + b, 0);
console.log(`dana hooks in upstream files: ${hookTotal} marks in ${hooks.size} files`);
if (args.includes('--hooks')) for (const [f, n] of [...hooks].sort()) console.log(`  ${String(n).padStart(2)}  ${f}`);
if (drifted.length) {
	console.log(`\nupstream changed since the override was copied (review each):`);
	for (const rel of drifted) console.log(`  ~ ${rel}`);
}
if (problems.length) {
	console.log('');
	for (const p of problems) console.log(`  ! ${p}`);
}
if (!drifted.length && !problems.length) console.log('no drift');
process.exit(drifted.length || problems.length ? 1 : 0);
