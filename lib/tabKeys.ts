// Arrow-key movement for a tablist (A14, Ivan's pick B, 2026-12-06). Returns the key to select and focus, or
// null for any key that is not tablist navigation.
export function nextTab<K extends string>(keys: readonly K[], current: K, key: string): K | null {
  const i = keys.indexOf(current);
  if (i < 0) return null;
  if (key === 'ArrowRight' || key === 'ArrowDown') return keys[(i + 1) % keys.length];
  if (key === 'ArrowLeft' || key === 'ArrowUp') return keys[(i - 1 + keys.length) % keys.length];
  if (key === 'Home') return keys[0];
  if (key === 'End') return keys[keys.length - 1];
  return null;
}
