// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';

import { Icon } from './Icon';

afterEach(cleanup);

describe('Icon', () => {
  it('hides a decorative icon from assistive tech', () => {
    const { container } = render(<Icon name="lock" />);
    expect(container.querySelector('svg')?.getAttribute('aria-hidden')).toBe('true');
  });

  it('keeps a labelled icon visible to assistive tech and exposes its title', () => {
    const { container } = render(<Icon name="lock" role="img" aria-label="Locked" title="Locked" />);
    const svg = container.querySelector('svg')!;
    expect(svg.getAttribute('aria-hidden')).toBeNull();
    expect(svg.getAttribute('aria-label')).toBe('Locked');
    expect(svg.querySelector('title')?.textContent).toBe('Locked');
  });

  it('is 1.5rem unless the call site sets a size, which wins', () => {
    const { container } = render(<><Icon name="add" /><Icon name="add" className="text-[calc(1rem*var(--text-scale))]" /></>);
    const [a, b] = [...container.querySelectorAll('svg')];
    expect(a.getAttribute('class')).toContain('text-[calc(1.5rem*var(--text-scale))]');
    expect(b.getAttribute('class')).not.toContain('text-[calc(1.5rem*var(--text-scale))]');
  });
});
