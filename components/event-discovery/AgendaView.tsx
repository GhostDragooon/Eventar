'use client';

import { useEffect, useMemo, useState } from 'react';
import {
  clusterByOverlap, groupByDay, isSessionBlockKind, labelForBlockKind, layoutCluster, type AgendaTopic,
} from '@/lib/agenda';
import { nextTab } from '@/lib/tabKeys';
import { cn } from '@/lib/utils';
import { toggleVariants } from '@/components/ui/toggle';

export type AgendaBlock = {
  id: string;
  kind: string;
  title: string;
  host: string | null;
  topics: unknown;
  start_time: string;
  end_time: string;
};

// Public agenda, option B (Ivan's pick, 2026-12-08): tinted time column, day tabs, a session type filter, Now and
// Next on the live day, parallel sessions side by side when the panel is wide enough. All times are in the event's
// own zone (events.timezone), never the viewer's.

function parts(iso: string, timeZone: string) {
  return Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
      hourCycle: 'h23', timeZone,
    }).formatToParts(new Date(iso)).map((p) => [p.type, p.value]),
  );
}

// The instant as the venue's wall clock with its offset, for <time datetime>: "2026-12-10T09:00:00+08:00".
// lib/tz has isoInTz, but that module imports tz-lookup, which must not reach the client bundle.
function offsetMinutes(iso: string, timeZone: string) {
  const p = parts(iso, timeZone);
  const wall = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second);
  return Math.round((wall - Math.floor(Date.parse(iso) / 1000) * 1000) / 60_000);
}
function isoWithOffset(iso: string, timeZone: string): string {
  const p = parts(iso, timeZone);
  const off = offsetMinutes(iso, timeZone);
  const a = Math.abs(off);
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}:${p.second}${off < 0 ? '-' : '+'}${String(Math.floor(a / 60)).padStart(2, '0')}:${String(a % 60).padStart(2, '0')}`;
}

function Clock({ iso, timeZone }: { iso: string; timeZone: string }) {
  const p = parts(iso, timeZone);
  return <time dateTime={isoWithOffset(iso, timeZone)}>{`${p.hour}:${p.minute}`}</time>;
}

function Range({ start, end, timeZone }: { start: string; end: string; timeZone: string }) {
  return (
    <>
      <Clock iso={start} timeZone={timeZone} /> – <Clock iso={end} timeZone={timeZone} />
    </>
  );
}

function dayKey(ms: number, timeZone: string) {
  const p = parts(new Date(ms).toISOString(), timeZone);
  return `${p.year}-${p.month}-${p.day}`;
}

// Labels are built from fixed names, not toLocaleDateString: browsers ship different ICU data ("Sep" or "Sept",
// "HKT" or "GMT+8"), and a label that differs between the server and the browser breaks hydration.
const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
// day keys are calendar dates (YYYY-MM-DD); read them at noon UTC so no zone can move the date
function dayParts(day: string) {
  const d = new Date(`${day}T12:00:00Z`);
  return { weekday: WEEKDAYS[d.getUTCDay()], date: d.getUTCDate(), month: MONTHS[d.getUTCMonth()], year: d.getUTCFullYear() };
}
function dayTabLabel(day: string) {
  const d = dayParts(day);
  return `${d.weekday.slice(0, 3)} ${d.date} ${d.month.slice(0, 3)}`;
}
function dayHeading(day: string) {
  const d = dayParts(day);
  return `${d.date} ${d.month} ${d.year} (${d.weekday})`;
}
function zoneLabel(iso: string, timeZone: string) {
  const off = offsetMinutes(iso, timeZone);
  const a = Math.abs(off);
  return off === 0 ? 'GMT' : `GMT${off < 0 ? '-' : '+'}${Math.floor(a / 60)}${a % 60 ? `:${String(a % 60).padStart(2, '0')}` : ''}`;
}

const TIME_CELL = 'rounded-control bg-primary-container p-sm text-center text-label-md font-semibold tabular-nums text-on-primary-container';
const BADGE = 'text-trim inline-flex items-center gap-xs h-8 rounded-full px-sm text-label-md font-semibold';
const ROW = 'grid grid-cols-[7.25rem_minmax(0,1fr)] gap-md';

// Columns side by side need 7.25rem of time column plus 11rem and a 1rem gap per column; below that the cluster
// stacks and each session shows its own time. Container queries in rem, so text zoom moves the switch too. Class
// strings are spelled out so Tailwind sees them. ponytail: four or more columns always stack (the agenda is at most
// 48rem wide); add a row here if the breakout ever widens.
const SIDE_BY_SIDE: Record<number, { grid: string; show: string; hide: string; cell: string }> = {
  2: { grid: '@min-[31.25rem]:grid @min-[31.25rem]:gap-x-md', show: '@min-[31.25rem]:block', hide: '@min-[31.25rem]:hidden', cell: '@min-[31.25rem]:flex' },
  3: { grid: '@min-[43.25rem]:grid @min-[43.25rem]:gap-x-md', show: '@min-[43.25rem]:block', hide: '@min-[43.25rem]:hidden', cell: '@min-[43.25rem]:flex' },
};

function NowBadge({ className }: { className?: string }) {
  return (
    <span className={cn(BADGE, 'bg-primary text-on-primary', className)}>
      <span aria-hidden className="h-[0.375rem] w-[0.375rem] rounded-full bg-on-primary" />
      Now
    </span>
  );
}

function SessionCard({ b, timeZone, now, rangeClass }: { b: AgendaBlock; timeZone: string; now: boolean; rangeClass?: string }) {
  const range = rangeClass !== undefined && (
    <p className={cn('m-0 text-label-md font-semibold tabular-nums', rangeClass)}>
      <Range start={b.start_time} end={b.end_time} timeZone={timeZone} />
    </p>
  );
  if (!isSessionBlockKind(b.kind)) {
    return (
      <div className="flex-1 flex flex-col gap-xs rounded-card border border-primary/40 bg-primary-container px-md py-sm text-on-primary-container">
        {range}
        <p className="m-0 font-body-md text-body-md font-semibold">{b.title}</p>
        {now && <NowBadge className="self-start" />}
      </div>
    );
  }
  const items = ((Array.isArray(b.topics) ? b.topics : []) as AgendaTopic[]).filter((t) => t.title || t.speaker_name);
  return (
    <div className="flex-1 min-w-0 flex flex-col gap-sm rounded-card border border-outline-variant bg-surface-container-lowest p-md">
      {range && <div className="text-on-surface-variant">{range}</div>}
      <h4 className="m-0 font-body-md text-body-md font-semibold text-on-surface [overflow-wrap:anywhere]">{b.title}</h4>
      <div className="flex flex-wrap gap-sm">
        <span className={cn(BADGE, 'bg-surface-container-high text-on-surface-variant')}>{labelForBlockKind(b.kind)}</span>
        {now && <NowBadge />}
      </div>
      {b.host && (
        <p className="m-0 font-body-md text-body-md text-on-surface">
          <span className="text-on-surface-variant">Host:</span> {b.host}
        </p>
      )}
      {items.length > 0 && (
        <ul className="m-0 p-0 list-none flex flex-col gap-sm">
          {items.map((t, i) => (
            <li key={i} className="flex flex-col font-body-md text-body-md">
              {t.title && <span className="text-on-surface">{t.title}</span>}
              {t.speaker_name && <span className="font-semibold text-on-surface">{t.speaker_name}</span>}
              {t.speaker_credential && <span className="text-on-surface-variant">{t.speaker_credential}</span>}
              {t.speaker_affiliation && <span className="text-on-surface-variant">{t.speaker_affiliation}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Cluster({ blocks, timeZone, nowIds }: { blocks: AgendaBlock[]; timeZone: string; nowIds: Set<string> }) {
  const L = layoutCluster(blocks);
  if (L.columns === 1) {
    return L.cells.map(({ block: b }) => (
      <li key={b.id} className={ROW}>
        <div className={TIME_CELL}><Range start={b.start_time} end={b.end_time} timeZone={timeZone} /></div>
        <SessionCard b={b} timeZone={timeZone} now={nowIds.has(b.id)} />
      </li>
    ));
  }
  const q = SIDE_BY_SIDE[L.columns];
  const label = `${L.columns} parallel sessions`;
  // DOM order is start order, so the stacked view reads top to bottom; the grid places cells explicitly.
  const cells = L.cells.slice().sort((a, b) =>
    Date.parse(a.block.start_time) - Date.parse(b.block.start_time) || a.column - b.column);
  return (
    <li
      className={cn('flex flex-col gap-sm', q?.grid)}
      style={{ gridTemplateColumns: `7.25rem repeat(${L.columns}, minmax(0, 1fr))` }}
      data-parallel={L.columns}
    >
      <p className={cn('m-0 text-label-md font-semibold text-on-surface-variant', q?.hide)}>{L.columns} sessions at the same time</p>
      {L.slices.map(([start, end], i) => (
        <div key={start} aria-hidden className={cn(TIME_CELL, 'hidden', q?.show)} style={{ gridColumn: 1, gridRow: i + 1 }}>
          <Range start={start} end={end} timeZone={timeZone} />
        </div>
      ))}
      <ol role="list" aria-label={label} className="contents">
        {cells.map((c) => (
          <li
            key={c.block.id}
            className={cn(ROW, 'flex-col', q?.cell)}
            style={{ gridColumn: c.column + 2, gridRow: `${c.firstSlice + 1} / ${c.lastSlice + 2}` }}
          >
            <div className={cn(TIME_CELL, q?.hide)}>
              <Range start={c.block.start_time} end={c.block.end_time} timeZone={timeZone} />
            </div>
            <SessionCard
              b={c.block}
              timeZone={timeZone}
              now={nowIds.has(c.block.id)}
              rangeClass={cn('hidden', L.slices.length > 1 && q?.show)}
            />
          </li>
        ))}
      </ol>
    </li>
  );
}

export function AgendaView({ blocks, timeZone }: { blocks: AgendaBlock[]; timeZone: string }) {
  const days = useMemo(() => groupByDay(blocks, timeZone), [blocks, timeZone]);
  const keys = days.map((d) => d.day);
  const [day, setDay] = useState(keys[0]);
  const [type, setType] = useState('all');
  // A new day always starts on All (Ivan's pick, 2026-12-08), so a type never carries over silently.
  const pickDay = (d: string) => {
    if (d !== day) setType('all');
    setDay(d);
  };
  // The clock is read only after mount, so the server HTML and the first client render match.
  const [nowMs, setNowMs] = useState<number | null>(null);
  useEffect(() => {
    // The first tick opens the day that is live now, once; later ticks only move the clock.
    let first = true;
    const tick = () => {
      const now = Date.now();
      setNowMs(now);
      if (!first) return;
      first = false;
      const live = dayKey(now, timeZone);
      setDay((d) => (keys.includes(live) ? live : d));
    };
    tick();
    const id = setInterval(tick, 30_000);
    return () => clearInterval(id);
    // keys is derived from blocks, which do not change after the page loads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [timeZone]);

  const cur = days.find((d) => d.day === day) ?? days[0];
  if (!cur) return null;
  const types = [...new Set(cur.blocks.filter((b) => isSessionBlockKind(b.kind)).map((b) => b.kind))];
  const shownType = type === 'all' || types.includes(type) ? type : 'all';
  const visible = cur.blocks.filter((b) => !isSessionBlockKind(b.kind) || shownType === 'all' || b.kind === shownType);

  const live = nowMs !== null && dayKey(nowMs, timeZone) === cur.day;
  const sessions = cur.blocks.filter((b) => isSessionBlockKind(b.kind));
  const t = nowMs ?? 0;
  // Breaks count as Now ("Now: Morning break"); Next names only sessions.
  const running = live ? cur.blocks.filter((b) => Date.parse(b.start_time) <= t && t < Date.parse(b.end_time)) : [];
  const upcoming = live ? sessions.filter((b) => Date.parse(b.start_time) > t) : [];
  const nextAt = upcoming.length ? Math.min(...upcoming.map((b) => Date.parse(b.start_time))) : null;
  const next = upcoming.filter((b) => Date.parse(b.start_time) === nextAt);
  const nowIds = new Set(running.map((b) => b.id));
  const multiDay = days.length > 1;

  return (
    <section className="flex flex-col gap-md" aria-labelledby="agenda-heading">
      <h2 id="agenda-heading" className="font-title-lg text-title-lg text-on-surface m-0">Agenda</h2>
      {multiDay && (
        <div role="tablist" aria-label="Event days" className="flex items-center gap-sm overflow-x-auto border-b border-outline-variant">
          {days.map((d) => {
            const active = d.day === cur.day;
            return (
              // <div role="tab">, as on /events (host button styling clobbers the tab look)
              <div
                key={d.day}
                id={`agenda-tab-${d.day}`}
                role="tab"
                tabIndex={active ? 0 : -1}
                aria-selected={active}
                aria-controls="agenda-panel"
                onClick={() => pickDay(d.day)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    pickDay(d.day);
                    return;
                  }
                  const n = nextTab(keys, d.day, e.key);
                  if (n) {
                    e.preventDefault();
                    pickDay(n);
                    document.getElementById(`agenda-tab-${n}`)?.focus();
                  }
                }}
                className={cn(
                  // The row scrolls sideways, which also clips anything outside a tab, so the focus ring is drawn inside it.
                  'shrink-0 h-11 inline-flex items-center px-sm border-b-[0.125rem] cursor-pointer text-body-lg font-semibold transition-colors focus-visible:outline-offset-[-0.125rem]',
                  active
                    ? 'border-[color:var(--on-primary-container)] text-on-surface'
                    : 'border-transparent text-on-surface-variant hover:text-on-surface',
                )}
              >
                {dayTabLabel(d.day)}
              </div>
            );
          })}
        </div>
      )}
      <div
        id="agenda-panel"
        role={multiDay ? 'tabpanel' : undefined}
        aria-labelledby={multiDay ? `agenda-tab-${cur.day}` : undefined}
        className="@container flex flex-col gap-md"
      >
        <div className="flex flex-col gap-xs">
          <h3 className="m-0 font-body-lg text-body-lg font-semibold text-on-surface">{dayHeading(cur.day)}</h3>
          <p className="m-0 font-body-md text-body-md text-on-surface-variant">
            All times in {timeZone} ({zoneLabel(cur.blocks[0].start_time, timeZone)}).
          </p>
        </div>
        <div aria-live="polite">
          {live && (running.length > 0 || next.length > 0) && (
            <div className="rounded-card bg-surface-container-low p-md flex flex-col gap-sm">
              {running.length > 0 && (
                <p className="m-0 font-body-md text-body-md text-on-surface">
                  <span className="font-semibold">Now:</span> {running.map((b) => b.title).join('; ')}
                </p>
              )}
              {next.length > 0 && (
                <p className="m-0 font-body-md text-body-md text-on-surface">
                  <span className="font-semibold">Next, at <Clock iso={next[0].start_time} timeZone={timeZone} />:</span>{' '}
                  {next.map((b) => b.title).join('; ')}
                </p>
              )}
            </div>
          )}
        </div>
        {/* The filter shows only on a day with two types or more and four sessions or more (Ivan's pick, 2026-12-08). */}
        {types.length > 1 && sessions.length >= 4 && (
          <div role="radiogroup" aria-label="Session type" className="flex flex-wrap gap-sm">
            {['all', ...types].map((k, _i, all) => {
              const on = shownType === k;
              return (
                // ui-primitive-allow: a radio in a radiogroup, not an action button; styled by the Toggle primitive's own variants.
                <button
                  key={k}
                  id={`agenda-type-${k}`}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  tabIndex={on ? 0 : -1}
                  onClick={() => setType(k)}
                  onKeyDown={(e) => {
                    const n = nextTab(all, k, e.key);
                    if (!n) return;
                    e.preventDefault();
                    setType(n);
                    document.getElementById(`agenda-type-${n}`)?.focus();
                  }}
                  className={cn(
                    toggleVariants(),
                    'gap-xs rounded-control border px-md text-body-md cursor-pointer transition-colors',
                    on
                      ? 'border-transparent bg-primary-container text-on-primary-container hover:bg-primary-container hover:text-on-primary-container'
                      : 'border-outline-variant bg-surface-container-lowest text-on-surface-variant hover:bg-surface-container-lowest hover:text-on-surface',
                  )}
                >
                  {on && (
                    <svg aria-hidden viewBox="0 0 16 16" className="size-4">
                      <path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  )}
                  {k === 'all' ? 'All' : labelForBlockKind(k)}
                </button>
              );
            })}
          </div>
        )}
        {/* A filtered type always exists on the day shown (shownType falls back to All), so the list is never empty. */}
        <ol className="m-0 p-0 list-none flex flex-col gap-sm">
          {clusterByOverlap(visible).map((c) => (
            <Cluster key={c[0].id} blocks={c} timeZone={timeZone} nowIds={nowIds} />
          ))}
        </ol>
      </div>
    </section>
  );
}
