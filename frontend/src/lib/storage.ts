/** Small per-device preferences. Private windows may refuse storage, so failures are ignored. */
export function readPreference(key: string, fallback: string) {
  try { return localStorage.getItem(`sakhi-${key}`) ?? fallback; } catch { return fallback; }
}
export function savePreference(key: string, value: string) {
  try { localStorage.setItem(`sakhi-${key}`, value); } catch { /* not available */ }
}
