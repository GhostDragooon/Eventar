import { describe, expect, it } from 'vitest';
import { clusterByOverlap, groupByDay, layoutCluster } from './agenda';

// Agenda Stage A (2026-12-07): the parallel layout of the read-only agenda view. Times are UTC ISO strings, the
// form the database returns; `t('09:00')` is 1 December 2026 at that UTC time.
const t = (hm: string, day = '01') => `2026-12-${day}T${hm}:00.000Z`;
const s = (id: string, start: string, end: string) => ({ id, start_time: t(start), end_time: t(end) });
const cells = (l: ReturnType<typeof layoutCluster>) =>
  l.cells.map((c) => [c.block.id, c.column, c.firstSlice, c.lastSlice]);
const slices = (l: ReturnType<typeof layoutCluster>) =>
  l.slices.map(([a, b]) => `${a.slice(11, 16)}-${b.slice(11, 16)}`);

describe('layoutCluster: the worked examples', () => {
  it('1. one long session beside two short ones: two columns, two slices, the long card spans both', () => {
    const l = layoutCluster([s('S2', '09:00', '10:00'), s('S3', '10:00', '11:00'), s('S1', '09:00', '11:00')]);
    expect(l.columns).toBe(2);
    expect(slices(l)).toEqual(['09:00-10:00', '10:00-11:00']);
    expect(cells(l)).toEqual([['S1', 0, 0, 1], ['S2', 1, 0, 0], ['S3', 1, 1, 1]]);
  });

  it('2. staggered pair: three slices, each card spans two', () => {
    const l = layoutCluster([s('A', '09:00', '10:30'), s('B', '09:30', '11:00')]);
    expect(l.columns).toBe(2);
    expect(slices(l)).toEqual(['09:00-09:30', '09:30-10:30', '10:30-11:00']);
    expect(cells(l)).toEqual([['A', 0, 0, 1], ['B', 1, 1, 2]]);
  });

  it('3. three sessions with the same start and end: three columns, one slice', () => {
    const l = layoutCluster([s('X', '14:00', '15:00'), s('Y', '14:00', '15:00'), s('Z', '14:00', '15:00')]);
    expect(l.columns).toBe(3);
    expect(slices(l)).toEqual(['14:00-15:00']);
    expect(cells(l).map((c) => c[1])).toEqual([0, 1, 2]);
  });
});

describe('clusterByOverlap', () => {
  it('4. back-to-back sessions do not overlap: two clusters of one', () => {
    const c = clusterByOverlap([s('B', '10:00', '11:00'), s('A', '09:00', '10:00')]);
    expect(c.map((x) => x.map((b) => b.id))).toEqual([['A'], ['B']]);
  });

  it('joins a chain transitively: A overlaps B and B overlaps C, so all three are one cluster', () => {
    const c = clusterByOverlap([s('A', '09:00', '10:00'), s('C', '10:15', '11:00'), s('B', '09:30', '10:30')]);
    expect(c.map((x) => x.map((b) => b.id))).toEqual([['A', 'B', 'C']]);
  });

  it('a filter that hides one of two parallel sessions leaves a cluster of one', () => {
    const visible = [s('A', '09:00', '10:00'), s('B', '09:00', '10:00')].filter((b) => b.id !== 'B');
    const c = clusterByOverlap(visible);
    expect(c).toHaveLength(1);
    expect(layoutCluster(c[0]!).columns).toBe(1);
  });
});

describe('groupByDay', () => {
  it('groups by the event zone, not UTC: 16:30Z on 10 December is 11 December in Hong Kong', () => {
    const blocks = [
      { id: 'late', start_time: '2026-12-10T16:30:00.000Z', end_time: '2026-12-10T17:00:00.000Z' },
      { id: 'early', start_time: '2026-12-10T01:00:00.000Z', end_time: '2026-12-10T02:00:00.000Z' },
    ];
    expect(groupByDay(blocks, 'Asia/Hong_Kong')).toEqual([
      { day: '2026-12-10', blocks: [blocks[1]] },
      { day: '2026-12-11', blocks: [blocks[0]] },
    ]);
    expect(groupByDay(blocks, 'UTC').map((d) => d.day)).toEqual(['2026-12-10']);
  });

  it('follows a DST change: in London both 23:30Z on 24 October (BST) and 23:30Z on 25 October (GMT) fall on 25 October', () => {
    const blocks = [
      { id: 'bst', start_time: '2026-10-24T23:30:00.000Z', end_time: '2026-10-24T23:45:00.000Z' },
      { id: 'gmt', start_time: '2026-10-25T23:30:00.000Z', end_time: '2026-10-25T23:45:00.000Z' },
    ];
    expect(groupByDay(blocks, 'Europe/London').map((d) => [d.day, d.blocks.map((b) => b.id)])).toEqual([
      ['2026-10-25', ['bst', 'gmt']],
    ]);
  });
});
