'use client';

import { useState, useMemo } from 'react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/help/EmptyState';
import { PersonRow } from '@/components/ui/PersonRow';
import { exportParticipantsCsv, type ParticipantRow } from './actions';

export function ParticipantsClient({ participants }: { participants: ParticipantRow[] }) {
  const [search, setSearch] = useState('');
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const filtered = useMemo(() => {
    if (!search.trim()) return participants;
    const q = search.toLowerCase();
    return participants.filter(
      (p) => p.email.toLowerCase().includes(q) || (p.full_name?.toLowerCase().includes(q) ?? false),
    );
  }, [participants, search]);

  async function handleExport() {
    setExporting(true);
    setExportError(null);
    const res = await exportParticipantsCsv();
    setExporting(false);
    if ('error' in res) {
      setExportError(res.error);
      return;
    }
    const bytes = Uint8Array.from(atob(res.csvBase64), (c) => c.charCodeAt(0));
    const blob = new Blob([bytes], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = res.filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-md">
      <div className="flex flex-wrap items-center gap-md">
        <Input
          placeholder="Search by name or email…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="max-w-sm max-sm:basis-full"
        />
        <Button variant="outline" onClick={handleExport} disabled={exporting}>
          {exporting ? 'Exporting…' : 'Export CSV'}
        </Button>
      </div>

      {exportError && (
        <p role="alert" className="rounded-lg border border-error-container bg-error-container px-md py-sm text-on-error-container text-body-md">
          {exportError}
        </p>
      )}

      {filtered.length === 0 ? (
        <EmptyState
          icon="group"
          title={search ? 'No participants match' : 'No participants yet'}
          description={search ? 'Try another name or email.' : 'People appear after their first registration.'}
        />
      ) : (
      <div tabIndex={0} role="region" aria-label="Participants" className="overflow-x-auto rounded-card border border-outline-variant shadow-sm">
        <table aria-label="Participants" className="w-full text-left max-lg:table-fixed">
          <thead>
            <tr className="record-head border-b border-outline-variant bg-surface-container-lowest">
              <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant max-lg:w-[60%]">Name</th>
              <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant max-lg:hidden">Email</th>
              <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant text-right max-lg:hidden">Events</th>
              <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant text-right max-lg:hidden">Attended</th>
              <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant max-lg:hidden">Last registration</th>
              <th className="px-sm sm:px-md font-label-md text-label-md text-on-surface-variant text-right lg:hidden">Events</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((p, i) => (
                <PersonRow key={`${p.email}-${i}`} name={p.full_name} email={p.email} until="lg" className="record-row border-b border-outline-variant last:border-0">
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant max-lg:hidden">{p.email}</td>
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant text-right max-lg:hidden">{p.events_count}</td>
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant text-right max-lg:hidden">{p.attended_count}</td>
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant max-lg:hidden">
                    {new Date(p.last_registration).toLocaleDateString()}
                  </td>
                  <td className="px-sm sm:px-md text-body-md text-on-surface-variant text-right lg:hidden">
                    <span className="block">{`${p.events_count} ${p.events_count === 1 ? 'event' : 'events'}`}</span>
                    <span className="block">{`${p.attended_count} attended`}</span>
                  </td>
                </PersonRow>
            ))}
          </tbody>
        </table>
      </div>
      )}

      <p className="text-body-sm text-on-surface-variant">
        {filtered.length} participant{filtered.length !== 1 ? 's' : ''}
        {search && ` matching “${search}”`}
      </p>
    </div>
  );
}
