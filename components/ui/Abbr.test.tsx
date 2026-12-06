// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { Abbr } from './Abbr';

afterEach(cleanup);

// A17 (Ivan's pick B, 2026-12-06): CPD and CME explain themselves on hover and on keyboard focus.
describe('Abbr', () => {
  it('renders an abbr with a dotted underline that a keyboard can reach', () => {
    render(<Abbr term="CPD" />);
    const el = screen.getByText('CPD');
    expect(el.tagName).toBe('ABBR');
    expect(el).toHaveAttribute('tabindex', '0');
    expect(el.className).toContain('decoration-dotted');
  });

  it('no longer uses the browser title attribute', () => {
    render(<><Abbr term="CPD" /><Abbr term="CME" /></>);
    expect(document.querySelector('[title]')).toBeNull();
  });

  it('shows the expansion in the tooltip when focused', async () => {
    render(<Abbr term="CME" />);
    screen.getByText('CME').focus();
    expect(await screen.findByText('Continuing medical education')).toBeInTheDocument();
  });
});
