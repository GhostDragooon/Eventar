// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import { Input } from './input';
import { Textarea } from './textarea';
import { NativeSelect } from './native-select';

afterEach(cleanup);

// A13 (Ivan's pick A, 2026-12-06): a field the browser judges invalid after the person has used it gets the
// same red border and ring as aria-invalid. jsdom has no :user-invalid, so this pins the class string; the
// live frame proves the browser behaviour (Chrome matches it only after real typing, clearing, then Tab).
const PARTS = ['user-invalid:border-destructive', 'user-invalid:ring-3', 'user-invalid:ring-destructive/20'];

describe('user-invalid styling', () => {
  it.each([
    ['Input', () => render(<Input />).container.querySelector('input')!],
    ['Textarea', () => render(<Textarea />).container.querySelector('textarea')!],
    ['NativeSelect', () => render(<NativeSelect><option>a</option></NativeSelect>).container.querySelector('select')!],
  ])('%s turns red once the person has used it and it is invalid', (_n, mount) => {
    const cls = mount().className;
    for (const p of PARTS) expect(cls).toContain(p);
  });
});
