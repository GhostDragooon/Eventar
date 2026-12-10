// A cancelled event's accreditation is frozen (Ivan's pick C, 2026-12-10; migration 20261212000000).
//
// The four accreditation freeze triggers refuse every write once the event is cancelled, the same way they refuse
// once credit is issued, so set_event_cpd_config, the multi-body wizard functions and a direct write all fail with
// 22023 / detail event_cancelled. Deleting a cancelled event still cascades (test teardown, erasure).
//
// The probe is ONE DO block that ends in RAISE, so its event and accreditation rows roll back and nothing leaks.
// Gated on RLS_TESTS; local stack only (tests/helpers/clients.ts).
import { describe, it, expect } from 'vitest';
import { sqlSuperuserQuery } from '../helpers/clients';

const PROBE = `
do $$
declare
  org constant uuid := '00000000-0000-0000-0000-000000000001';
  ev uuid;
  ev_plain uuid;
  body uuid;
  adm uuid;
  grp public.event_accreditation_groups;
  acc_id uuid;
  occ_id uuid;
  res jsonb := '{}';
  sq text;
  dt text;
begin
  select a.body_id into body from public.organisation_body_authorisations a
    join public.accrediting_bodies b on b.id = a.body_id
   where a.organisation_id = org and a.status = 'active' and b.status = 'active' limit 1;
  select id into adm from public.staff where organisation_id = org and role = 'organiser_admin' and status = 'active' limit 1;

  insert into public.events (title, start_time, end_time, timezone, created_by, venue_name, city, country,
                             latitude, longitude, status, organisation_id)
  values ('ZZ cancelled accreditation probe', now() + interval '1 day', now() + interval '1 day 1 hour',
          'Asia/Hong_Kong', adm, 'Probe Venue', 'Hong Kong', 'HK', 22.3, 114.2, 'published', org)
  returning id into ev;
  -- A second event with no wizard config: set_event_cpd_config refuses a wizard-configured one earlier.
  insert into public.events (title, start_time, end_time, timezone, created_by, venue_name, city, country,
                             latitude, longitude, status, organisation_id)
  values ('ZZ cancelled accreditation probe, plain', now() + interval '1 day', now() + interval '1 day 1 hour',
          'Asia/Hong_Kong', adm, 'Probe Venue', 'Hong Kong', 'HK', 22.3, 114.2, 'published', org)
  returning id into ev_plain;
  select id into occ_id from public.event_occurrences where event_id = ev limit 1;

  perform set_config('request.jwt.claims', '{"role":"service_role"}', true);
  set local role service_role;
  grp := public.add_event_accreditation_group(ev, body, null, null, 'proportional', adm);
  select id into acc_id from public.add_event_accreditation_row(grp.id, 1, adm);
  perform public.link_accreditation_occurrence(acc_id, occ_id, adm);
  reset role;

  update public.events set status = 'cancelled' where id in (ev, ev_plain);

  set local role service_role;
  begin perform public.set_event_cpd_config(ev_plain, body, 2, adm); res := res || '{"set_event_cpd_config":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('set_event_cpd_config', sq || '/' || dt); end;
  begin perform public.add_event_accreditation_row(grp.id, 2, adm); res := res || '{"add_row":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('add_row', sq || '/' || dt); end;
  begin perform public.link_accreditation_occurrence(acc_id, occ_id, adm); res := res || '{"link":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('link', sq || '/' || dt); end;
  begin perform public.remove_event_accreditation_group(grp.id, adm); res := res || '{"remove_group":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('remove_group', sq || '/' || dt); end;
  reset role;

  -- Superuser bypasses every grant: only the trigger can stop this.
  begin update public.events set cpd_hours = 3 where id = ev; res := res || '{"direct_cpd_hours":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('direct_cpd_hours', sq || '/' || dt); end;

  begin delete from public.event_accreditation_occurrences where accreditation_id = acc_id; res := res || '{"direct_link":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('direct_link', sq || '/' || dt); end;
  begin delete from public.event_accreditations where id = acc_id; res := res || '{"direct_row":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('direct_row', sq || '/' || dt); end;
  begin delete from public.event_accreditation_groups where id = grp.id; res := res || '{"direct_group":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('direct_group', sq || '/' || dt); end;

  -- The event still holds a group, a row and an occurrence link here, so the cascade crosses all three triggers.
  begin delete from public.events where id = ev; res := res || '{"cascade_delete":"ok"}';
  exception when others then get stacked diagnostics sq = returned_sqlstate, dt = pg_exception_detail;
    res := res || jsonb_build_object('cascade_delete', sq || '/' || dt); end;

  raise exception 'PROBE:%', res::text using errcode = 'P0001';
end
$$`;

describe.skipIf(!process.env.RLS_TESTS)('a cancelled event refuses accreditation changes', () => {
  it('every write path fails with 22023/event_cancelled; deleting the event still cascades', async () => {
    let res: Record<string, string> = {};
    try {
      await sqlSuperuserQuery(PROBE);
    } catch (e) {
      const m = /PROBE:(\{.*\})/.exec((e as Error).message);
      if (!m) throw e;
      res = JSON.parse(m[1]);
    }
    const refused = '22023/event_cancelled';
    expect(res).toEqual({
      set_event_cpd_config: refused,
      add_row: refused,
      link: refused,
      remove_group: refused,
      direct_cpd_hours: refused,
      direct_link: refused,
      direct_row: refused,
      direct_group: refused,
      cascade_delete: 'ok',
    });
  });
});
