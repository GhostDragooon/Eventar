'use client';

import { useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/Dialog';
import { EmptyState } from '@/components/help/EmptyState';
import { setRegistrationRole, removeRegistrationRole } from '../details/multiBodyActions';
import { updateRegistrationContact } from './actions';
import { Icon } from '@/components/ui/Icon';
import { cn } from '@/lib/utils';

type Role = 'chair' | 'presenter';
type Status = 'registered' | 'attended' | 'cancelled';

export type RegistrationRow = {
  id: string;
  full_name: string;
  email: string;
  registration_code: string;
  status: Status;
  /** Formatted on the server in the event's timezone. */
  registeredLabel: string;
  checkInLabel: string | null;
  /** Registration belongs to an Eventar account: its email cannot be corrected here. */
  linked: boolean;
};

const STATUS_LABEL: Record<Status, string> = { registered: 'Registered', attended: 'Attended', cancelled: 'Cancelled' };
const FILTERS: { key: 'all' | Status; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'registered', label: 'Registered' },
  { key: 'attended', label: 'Attended' },
  { key: 'cancelled', label: 'Cancelled' },
];

// An empty list has to say which search or filter emptied it (acceptance walk: a bare "No matches." named neither).
function emptyMessage(term: string, filter: 'all' | Status): string {
  if (!term && filter === 'all') return 'No one has registered yet.';
  if (!term) return `No registrations are ${filter}.`;
  if (filter === 'all') return `No registrations match “${term}”.`;
  return `No registrations are ${filter} and match “${term}”.`;
}

