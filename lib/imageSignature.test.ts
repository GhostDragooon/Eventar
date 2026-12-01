// The picture check shared by the browser (before upload) and the server (after upload).
import { describe, expect, it } from 'vitest';
import { AVATAR_MAX_BYTES, isPicture } from './imageSignature';

const PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0];
const JPEG = [0xff, 0xd8, 0xff, 0xe0, 0, 0, 0, 0, 0, 0, 0, 0];
const WEBP = [...Buffer.from('RIFF'), 0, 0, 0, 0, ...Buffer.from('WEBP')];
const file = (bytes: number[], type: string) => new Blob([new Uint8Array(bytes)], { type });

describe('isPicture', () => {
  it('allows 6 MB', () => expect(AVATAR_MAX_BYTES).toBe(6 * 1024 * 1024));

  it.each([['image/png', PNG], ['image/jpeg', JPEG], ['image/webp', WEBP]])('accepts a real %s file', async (type, bytes) => {
    expect(await isPicture(file(bytes, type))).toBe(true);
  });

  it.each([
    ['HTML declared as PNG', 'image/png', [...Buffer.from('<html><script>')]],
    ['JPEG bytes declared as PNG', 'image/png', JPEG],
    ['a RIFF file that is not WebP', 'image/webp', [...Buffer.from('RIFF'), 0, 0, 0, 0, ...Buffer.from('WAVE')]],
    ['a file shorter than its signature', 'image/png', [0x89, 0x50]],
    ['a type outside the list', 'image/gif', [...Buffer.from('GIF89a')]],
    ['no declared type', '', PNG],
  ])('refuses %s', async (_name, type, bytes) => {
    expect(await isPicture(file(bytes, type))).toBe(false);
  });
});
