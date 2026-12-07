export type BlockTime = {
  id: string;
  start_time: string;    // ISO or HH:MM — only compared lexicographically when same prefix
  end_time: string;
};

// Shape of a single entry inside agenda_blocks.topics (jsonb). Mirrors
// topicSchema in app/events/new/actions.ts at the type level; read-side
// callers (edit + public pages) use this to render speaker rows without
// `any`.
export type AgendaTopic = {
  title: string;
  speaker_name: string;
  speaker_credential?: string;
  speaker_affiliation?: string;
};

/**
 * The agenda is saved (display_order) and shown in start-time order; the form has no reorder control (Ivan,
 * 2026-11-02). `start` is HH:MM, so a string compare orders it. Array.sort is stable, so equal starts keep entry
 * order; a block whose time is not entered yet sorts last, where a newly added block already sits.
 */
export function sortBlocksByStart<T extends { start: string }>(blocks: T[]): T[] {
  return [...blocks].sort((a, b) => (a.start || '99:99').localeCompare(b.start || '99:99'));
}

/**
 * Payload indices of ISO-timestamped blocks in start-time order, for the save actions. Numeric on the instant (ISO
 * strings of different precision do not compare right as text); stable, so equal starts keep payload order. The
 * database stores display_order = position in the array it is sent, so sending in this order IS saving in start order.
 */
export function startOrder(blocks: ReadonlyArray<{ start_time: string }>): number[] {
  return blocks.map((_, i) => i).sort((a, b) => Date.parse(blocks[a]!.start_time) - Date.parse(blocks[b]!.start_time));
}

/**
 * Breaks/transitions are schedule filler, not "sessions" — they must never be
 * survey Q2 options (render side) nor accepted as valuable_block_id (action
 * side). Single predicate so the two filters can't drift.
 */
export function isSessionBlockKind(kind: string): boolean {
  return kind !== 'break' && kind !== 'transition';
}

// Human labels for agenda_blocks.kind (2026-09-13 taxonomy — see
// app/events/new/schema.ts KINDS for the authoritative list). Shared by the
// editor chips (AgendaSection) and any attendee-facing render (poster, event
// page) so a raw DB value like `case_presentation` is never shown verbatim.
const BLOCK_KIND_LABELS: Record<string, string> = {
  keynote: 'Keynote', lecture: 'Lecture', symposium: 'Symposium',
  panel: 'Panel', workshop: 'Workshop',
  case_presentation: 'Case Presentation', oral_abstract: 'Oral Abstract',
  debate: 'Debate', break: 'Break', other: 'Other',
  roundtable: 'Roundtable', masterclass: 'Masterclass',
  case_discussion: 'Case Discussion', case_competition: 'Case Competition',
  poster_session: 'Poster Session', moderated_poster: 'Moderated Poster',
  meet_the_expert: 'Meet the Expert', fireside_chat: 'Fireside Chat',
  opening_ceremony: 'Opening Ceremony', closing_ceremony: 'Closing Ceremony',
  awards: 'Awards',
  // legacy — dropped from the UI, existing rows still render a real label
  seminar: 'Seminar', webinar: 'Webinar',
  scientific_program: 'Scientific Program', transition: 'Transition',
};

/** Falls back to the raw value for any kind not in the map (defensive only — the DB CHECK constraint already limits what can be stored). */
export function labelForBlockKind(kind: string): string {
  return BLOCK_KIND_LABELS[kind] ?? kind;
}

// Minimal block shape needed to derive the speaker list. `kind` is accepted
// (so callers can pass full block rows) but deliberately ignored — see
// deriveSpeakerNames.
export type SpeakerSourceBlock = {
  kind?: string;
  host: string | null;
  topics: unknown;
};

/**
 * G3 speaker check-in: derive the event's speaker list from its agenda blocks
 * — block `host` + each topic's `speaker_name`, trimmed, deduped on the exact
 * trimmed string, first-seen order. NO kind filter (unlike isSessionBlockKind):
 * per the redesign plan a break/transition hosted by a person still puts them
 * on stage, so their host counts as a speaker. Single derivation point shared
 * by the toggle action (server-side recompute) and the Team-Checkin page so
 * the two lists can't drift.
 */
