import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, type ReactNode, use, useCallback, useEffect, useMemo, useState } from 'react';
import { api, ApiError } from '../api/client';
import { useMe } from '../api/queries';
import type { Config, Language, User } from '@shared/types';
import { addMessages, isBuiltIn, type MessageKey, type Messages, translate } from '@shared/messages';

interface AppState {
  config: Config;
  user: User | null;
  language: string;
  /** The chosen language's details: its name, and whether it can be heard and spoken. */
  current: Language;
  setLanguage: (code: string) => void;
  speechCode: (code?: string) => string;
  t: (key: MessageKey) => string;
  errorText: (error: unknown) => string;
}

const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const state = use(AppContext);
  if (!state) throw new Error('useApp needs AppProvider');
  return state;
}

export function describeError(error: unknown, t: (key: MessageKey) => string) {
  if (!(error instanceof ApiError)) return t('failed');
  if (error.status === 0) return t('offline');
  if (error.status === 429) return t('slow');
  return error.message || t('failed');
}

/** Loads what every screen needs, then keeps the language and the signed-in user. */
export function AppProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const config = useQuery({ queryKey: ['config'], queryFn: () => api.get<Config>('/api/config/'), staleTime: Infinity });
  const me = useMe();
  // With no network the sign-in check cannot run (it is never stored), so the app opens as a guest with the saved public pages.
  const offlineGuest = me.error instanceof ApiError && me.error.status === 0;
  const user = offlineGuest ? null : me.data;
  const [chosen, setChosen] = useState<string | null>(null);
  const language = chosen ?? config.data?.language ?? 'en';

  const setLanguage = useCallback((code: string) => {
    setChosen(code);
    api.post('/api/language/', { language: code }).catch(() => {}); // the screen has already changed
    void client.invalidateQueries({ queryKey: ['dashboard'] });
  }, [client]);

  useEffect(() => { document.documentElement.lang = language; }, [language]);

  // Languages the site does not carry come from the server, machine translated by Bhashini.
  const messages = useQuery({
    queryKey: ['messages', language],
    queryFn: async () => { addMessages(language, await api.get<Messages>(`/api/messages/${language}/`)); return true; },
    enabled: !isBuiltIn(language),
    staleTime: Infinity,
  });
  const loaded = isBuiltIn(language) || messages.isSuccess;

  // eslint-disable-next-line react-hooks/exhaustive-deps -- `loaded` changes when the text arrives
  const t = useCallback((key: MessageKey) => translate(language, key), [language, loaded]);
  const value = useMemo<AppState | null>(() => config.data && user !== undefined ? {
    config: config.data,
    user,
    language,
    current: config.data.languages.find((l) => l.code === language) ?? { code: 'en', name: 'English', native: 'English', speech: 'en-IN' },
    setLanguage,
    speechCode: (code = language) => config.data.languages.find((l) => l.code === code)?.speech ?? 'en-IN',
    t,
    errorText: (error) => describeError(error, t),
  } : null, [config.data, user, language, setLanguage, t]);

  if (value) return <AppContext value={value}>{children}</AppContext>;
  const failed = config.error ?? (offlineGuest ? null : me.error);
  return (
    <main className="grid min-h-dvh place-items-center p-6 text-center">
      {failed ? (
        <div role="alert" className="space-y-4">
          <p>{describeError(failed, t)}</p>
          <button className="btn btn-ink" onClick={() => { void config.refetch(); void me.refetch(); }}>{t('retry')}</button>
        </div>
      ) : <img src="/icon-512.png" alt="BimaSakhi" width="120" height="120" className="breathe size-30" />}
    </main>
  );
}
