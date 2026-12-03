import { useEffect, useState } from 'react';

interface InstallPrompt extends Event { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }

let saved: InstallPrompt | null = null;
const listeners = new Set<() => void>();
if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault(); // shown from our own button instead
    saved = event as InstallPrompt;
    listeners.forEach((notify) => notify());
  });
  window.addEventListener('appinstalled', () => { saved = null; listeners.forEach((notify) => notify()); });
}

/** Android offers to install the site as an app. `install` is null when it cannot (already installed, or iPhone). */
export function useInstall() {
  const [, rerender] = useState(0);
  useEffect(() => {
    const notify = () => rerender((n) => n + 1);
    listeners.add(notify);
    return () => { listeners.delete(notify); };
  }, []);
  if (!saved) return null;
  return async () => {
    const prompt = saved;
    saved = null;
    await prompt?.prompt();
    listeners.forEach((notify) => notify());
  };
}

/** False while the phone has no network at all. */
export function useOnline() {
  const [online, setOnline] = useState(() => (typeof navigator === 'undefined' ? true : navigator.onLine));
  useEffect(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener('online', up);
    window.addEventListener('offline', down);
    return () => { window.removeEventListener('online', up); window.removeEventListener('offline', down); };
  }, []);
  return online;
}
