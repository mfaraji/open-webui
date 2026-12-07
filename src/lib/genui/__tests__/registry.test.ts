import { describe, expect, it } from 'vitest';

import { registry } from '../components/registry';
import { COMPONENT_NAMES } from '../protocol/catalog';

describe('registry', () => {
	it('registers a renderer for every catalogued component', () => {
		expect(Object.keys(registry).sort()).toEqual([...COMPONENT_NAMES].sort());
		for (const component of Object.values(registry)) expect(component).toBeTruthy();
	});
});
