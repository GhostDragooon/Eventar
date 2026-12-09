-- Rolled-back backtest. Edit the EXAMPLE lines. Run against 127.0.0.1:54322 only:
--   psql "postgresql://postgres:postgres@127.0.0.1:54322/postgres" -X -q -At -v ON_ERROR_STOP=1 -f this-file.sql
-- Every write stays inside begin ... rollback. Read the seen table, not the psql error stream.
\set ON_ERROR_STOP 1
begin;

create temp table ids (k text primary key, v uuid) on commit drop;
create temp table seen (n serial, step text, result text) on commit drop;
grant all on ids, seen to service_role;
grant usage on sequence seen_n_seq to service_role;

-- Fixtures run as postgres. EXAMPLE: one organisation, recorded in ids.
with o as (insert into public.organisations (name, slug) values ('BT other', 'bt-other') returning id)
insert into ids select 'org', id from o;

-- One helper: run one statement that returns one column, record ok or sqlstate and message, keep going.
create function pg_temp.try(p_step text, p_sql text) returns void language plpgsql as $$
declare r text;
begin
  execute p_sql into r;
  insert into seen (step, result) values (p_step, 'ok ' || coalesce(r, ''));
exception when others then
  insert into seen (step, result) values (p_step, sqlstate || ' ' || sqlerrm);
end $$;

-- Run the calls as the role the server uses.
set local role service_role;

-- EXAMPLE refusal: expect a business refusal with a readable message.
select pg_temp.try('EXAMPLE empty input', $q$select public.example_fn('[]'::jsonb)::text$q$);

-- EXAMPLE success path: expect ok and the returned id.
select pg_temp.try('EXAMPLE happy path', $q$select public.example_fn('[{"a":1}]'::jsonb)::text$q$);

reset role;
select n, step, result from seen order by n;
rollback;
