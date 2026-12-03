import { createContext, type ReactNode, use, useCallback, useEffect, useMemo, useState } from 'react';
import { readPreference, savePreference } from '../lib/storage';

export type ThemeChoice = 'system' | 'light' | 'dark';
interface Theme { choice: ThemeChoice; dark: boolean; setChoice: (choice: ThemeChoice) => void }

const ThemeContext = createContext<Theme | null>(null);
const query = () => window.matchMedia?.('(prefers-color-scheme: dark)');

/** Light, dark or the phone's own setting. index.html applies the saved choice before the first paint. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [choice, setChoiceState] = useState<ThemeChoice>(() => readPreference('theme', 'system') as ThemeChoice);
  const [systemDark, setSystemDark] = useState(() => query()?.matches ?? false);
  useEffect(() => {
    const media = query();
    if (!media) return;
    const change = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    media.addEventListener('change', change);
    return () => media.removeEventListener('change', change);
  }, []);
  const dark = choice === 'dark' || (choice === 'system' && systemDark);
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#262624' : '#ffffff');
  }, [dark]);
  const setChoice = useCallback((next: ThemeChoice) => { setChoiceState(next); savePreference('theme', next); }, []);
  const value = useMemo(() => ({ choice, dark, setChoice }), [choice, dark, setChoice]);
  return <ThemeContext value={value}>{children}</ThemeContext>;
}

export function useTheme() {
  const value = use(ThemeContext);
  if (!value) throw new Error('useTheme needs ThemeProvider');
  return value;
}
