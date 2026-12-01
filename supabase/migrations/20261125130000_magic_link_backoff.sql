-- Ivan, 2026-11-25: an emailed log-in link is free 5 times for one email, then each next try waits 1 minute,
-- then 5, then 15 (and stays 15). An hour without an allowed try starts again. A refused try changes nothing,
-- so retrying never lengthens the wait. Reuses rate_limits: count = allowed tries, window_start = last allowed try.
-- Rollback: drop function public.rate_limit_backoff(text); the app then fails open (lib/rateLimit.ts).

create function public.rate_limit_backoff(p_key text)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_count int;
  v_last  timestamptz;
  v_now   timestamptz;
  v_ready timestamptz;
begin
  insert into public.rate_limits (key, count, window_start)
  values (p_key, 0, clock_timestamp())
  on conflict (key) do nothing;

  select count, window_start into v_count, v_last from public.rate_limits where key = p_key for update;
  -- Read the clock after the row lock: a caller that queued for it must not look earlier than the try before it.
  v_now := clock_timestamp();

  if v_now - v_last >= interval '1 hour' then
    v_count := 0;
  end if;

  v_ready := v_last + case
    when v_count < 5 then interval '0'
    when v_count = 5 then interval '1 minute'
    when v_count = 6 then interval '5 minutes'
    else interval '15 minutes'
  end;

  if v_count >= 5 and v_now < v_ready then
    return jsonb_build_object('allowed', false, 'retry_after_ms', ceil(extract(epoch from v_ready - v_now) * 1000));
  end if;

  update public.rate_limits set count = v_count + 1, window_start = v_now where key = p_key;
  return jsonb_build_object('allowed', true, 'retry_after_ms', 0);
end
$$;

revoke execute on function public.rate_limit_backoff(text) from public, anon, authenticated;
grant  execute on function public.rate_limit_backoff(text) to service_role;

do $$
begin
  if has_function_privilege('anon', 'public.rate_limit_backoff(text)', 'execute')
     or has_function_privilege('authenticated', 'public.rate_limit_backoff(text)', 'execute')
     or not has_function_privilege('service_role', 'public.rate_limit_backoff(text)', 'execute') then
    raise exception 'magic link backoff self-check: wrong execute grants';
  end if;
end $$;