export function deriveSpeakerNames(blocks: SpeakerSourceBlock[]): string[] {
  const seen = new Set<string>();
  const names: string[] = [];
  const add = (raw: unknown) => {
    if (typeof raw !== 'string') return;
    const name = raw.trim();
    if (name === '' || seen.has(name)) return;
    seen.add(name);
    names.push(name);
  };
  for (const block of blocks) {
    add(block.host);
    // topics is untyped jsonb: entries may be primitives/null, so narrow each
    // one instead of asserting AgendaTopic[] — add() ignores non-strings.
    const topics: unknown[] = Array.isArray(block.topics) ? block.topics : [];
    for (const topic of topics) {
      add(
        typeof topic === 'object' && topic !== null
          ? (topic as { speaker_name?: unknown }).speaker_name
          : undefined,
      );
    }
  }
  return names;
}

/**
 * Returns the set of block IDs that overlap with at least one other block.
 * Adjacent blocks (one ends exactly when the next starts) are NOT considered parallel.
 */
export function findParallelBlockIds(blocks: BlockTime[]): Set<string> {
  const parallel = new Set<string>();
  for (let i = 0; i < blocks.length; i++) {
    for (let j = i + 1; j < blocks.length; j++) {
      const a = blocks[i], b = blocks[j];
      // Strict overlap: a.start < b.end AND b.start < a.end
      if (a.start_time < b.end_time && b.start_time < a.end_time) {
        parallel.add(a.id);
        parallel.add(b.id);
      }
    }
  }
  return parallel;
}

// ─── Read-only agenda view, Stage A (2026-12-07) ────────────────────────────
// Pure layout for parallel sessions. Overlap is strict, the same rule as findParallelBlockIds: back-to-back sessions
// (one ends exactly when the next starts) are not parallel.

type Timed = { id: string; start_time: string; end_time: string };
const ms = (iso: string) => Date.parse(iso);
const byStart = <T extends Timed>(a: T, b: T) =>
  ms(a.start_time) - ms(b.start_time) || ms(b.end_time) - ms(a.end_time);

/** Sessions grouped by their day in the event's time zone ("YYYY-MM-DD"), days and sessions in start order. */
export function groupByDay<T extends Timed>(blocks: T[], timeZone: string): { day: string; blocks: T[] }[] {
  const days = new Map<string, T[]>();
  for (const b of [...blocks].sort(byStart)) {
    // en-CA formats as YYYY-MM-DD. Not lib/tz: it imports tz-lookup, and this file reaches the client editor.
    const day = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' })
      .format(new Date(b.start_time));
    days.set(day, [...(days.get(day) ?? []), b]);
  }
  return [...days].sort(([a], [b]) => a.localeCompare(b)).map(([day, list]) => ({ day, blocks: list }));
}

/** Sessions connected by overlap, transitively (A overlaps B, B overlaps C: one cluster). Clusters in start order. */
export function clusterByOverlap<T extends Timed>(blocks: T[]): T[][] {
  const clusters: T[][] = [];
  let reach = -Infinity;
  for (const b of [...blocks].sort(byStart)) {
    if (ms(b.start_time) < reach) clusters[clusters.length - 1]!.push(b);
    else clusters.push([b]);
    reach = Math.max(reach, ms(b.end_time));
  }
  return clusters;
}

export type ClusterLayout<T> = {
  /** Consecutive pairs of every distinct start and end time; one time block per slice. */
  slices: [string, string][];
  columns: number;
  /** column and slice indexes are 0-based; a card spans firstSlice..lastSlice inclusive. */
  cells: { block: T; column: number; firstSlice: number; lastSlice: number }[];
};

/**
 * Columns, time slices and card spans for one cluster. Sessions go in start order (longer first on ties) into the
 * leftmost column that is free at their start; a new column opens when none is. No column limit.
 */
export function layoutCluster<T extends Timed>(cluster: T[]): ClusterLayout<T> {
  const sorted = [...cluster].sort(byStart);
  const times = [...new Map(sorted.flatMap((b) => [b.start_time, b.end_time]).map((iso) => [ms(iso), iso]))]
    .sort(([a], [b]) => a - b);
  const slot = new Map(times.map(([t], i) => [t, i]));
  const colEnds: number[] = [];
  const cells = sorted.map((block) => {
    let column = colEnds.findIndex((end) => end <= ms(block.start_time));
    if (column === -1) column = colEnds.length;
    colEnds[column] = ms(block.end_time);
    return { block, column, firstSlice: slot.get(ms(block.start_time))!, lastSlice: slot.get(ms(block.end_time))! - 1 };
  });
  return {
    slices: times.slice(1).map(([, iso], i) => [times[i]![1], iso]),
    columns: colEnds.length,
    cells,
  };
}