export default function RegistrationsClient({
  eventId,
  rows: initialRows,
  initialRoles,
  rolesUnavailable,
  canEdit,
  canEditRoles,
}: {
  eventId: string;
  rows: RegistrationRow[];
  /** registration_id → non-default roles (attendee is implicit, never listed). */
  initialRoles: Record<string, Role[]>;
  rolesUnavailable: boolean;
  canEdit: boolean;
  /** Live role chips: the creator of the event or Eventar staff only (what the role RPCs accept). */
  canEditRoles: boolean;
}) {
  const [rows, setRows] = useState(initialRows);
  const [roles, setRoles] = useState(initialRoles);
  const [pending, setPending] = useState<Set<string>>(new Set());
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | Status>('all');
  const [editing, setEditing] = useState<RegistrationRow | null>(null);
  // One message per failed role, kept until that role is tried again (Ivan, 2026-11-30, review pick 1A).
  const [roleErrors, setRoleErrors] = useState<Record<string, string>>({});
  // The failures already on the page when the window opened: the window leaves out other people's (follow-up pick 2A).
  const [stale, setStale] = useState<Set<string>>(new Set());
  const [lateError, setLateError] = useState<{ key: string } | null>(null);
  // Polite confirmation for screen readers: a toggled chip or a saved edit changes nothing else announceable.
  const [notice, setNotice] = useState('');

  const counts = useMemo(() => {
    const c: Record<'all' | Status, number> = { all: rows.length, registered: 0, attended: 0, cancelled: 0 };
    for (const r of rows) c[r.status] += 1;
    return c;
  }, [rows]);

  const shown = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter(
      (r) =>
        (filter === 'all' || r.status === filter) &&
        (!q || r.full_name.toLowerCase().includes(q) || r.email.toLowerCase().includes(q)),
    );
  }, [rows, search, filter]);

  // A message that lands off screen, or under the bottom menu, is brought into view (review pick 2A). With a window
  // open the page copy is not rendered, so the window copy scrolls inside the window and the page stays put.
  useEffect(() => {
    const el = lateError && document.getElementById(`role-error-${lateError.key}`);
    if (!el) {
      document.getElementById(`window-role-error-${lateError?.key}`)?.scrollIntoView({ block: 'nearest' });
      return;
    }
    const { top, bottom } = el.getBoundingClientRect();
    // ponytail: 64 is a little over the phone's bottom menu; measure the menu if it ever grows.
    if (top < 0 || bottom > window.innerHeight - 64) el.scrollIntoView({ block: 'center' });
  }, [lateError]);

  async function toggleRole(r: RegistrationRow, role: Role, has: boolean) {
    const key = `${r.id}:${role}`;
    setPending((p) => new Set(p).add(key));
    setRoleErrors((prev) => Object.fromEntries(Object.entries(prev).filter(([k]) => k !== key)));
    let res: Awaited<ReturnType<typeof setRegistrationRole>>;
    try {
      res = has
        ? await removeRegistrationRole({ registrationId: r.id, eventId, roleCode: role })
        : await setRegistrationRole({ registrationId: r.id, eventId, roleCode: role });
    } catch {
      res = { error: 'Please try again.' };
    } finally {
      setPending((p) => {
        const next = new Set(p);
        next.delete(key);
        return next;
      });
    }
    if ('error' in res) {
      // Named: the reply can land after the window moved on to another person.
      const message = `Could not change ${r.full_name}’s role. ${res.error}`;
      setRoleErrors((prev) => ({ ...prev, [key]: message }));
      setLateError({ key });
      return;
    }
    setNotice(`${r.full_name} ${has ? 'is no longer' : 'is now'} ${role === 'chair' ? 'chair' : 'a presenter'}.`);
    setRoles((prev) => {
      const current = prev[r.id] ?? [];
      return { ...prev, [r.id]: has ? current.filter((x) => x !== role) : [...current, role] };
    });
  }

  return (
    <div className="flex flex-col gap-md">
      {rolesUnavailable && (
        <p role="status" className="rounded-lg bg-warning-container px-md py-sm font-body-md text-body-md text-on-warning-container">
          Roles could not be loaded just now, so chair and presenter are not shown. The people listed are correct.
        </p>
      )}
      {/* Empty while the window is open: the window speaks the notice itself. */}
      <p role="status" className="sr-only">{editing ? '' : notice}</p>
      {!editing &&
        Object.entries(roleErrors).map(([key, message]) => (
          <p key={key} id={`role-error-${key}`} role="alert" className="rounded-lg bg-error-container px-md py-sm font-body-md text-body-md text-on-error-container">
            {message}
          </p>
        ))}

      <div className="flex flex-col gap-sm md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap gap-sm">
          {FILTERS.map((f) => (
            <Button
              key={f.key}
              type="button"
              variant={filter === f.key ? 'secondary' : 'outline'}
              aria-pressed={filter === f.key}
              onClick={() => setFilter(f.key)}
              className="px-md font-label-md text-label-md"
            >
              {f.label} ({counts[f.key]})
            </Button>
          ))}
        </div>
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search name or email"
          aria-label="Search name or email"
          className="min-h-11 w-full rounded-lg border border-outline bg-surface-container-lowest px-md font-body-md text-body-md text-on-surface md:w-72"
        />
      </div>

      {shown.length === 0 ? (
        <EmptyState
          icon="group"
          title={search.trim() || filter !== 'all' ? 'No registrations to show' : 'No registrations yet'}
          description={emptyMessage(search.trim(), filter)}
        />
      ) : (
        <ul className="flex flex-col gap-xs rounded-lg border border-outline-variant bg-surface-container-lowest p-xs">
          {shown.map((r) => (
            <RegistrationItem
              key={r.id}
              row={r}
              roles={roles[r.id] ?? []}
              pending={pending}
              canEdit={canEdit}
              canEditRoles={canEditRoles && !rolesUnavailable}
              onToggleRole={(role, has) => toggleRole(r, role, has)}
              onEdit={() => {
                setNotice('');
                setStale(new Set(Object.keys(roleErrors)));
                setEditing(r);
              }}
            />
          ))}
        </ul>
      )}

      {editing && (
        <EditDialog
          row={editing}
          roles={roles[editing.id] ?? []}
          pending={pending}
          canEdit={canEdit}
          canEditRoles={canEditRoles && !rolesUnavailable}
          roleErrors={Object.entries(roleErrors).filter(([k]) => k.startsWith(`${editing.id}:`) || !stale.has(k))}
          notice={notice}
          onToggleRole={(role, has) => toggleRole(editing, role, has)}
          onClose={() => {
            // Role errors are not cleared here: each names its person and stays on the page.
            setNotice('');
            setEditing(null);
          }}
          onSaved={(name, email) => {
            setRows((prev) => prev.map((r) => (r.id === editing.id ? { ...r, full_name: name, email } : r)));
            setNotice(`Saved changes to ${name}.`);
            setEditing(null);
          }}
        />
      )}
    </div>
  );
}

