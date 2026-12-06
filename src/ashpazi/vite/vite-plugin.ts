/**
 * Ashpazi override layer.
 *
 * Any module resolved to `src/lib/<path>` is replaced by
 * `src/ashpazi/overrides/<path>` when that file exists. Matching happens on the
 * *resolved* path, so `$lib/...` and relative imports are both covered.
 *
 * - An override can import the original with a `?upstream` suffix (the resolved id keeps a marker):
 *       import Upstream from '$lib/components/chat/Navbar.svelte?upstream';
 * - Relative imports inside an override are resolved as if the file still lived
 *   at its original location, so a verbatim copy keeps working.
 * - `ASHPAZI_UI=0` turns the layer off: plain upstream UI, no Ashpazi theme.
 *
 * See UPSTREAM.md ("Ashpazi overlay").
 */
import fs from 'node:fs';
import path from 'node:path';
import type { Plugin } from 'vite';

const UPSTREAM = '?upstream';
// Resolved form of an `?upstream` import. Tools that re-resolve an already resolved id (vitest's
// vite-node does) must not redirect it again, so the marker stays on the id.
const UPSTREAM_ID = '?ashpazi-upstream';

export interface AshpaziOptions {
	/** Project root; defaults to process.cwd(). */
	root?: string;
	/** Force the switch; defaults to `process.env.ASHPAZI_UI !== '0'`. */
	enabled?: boolean;
}

export function ashpaziEnabled(): boolean {
	return process.env.ASHPAZI_UI !== '0';
}

export function ashpaziOverrides(options: AshpaziOptions = {}): Plugin {
	const root = path.resolve(options.root ?? process.cwd());
	const enabled = options.enabled ?? ashpaziEnabled();
	const libDir = path.join(root, 'src', 'lib');
	const overridesDir = path.join(root, 'src', 'ashpazi', 'overrides');
	const themeIndex = path.join('src', 'ashpazi', 'theme', 'index.css');
	const themeEmpty = path.join(root, 'src', 'ashpazi', 'theme', 'empty.css');

	const under = (dir: string, file: string) => file.startsWith(dir + path.sep);
	const splitQuery = (id: string): [string, string] => {
		const i = id.search(/[?#]/);
		return i === -1 ? [id, ''] : [id.slice(0, i), id.slice(i)];
	};

	const overrideFor = (file: string): string | null => {
		if (!under(libDir, file)) return null;
		const candidate = path.join(overridesDir, path.relative(libDir, file));
		return fs.existsSync(candidate) ? candidate : null;
	};

	return {
		name: 'ashpazi-overrides',
		enforce: 'pre',

		async resolveId(source, importer, opts) {
			// The theme entry is always importable; the switch only empties it.
			if (!enabled) {
				if (source.endsWith('ashpazi/theme/index.css') || source.endsWith(themeIndex)) {
					return themeEmpty;
				}
			}

			if (source.endsWith(UPSTREAM_ID)) return null;
			const wantsUpstream = source.endsWith(UPSTREAM);
			if (!enabled && !wantsUpstream) return null;
			if (!importer || source.startsWith('\0') || importer.startsWith('\0')) return null;

			let target = wantsUpstream ? source.slice(0, -UPSTREAM.length) : source;

			// Relative import inside an override: resolve from the original location.
			let from = importer;
			const [importerFile] = splitQuery(importer);
			if (target.startsWith('.') && under(overridesDir, importerFile)) {
				const mirror = path.join(libDir, path.relative(overridesDir, importerFile));
				const sibling = path.resolve(path.dirname(importerFile), target.replace(/[?#].*$/, ''));
				// Prefer a sibling inside overrides/ if one exists, otherwise the upstream one.
				if (!fs.existsSync(sibling)) from = mirror;
			}

			const resolved = await this.resolve(target, from, { ...opts, skipSelf: true });
			if (!resolved || resolved.external) return resolved;
			if (wantsUpstream) return { ...resolved, id: resolved.id + UPSTREAM_ID };
			if (!enabled) return resolved;

			const [file, query] = splitQuery(resolved.id);
			const override = overrideFor(file);
			return override ? { ...resolved, id: override + query } : resolved;
		}
	};
}
