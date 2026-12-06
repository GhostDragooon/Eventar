'use client';

import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useScrollFade } from '@/lib/useScrollFade';
import { nextTab } from '@/lib/tabKeys';
import type { Lifecycle } from '@/lib/lifecycle/eventLifecycle';
import { EventCard, type EventCardStatus } from '@/components/event-discovery/EventCard';

export type PublicEventCard = {
  id: string;
  title: string;
  description: string | null;
  category: string | null;
  day: string;
  month: string;
  time: string;
  venue: string;
  organizers: string[];
  lifecycle: Lifecycle;
  /** Registering but at its cap: the card says so instead of "Registering". */
  full?: boolean;
};

// Category selector (locked): horizontal tabs, SENTENCE CASE, no boxes, a
// short accent underline under the active tab only, full-width hairline.
//
// WP5 E1 — swapped from cross-industry (life_sciences / engineering /
// finance / technology) to profession-aligned for the HK CPD pilot. Empty
// Finance and Technology tabs on a page selling medical CPD read as
// "abandoned product". Keep `all` as the honest default.
//   ponytail: string map, replace with a controlled taxonomy when a real
//   profession list is loaded from the DB (deferred; §4 explicitly lists
//   "Controlled taxonomies for position/profession").
const CATEGORIES: { key: string; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'medicine_dentistry', label: 'Medicine & dentistry' },
  { key: 'allied_health', label: 'Allied health' },
  { key: 'other', label: 'Other' },
];

// Green is reserved for live/verified (vault Frontend Design Standard §2);
// everything else takes the neutral container.
function lifecycleStatus(lifecycle: Lifecycle, full = false): EventCardStatus {
  if (lifecycle === 'registering' && full) return { label: 'At capacity', tone: 'neutral' };
  if (lifecycle === 'registering') return { label: 'Registering', tone: 'success' };
  if (lifecycle === 'live') return { label: 'Live', tone: 'success' };
  return { label: 'Not open', tone: 'neutral' };
}

export function EventsListClient({ events }: { events: PublicEventCard[] }) {
  const [cat, setCat] = useState('all');
  const listRef = useRef<HTMLDivElement>(null);
  useScrollFade(listRef);
  const tabRefs = useRef(new Map<string, HTMLDivElement>());
  const [indicator, setIndicator] = useState<{ left: number; width: number } | null>(null);

  // Sliding underline: one shared indicator translates to the active tab
  // (measured, so it tracks font metrics + resize).
  useLayoutEffect(() => {
    function measure() {
      const list = listRef.current;
      const tab = tabRefs.current.get(cat);
      if (!list || !tab) return;
      const lr = list.getBoundingClientRect();
      const tr = tab.getBoundingClientRect();
      setIndicator({ left: tr.left - lr.left + list.scrollLeft + tr.width / 2 - 12, width: 24 });
    }
    measure();
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, [cat]);

  const visible = useMemo(
    () => (cat === 'all' ? events : events.filter((e) => e.category === cat)),
    [events, cat],
  );

  return (
    <>
      <div
        ref={listRef}
        role="tablist"
        aria-label="Event categories"
        className="scroll-fade relative flex items-center justify-center-safe gap-xl overflow-x-auto border-b border-outline-variant mb-lg"
      >
        {CATEGORIES.map((c) => {
          const active = cat === c.key;
          return (
            // <div role="tab"> not <button> — locked render rule (host button
            // styling clobbers) + hover stays a subtle text-darken, no box.
            <div
              key={c.key}
              ref={(el) => {
                if (el) tabRefs.current.set(c.key, el);
                else tabRefs.current.delete(c.key);
              }}
              id={`events-tab-${c.key}`}
              role="tab"
              // A14 (Ivan's pick B, 2026-12-06): one Tab stop for the bar, arrow keys move between tabs.
              tabIndex={active ? 0 : -1}
              aria-selected={active}
              aria-controls="events-panel"
              onClick={() => setCat(c.key)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  setCat(c.key);
                  return;
                }
                const next = nextTab(CATEGORIES.map((t) => t.key), c.key, e.key);
                if (next) {
                  e.preventDefault();
                  setCat(next);
                  document.getElementById(`events-tab-${next}`)?.focus();
                }
              }}
              className={`relative shrink-0 pb-md pt-sm cursor-pointer text-body-lg font-semibold transition-colors ${
                active ? 'text-on-surface' : 'text-on-surface-variant hover:text-on-surface'
              }`}
            >
              {c.label}
            </div>
          );
        })}
        {indicator && (
          <span
            aria-hidden
            className="absolute bottom-0 left-0 h-[0.125rem] w-px origin-left bg-[color:var(--on-primary-container)] transition-transform duration-250 ease-out motion-reduce:transition-none"
            style={{ transform: `translateX(${indicator.left}px) scaleX(${indicator.width})` }}
          />
        )}
      </div>

      <div id="events-panel" role="tabpanel" aria-labelledby={`events-tab-${cat}`}>
        {visible.length === 0 ? (
          <div className="bg-surface-container-lowest border border-outline-variant rounded-card p-xl text-center">
            <p className="font-body-md text-body-md text-on-surface-variant">
              {events.length === 0 ? 'No open events right now — check back soon.' : 'Nothing in this category right now.'}
            </p>
          </div>
        ) : (
          <ul className="flex flex-col gap-sm">
            {visible.map((e) => (
              <li key={e.id}>
                <EventCard
                  event={{
                    id: e.id,
                    title: e.title,
                    format: e.category ? CATEGORIES.find((c) => c.key === e.category)?.label : undefined,
                    dateLabel: e.time,
                    venueLabel: e.venue,
                    dateBlock: { day: e.day, month: e.month },
                    status: lifecycleStatus(e.lifecycle, e.full),
                    organizers: e.organizers,
                  }}
                  href={`/events/${e.id}`}
                />
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