function RegistrationItem({
  row: r,
  roles,
  pending,
  canEdit,
  canEditRoles,
  onToggleRole,
  onEdit,
}: {
  row: RegistrationRow;
  roles: Role[];
  pending: Set<string>;
  canEdit: boolean;
  canEditRoles: boolean;
  onToggleRole: (role: Role, has: boolean) => void;
  onEdit: () => void;
}) {
  // One shared row height (records A). Below lg: name, status and email, one button. From lg: dates join the email
  // line and the role buttons stay. Whatever the row drops is in the Edit window.
  return (
    <li className="record-row flex items-center gap-sm px-md">
      <div className="min-w-0 flex-1">
        <p className="truncate font-body-md text-body-md font-semibold text-on-surface">{r.full_name}</p>
        <p className="truncate font-body-md text-body-md text-on-surface-variant">
          <span className="lg:hidden">{STATUS_LABEL[r.status]} · </span>
          <span>{r.email}</span>
          <span className="max-lg:hidden"> · {datesLine(r)}</span>
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-xs">
        <div className="flex items-center gap-xs max-lg:hidden">
          <RoleChips row={r} roles={roles} pending={pending} canEditRoles={canEditRoles} onToggleRole={onToggleRole} />
        </div>
        <span className="inline-flex items-center h-8 rounded-full bg-surface-container-high px-sm font-label-md text-label-md text-on-surface-variant max-lg:hidden">
          {STATUS_LABEL[r.status]}
        </span>
        <Button
          type="button"
          variant="outline"
          onClick={onEdit}
          aria-label={`${canEdit ? 'Edit' : 'View'} ${r.full_name}`}
          className="px-md font-label-md text-label-md"
        >
          {canEdit ? 'Edit' : 'View'}
        </Button>
      </div>
    </li>
  );
}

const datesLine = (r: RegistrationRow) =>
  `Registered ${r.registeredLabel}${r.checkInLabel ? ` · Attended ${r.checkInLabel}` : ''}`;

// A role set after check-in cannot change the credit already posted (award_attendance_credit runs at check-in; the
// database refuses it too), so the chip locks once the person has attended. A cancelled registration earns nothing.
const rolesLocked = (r: RegistrationRow) => r.status === 'attended' || r.status === 'cancelled';

function RoleChips({
  row: r,
  roles,
  pending,
  canEditRoles,
  onToggleRole,
}: {
  row: RegistrationRow;
  roles: Role[];
  pending: Set<string>;
  canEditRoles: boolean;
  onToggleRole: (role: Role, has: boolean) => void;
}) {
  return (['chair', 'presenter'] as const).map((role) => {
    const has = roles.includes(role);
    if (!canEditRoles) {
      return has ? (
        <span key={role} className="inline-flex items-center h-8 rounded-full bg-primary-container px-sm font-label-md text-label-md capitalize text-on-primary-container">
          {role}
        </span>
      ) : null;
    }
    const locked = rolesLocked(r);
    const saving = pending.has(`${r.id}:${role}`);
    return (
      <button
        // ui-primitive-allow: role toggle pill (aria-pressed), moved verbatim from the check-in desk's chip
        key={role}
        type="button"
        // aria-disabled (not disabled) while the call is in flight, so keyboard focus stays on the chip.
        disabled={locked}
        aria-disabled={saving || undefined}
        aria-pressed={has}
        aria-label={`${role} — ${r.full_name}${locked ? ` (locked: ${r.status === 'attended' ? 'already attended' : 'cancelled'})` : ''}`}
        onClick={() => !saving && onToggleRole(role, has)}
        className={`inline-flex min-h-11 items-center justify-center gap-xs rounded-full px-md font-label-md text-label-md capitalize transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary-ink disabled:text-disabled-ink aria-disabled:text-disabled-ink ${
          has
            ? 'bg-primary-container text-on-primary-container'
            : 'bg-surface-container-high text-on-surface-variant hover:bg-surface-container-highest'
        }`}
      >
        {(saving || has) && (
          <Icon name={saving ? 'progress_activity' : 'check'} className={cn('text-[calc(1.125rem*var(--text-scale))]', saving && 'animate-spin leading-none motion-reduce:animate-none')} />
        )}
        {role}
      </button>
    );
  });
}

