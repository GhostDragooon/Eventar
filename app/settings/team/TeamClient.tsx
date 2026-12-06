'use client';

import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Icon } from '@/components/ui/Icon';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { PersonRow } from '@/components/ui/PersonRow';
import { createInviteLink } from './actions';

type Member = {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
  created_at: string;
};

type Invite = {
  id: string;
  role: string;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
};

const ROLE_LABELS: Record<string, string> = {
  organiser_admin: 'Admin',
  organiser_member: 'Member',
  eventar_staff: 'Platform Staff',
};

export function TeamClient({
  members,
  invites,
  isAdmin,
}: {
  members: Member[];
  invites: Invite[];
  isAdmin: boolean;
}) {
  return (
    <div className="space-y-xl">
      <section>
        <h2 className="font-title-lg text-title-lg text-on-surface mb-md">Members</h2>
        <div tabIndex={0} role="region" aria-label="Team members" className="overflow-x-auto rounded-card border border-outline-variant shadow-sm">
          <table aria-label="Team members" className="w-full text-left max-sm:table-fixed">
            <thead>
              <tr className="record-head border-b border-outline-variant bg-surface-container-lowest">
                <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant max-sm:w-[64%]">Name</th>
                <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant max-sm:hidden">Email</th>
                <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant max-sm:text-right">Role</th>
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <PersonRow key={m.id} name={m.full_name} email={m.email} until="sm" className="record-row border-b border-outline-variant last:border-0">
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant max-sm:hidden">{m.email}</td>
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant max-sm:text-right">{ROLE_LABELS[m.role] ?? m.role}</td>
                </PersonRow>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {isAdmin && <InviteLinkGenerator />}

      {isAdmin && invites.length > 0 && (
        <section>
          <h2 className="font-title-lg text-title-lg text-on-surface mb-md">Recent invites</h2>
          <div className="space-y-sm">
            {invites.map((inv) => (
              <div
                key={inv.id}
                className="flex items-center justify-between rounded-card border border-outline-variant px-md py-sm shadow-sm"
              >
                <div>
                  <span className="text-body-md text-on-surface">{ROLE_LABELS[inv.role] ?? inv.role}</span>
                  <span className="ml-sm text-body-sm text-on-surface-variant">
                    {inv.accepted_at
                      ? 'Accepted'
                      : new Date(inv.expires_at) < new Date()
                        ? 'Expired'
                        : `Expires ${new Date(inv.expires_at).toLocaleDateString()}`}
                  </span>
                </div>
                <span
                  className={`rounded-full px-sm py-[0.125rem] text-label-sm font-semibold ${
                    inv.accepted_at
                      ? 'bg-success-container text-on-success-container'
                      : new Date(inv.expires_at) < new Date()
                        ? 'bg-surface-container-high text-on-surface-variant'
                        : 'bg-tertiary-container text-on-tertiary-container'
                  }`}
                >
                  {inv.accepted_at ? 'Used' : new Date(inv.expires_at) < new Date() ? 'Expired' : 'Active'}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function InviteLinkGenerator() {
  const [role, setRole] = useState('organiser_member');
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<{ kind: 'url'; url: string } | { kind: 'error'; message: string } | null>(null);

  // A11 (Ivan's pick B, 2026-12-06): the label confirms for 2.5 s; a refused clipboard says so.
  const [copy, setCopy] = useState<'idle' | 'copied' | 'failed'>('idle');
  useEffect(() => {
    if (copy !== 'copied') return;
    const t = setTimeout(() => setCopy('idle'), 2500);
    return () => clearTimeout(t);
  }, [copy]);

  async function copyLink(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      setCopy('copied');
    } catch {
      setCopy('failed');
    }
  }

  async function generate() {
    setPending(true);
    setResult(null);
    setCopy('idle');
    const res = await createInviteLink(role);
    setPending(false);
    if ('error' in res) {
      setResult({ kind: 'error', message: res.error });
    } else {
      setResult({ kind: 'url', url: res.url });
    }
  }

  return (
    <section>
      <h2 className="font-title-lg text-title-lg text-on-surface mb-md">Invite a teammate</h2>
      <div className="flex flex-wrap items-end gap-md">
        <div className="space-y-xs">
          <span className="text-label-md text-on-surface">Role</span>
          <Select items={ROLE_LABELS} value={role} onValueChange={(v) => { if (v) setRole(v); }}>
            <SelectTrigger className="w-48 border-outline bg-surface-container-lowest">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="organiser_member">Member</SelectItem>
              <SelectItem value="organiser_admin">Admin</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <Button onClick={generate} disabled={pending}>
          {pending ? 'Generating…' : 'Generate invite link'}
        </Button>
      </div>

      {result?.kind === 'url' && (
        <div className="mt-md rounded-card border border-outline-variant bg-surface-container-lowest p-md shadow-sm">
          <p className="text-body-sm text-on-surface-variant mb-xs">Share this link (expires in 7 days):</p>
          <div className="flex items-center gap-sm">
            <code className="flex min-h-11 flex-1 items-center overflow-x-auto whitespace-nowrap rounded-lg bg-surface-container-high px-sm text-body-sm text-on-surface">
              {result.url}
            </code>
            <Button
              variant="outline"
              size="sm"
              // A11: wide enough for "Copied" so the label flip does not move the link field.
              className="min-w-28"
              aria-label="Copy invite link"
              onClick={() => copyLink(result.url)}
            >
              {copy === 'copied' ? (
                <>
                  <Icon name="check" className="text-[calc(1.125rem*var(--text-scale))]" />
                  Copied
                </>
              ) : (
                'Copy'
              )}
            </Button>
          </div>
          <span role="status" className="sr-only">{copy === 'copied' ? 'Link copied' : ''}</span>
          {copy === 'failed' && (
            <p role="alert" className="mt-xs font-body-md text-body-md text-error">
              Could not copy the link. Select it above and copy it.
            </p>
          )}
        </div>
      )}

      {result?.kind === 'error' && (
        <p role="alert" className="mt-md rounded-lg border border-error-container bg-error-container px-md py-sm text-on-error-container text-body-md">
          {result.message}
        </p>
      )}
    </section>
  );
}
