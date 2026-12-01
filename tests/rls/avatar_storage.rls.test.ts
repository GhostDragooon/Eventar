// Audit M6 (2026-11-04): the avatars bucket had no size or MIME limit, and anon could list it.
// Migration 20261125100000. The public URL still serves a stored avatar (public bucket, no policy needed).
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { admin, createAnonClient, createTestUser, deleteTestUser, type TestUser } from '../helpers/clients';

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0]);

// 6 MB uploads: 5s is too tight when the whole suite runs beside them.
describe.skipIf(!process.env.RLS_TESTS)('avatars bucket limits', { timeout: 30_000 }, () => {
  let owner: TestUser;
  let path: string;

  beforeAll(async () => {
    owner = await createTestUser('avatar-owner');
    path = `${owner.id}/avatar`;
  });

  afterAll(async () => {
    await admin.storage.from('avatars').remove([path]);
    await deleteTestUser(owner);
  });

  const put = (body: Uint8Array, contentType: string) =>
    owner.client.storage.from('avatars').upload(path, new Blob([body as BlobPart], { type: contentType }), { upsert: true, contentType });

  it('the owner can upload and replace an image, and the public URL serves it', async () => {
    expect((await put(PNG, 'image/png')).error).toBeNull();
    expect((await put(PNG, 'image/png')).error).toBeNull();
    const { data } = owner.client.storage.from('avatars').getPublicUrl(path);
    expect((await fetch(data.publicUrl)).status).toBe(200);
  });

  it('refuses a content type outside the image allow-list', async () => {
    expect((await put(new TextEncoder().encode('<script>'), 'text/html')).error?.message).toMatch(/mime type/i);
  });

  it('takes exactly 6 MB and refuses one byte more', async () => {
    expect((await put(new Uint8Array(6 * 1024 * 1024), 'image/png')).error).toBeNull();
    expect((await put(new Uint8Array(6 * 1024 * 1024 + 1), 'image/png')).error?.message).toMatch(/maximum allowed size/i);
  });

  it('anon cannot list the bucket', async () => {
    await put(PNG, 'image/png');
    const { data, error } = await createAnonClient().storage.from('avatars').list(owner.id);
    expect(error).toBeNull();
    expect(data).toEqual([]);
  });

  it('the owner can still list their own folder', async () => {
    const { data, error } = await owner.client.storage.from('avatars').list(owner.id);
    expect(error).toBeNull();
    expect(data?.map((f) => f.name)).toEqual(['avatar']);
  });
});