function EditDialog({
  row,
  roles,
  pending,
  canEdit,
  canEditRoles,
  roleErrors,
  notice,
  onToggleRole,
  onClose,
  onSaved,
}: {
  row: RegistrationRow;
  roles: Role[];
  pending: Set<string>;
  canEdit: boolean;
  canEditRoles: boolean;
  roleErrors: [string, string][];
  notice: string;
  onToggleRole: (role: Role, has: boolean) => void;
  onClose: () => void;
  onSaved: (name: string, email: string) => void;
}) {
  const [name, setName] = useState(row.full_name);
  const [email, setEmail] = useState(row.email);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // After check-in the email decides who receives the credit, so the database refuses the change (email_locked_attended).
  const attended = row.status === 'attended';
  const emailLocked = row.linked || attended;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSaving(true);
    let res: Awaited<ReturnType<typeof updateRegistrationContact>>;
    try {
      res = await updateRegistrationContact({ registrationId: row.id, fullName: name, email });
    } catch {
      setSaving(false);
      // The write may have landed before the reply was lost: never say nothing was saved.
      setError('Could not confirm the change. Reload this page to see what was saved before you try again.');
      return;
    }
    setSaving(false);
    if ('error' in res) {
      setError(res.error);
      return;
    }
    onSaved(name.trim(), email.trim().toLowerCase());
  }

  const field =
    'min-h-11 w-full rounded-lg border border-outline bg-surface-container-lowest px-md font-body-md text-body-md text-on-surface disabled:border-disabled-line disabled:bg-disabled-fill disabled:text-disabled-ink';

  return (
    <Dialog
      open
      onOpenChange={(o) => !o && !saving && onClose()}
      title={canEdit ? 'Edit registration' : 'Registration'}
    >
      <form onSubmit={submit} className="flex flex-col gap-sm">
        <label className="flex flex-col gap-xs font-label-md text-label-md text-on-surface">
          Full name
          <input className={field} value={name} onChange={(e) => setName(e.target.value)} disabled={!canEdit} required maxLength={200} aria-invalid={error ? true : undefined} aria-describedby={error ? 'edit-error' : undefined} />
        </label>
        {emailLocked || !canEdit ? (
          // Plain text, not a disabled field: a long address wraps and can be read in full.
          <div className="flex flex-col gap-xs">
            <span className="font-label-md text-label-md text-on-surface">Email</span>
            <span className="font-body-md text-body-md text-on-surface [overflow-wrap:anywhere]">{email}</span>
          </div>
        ) : (
          <label className="flex flex-col gap-xs font-label-md text-label-md text-on-surface">
            Email
            <input
              className={field}
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              maxLength={254}
              aria-describedby={error ? 'edit-error' : undefined}
              aria-invalid={error ? true : undefined}
            />
          </label>
        )}
        {canEdit && emailLocked && (
          <p className="font-body-md text-body-md text-on-surface-variant">
            {row.linked
              ? 'This registration belongs to an Eventar account, so its email cannot be changed here. The name can.'
              : 'Email cannot change after check-in.'}
          </p>
        )}
        <p className="font-body-md text-body-md text-on-surface-variant">{datesLine(row)}</p>
        {(canEditRoles || roles.length > 0) && (
          <div role="group" aria-labelledby="edit-roles-label" className="flex flex-col gap-xs">
            <span id="edit-roles-label" className="font-label-md text-label-md text-on-surface">Roles</span>
            <div className="flex flex-wrap items-center gap-sm">
              <RoleChips row={row} roles={roles} pending={pending} canEditRoles={canEditRoles} onToggleRole={onToggleRole} />
            </div>
            {canEditRoles && (
              <p className="font-body-md text-body-md text-on-surface-variant">
                {!rolesLocked(row)
                  ? 'A role change saves at once.'
                  : row.status === 'attended'
                    ? 'Roles locked: credit already posted'
                    : 'Roles locked: cancelled'}
              </p>
            )}
          </div>
        )}
        <p role="status" className="sr-only">{notice}</p>
        {roleErrors.map(([key, message]) => (
          <p key={key} id={`window-role-error-${key}`} role="alert" className="font-body-md text-body-md text-error">
            {message}
          </p>
        ))}
        {error && (
          <p id="edit-error" role="alert" className="font-body-md text-body-md text-error">
            {error}
          </p>
        )}
        <div className="mt-md flex justify-end gap-sm">
          <Button type="button" variant="outline" onClick={onClose} disabled={saving} className="px-md font-label-md text-label-md">
            {canEdit ? 'Cancel' : 'Close'}
          </Button>
          {canEdit && (
            <Button type="submit" pending={saving} className="px-md font-label-md text-label-md">
              Save changes
            </Button>
          )}
        </div>
      </form>
    </Dialog>
  );
}
