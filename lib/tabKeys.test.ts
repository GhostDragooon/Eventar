import { describe, expect, it } from 'vitest';
import { nextTab } from './tabKeys';

const keys = ['all', 'talk', 'workshop'] as const;

describe('nextTab', () => {
  it('moves right and wraps from the last tab to the first', () => {
    expect(nextTab(keys, 'all', 'ArrowRight')).toBe('talk');
    expect(nextTab(keys, 'workshop', 'ArrowRight')).toBe('all');
  });
  it('moves left and wraps from the first tab to the last', () => {
    expect(nextTab(keys, 'talk', 'ArrowLeft')).toBe('all');
    expect(nextTab(keys, 'all', 'ArrowLeft')).toBe('workshop');
  });
  it('Home and End jump to the ends', () => {
    expect(nextTab(keys, 'talk', 'Home')).toBe('all');
    expect(nextTab(keys, 'talk', 'End')).toBe('workshop');
  });
  it('ignores every other key, so Tab still leaves the widget', () => {
    expect(nextTab(keys, 'talk', 'Tab')).toBeNull();
    expect(nextTab(keys, 'talk', 'Enter')).toBeNull();
  });
});
