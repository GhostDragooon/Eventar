-- Audit M6 (2026-11-04, docs/plans/security-audit-20261104.md): the avatars bucket had no size or MIME limit, so a
-- signed-in user could store any content under their own folder through the Storage API, and anon could list it.
-- Limits: 6 MB (Ivan, 2026-11-25), JPEG/PNG/WebP. saveAvatar also checks the stored file's signature;
-- the bucket checks only the declared type.
--
-- The bucket stays public, so a stored avatar is still served by its public URL (that path needs no policy). The
-- SELECT policy only governs listing and API download, so it narrows to the owner's own folder (upsert needs it).
-- Existing objects are not rewritten.
-- Rollback: reset the two bucket columns to null and recreate avatars_public_read.

update storage.buckets
   set file_size_limit = 6291456,
       allowed_mime_types = array['image/jpeg', 'image/png', 'image/webp']
 where id = 'avatars';

drop policy if exists avatars_public_read on storage.objects;

create policy avatars_self_read
  on storage.objects
  for select to authenticated
  using (
    bucket_id = 'avatars'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

do $$
begin
  if not exists (select 1 from storage.buckets
                  where id = 'avatars' and file_size_limit = 6291456 and cardinality(allowed_mime_types) = 3) then
    raise exception 'avatar limits self-check: bucket limits missing';
  end if;
  if exists (select 1 from pg_policies
              where schemaname = 'storage' and tablename = 'objects' and policyname = 'avatars_public_read') then
    raise exception 'avatar limits self-check: public listing policy still present';
  end if;
end $$;
