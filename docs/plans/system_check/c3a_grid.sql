-- C3a: 3 roles x every application table x 4 operations. Each cell runs a real statement in a savepoint that is always rolled back.
-- INSERT uses DEFAULT VALUES, UPDATE/DELETE use WHERE false: a privilege failure is 42501 at plan time; any other outcome (23502, ok, trigger error) means the privilege layer let it through.
-- Output: one row per cell: role|table|op|sqlstate|has_priv|acl_priv
begin;
create temp table res(role text, tbl text, op text, state text, has_priv boolean, acl_priv boolean) on commit drop;
do $$
declare r text; t record; o text; stmt text; col text; st text; msg text; has boolean; acl boolean;
begin
  for t in select schemaname, tablename from pg_tables where schemaname in ('public','app_private') order by 1,2 loop
    foreach r in array array['anon','authenticated','service_role'] loop
      foreach o in array array['SELECT','INSERT','UPDATE','DELETE'] loop
        select coalesce((select attname from pg_attribute where attrelid = format('%I.%I', t.schemaname, t.tablename)::regclass and attnum > 0 and not attisdropped
                           and has_column_privilege(r, format('%I.%I', t.schemaname, t.tablename)::regclass, attnum, 'UPDATE') order by attnum limit 1),
                        (select attname from pg_attribute where attrelid = format('%I.%I', t.schemaname, t.tablename)::regclass and attnum > 0 and not attisdropped order by attnum limit 1)) into col;
        stmt := case o when 'SELECT' then format('select 1 from %I.%I limit 1', t.schemaname, t.tablename)
                       when 'INSERT' then format('insert into %I.%I default values', t.schemaname, t.tablename)
                       when 'UPDATE' then format('update %I.%I set ctid = ctid where false', t.schemaname, t.tablename)
                       else format('delete from %I.%I where false', t.schemaname, t.tablename) end;
        if o = 'UPDATE' then  -- first column the role may update (column-level grants exist); else the first column
          stmt := format('update %I.%I set %I = %I where false', t.schemaname, t.tablename, col, col);
        end if;
        begin
          execute format('set local role %I', r);
          execute stmt;
          raise exception using errcode = 'SC001', message = 'ran';
        exception when others then
          get stacked diagnostics msg = message_text;
          st := case when sqlstate = 'SC001' then 'ok' when sqlstate = '42501' and msg like 'permission denied%' then '42501-grant'
                     when sqlstate = '42501' then '42501-rls' else sqlstate end;
        end;
        select case when o = 'DELETE' then has_table_privilege(r, format('%I.%I', t.schemaname, t.tablename), o)
                    else has_table_privilege(r, format('%I.%I', t.schemaname, t.tablename), o) or has_any_column_privilege(r, format('%I.%I', t.schemaname, t.tablename), o) end into has;
        select exists (select 1 from pg_class c, aclexplode(c.relacl) a join pg_roles g on g.oid = a.grantee
                       where c.oid = format('%I.%I', t.schemaname, t.tablename)::regclass and g.rolname = r and a.privilege_type = o)
                or (o <> 'DELETE' and exists (select 1 from pg_attribute at, aclexplode(at.attacl) a join pg_roles g on g.oid = a.grantee
                       where at.attrelid = format('%I.%I', t.schemaname, t.tablename)::regclass and g.rolname = r and a.privilege_type = o)) into acl;
        insert into res values (r, t.schemaname || '.' || t.tablename, o, st, has, acl);
      end loop;
    end loop;
  end loop;
end $$;
reset role;
select role||'|'||tbl||'|'||op||'|'||state||'|'||has_priv||'|'||acl_priv from res order by role, tbl, op;
rollback;
