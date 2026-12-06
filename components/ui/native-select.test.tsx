// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { NativeSelect } from './native-select';

afterEach(cleanup);

describe('NativeSelect', () => {
  it('renders a real select with the Input look: 44px tall, no native arrow, room for the chevron', () => {
    render(
      <NativeSelect aria-label="Body" defaultValue="b">
        <option value="a">A</option>
        <option value="b">B</option>
      </NativeSelect>,
    );
    const select = screen.getByRole('combobox', { name: 'Body' });
    expect(select.tagName).toBe('SELECT');
    expect(select.className).toContain('h-11');
    expect(select.className).toContain('appearance-none');
    expect(select.className).toContain('pr-9');
  });

  it('draws one decorative chevron that cannot take the click', () => {
    const { container } = render(
      <NativeSelect aria-label="Body">
        <option value="a">A</option>
      </NativeSelect>,
    );
    const chevrons = container.querySelectorAll('svg');
    expect(chevrons).toHaveLength(1);
    expect(chevrons[0].getAttribute('aria-hidden')).toBe('true');
    expect(chevrons[0].getAttribute('class')).toContain('pointer-events-none');
  });

  it('forwards value, onChange and disabled to the select', () => {
    const onChange = vi.fn();
    render(
      <NativeSelect aria-label="Body" value="a" onChange={onChange} disabled>
        <option value="a">A</option>
        <option value="b">B</option>
      </NativeSelect>,
    );
    const select = screen.getByRole('combobox', { name: 'Body' }) as HTMLSelectElement;
    expect(select.disabled).toBe(true);
    expect(select.value).toBe('a');
    fireEvent.change(select, { target: { value: 'b' } });
    expect(onChange).toHaveBeenCalledTimes(1);
  });

  it('puts the caller className on the wrapper so layout classes (mt-xs) move the whole control', () => {
    const { container } = render(
      <NativeSelect aria-label="Body" className="mt-xs">
        <option value="a">A</option>
      </NativeSelect>,
    );
    expect((container.firstElementChild as HTMLElement).className).toContain('mt-xs');
  });
});
