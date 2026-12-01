// The profile photo's rules, shared by the browser (before upload) and saveAvatar (after upload).
export const AVATAR_MAX_BYTES = 6 * 1024 * 1024;
export const PICTURE_ACCEPT = 'image/jpeg,image/png,image/webp';

// Declared MIME type -> the bytes the file must start with (WebP also carries "WEBP" at offset 8).
const SIGNATURES: Record<string, number[]> = {
  'image/jpeg': [0xff, 0xd8, 0xff],
  'image/png': [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a],
  'image/webp': [0x52, 0x49, 0x46, 0x46],
};

/** The declared type is client input, so the file's first bytes must match it. */
export async function isPicture(file: Blob): Promise<boolean> {
  const signature = SIGNATURES[file.type];
  if (!signature) return false;
  const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  if (!signature.every((byte, i) => head[i] === byte)) return false;
  return file.type !== 'image/webp' || String.fromCharCode(...head.slice(8, 12)) === 'WEBP';
}
