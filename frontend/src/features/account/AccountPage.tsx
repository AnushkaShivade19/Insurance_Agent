import { Languages, LogOut, Monitor, Moon, Sun } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import type { MessageKey } from '@shared/messages';
import { rupees, safePath } from '@shared/format';
import { ApiError } from '../../api/client';
import { useAccount, useDashboard } from '../../api/queries';
import { useApp } from '../../app/AppProvider';
import { LanguageSheet } from '../../app/LanguageSheet';
import { type ThemeChoice, useTheme } from '../../app/theme';
import { Alert, Field, Query, SAKHI } from '../../ui';
import { PolicyCard } from './PolicyCard';

const SERVER_PAGES = ['/o/', '/admin', '/accounts/'];

export default function AccountPage() {
  const { user } = useApp();
  return <div className="page">{user ? <Signed /> : <SignIn />}<Settings /></div>;
}

function SignIn() {
  const { config, t, errorText } = useApp();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const account = useAccount<Record<string, string>>(mode === 'login' ? '/api/auth/login/' : '/api/auth/register/');
  const fields = account.error instanceof ApiError ? account.error.fields : {};
  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    account.mutate(Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>, {
      onSuccess: () => {
        const next = safePath(params.get('next'), '/me');
        // Pages the server draws (OAuth consent for an MCP client, the admin) need a real page load.
        if (SERVER_PAGES.some((prefix) => next.startsWith(prefix))) window.location.assign(next);
        else navigate(next, { replace: true });
      },
    });
  };
  return (
    <>
      <div className="rise flex items-center gap-4">
        <img src={SAKHI.face} alt="" className="size-16 rounded-full object-cover" />
        <h1 className="text-2xl">{t('guestTitle')}</h1>
      </div>
      <div className="card space-y-4">
        <div className="grid grid-cols-2 gap-1 rounded-full bg-surface-alt p-1" role="tablist">
          {(['login', 'register'] as const).map((m) => (
            <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => { setMode(m); account.reset(); }}
              className={`min-h-10 cursor-pointer rounded-full text-sm font-semibold transition ${mode === m ? 'bg-surface text-text shadow-[var(--shadow)]' : 'text-muted'}`}>{t(m)}</button>
          ))}
        </div>
        {config.google_login && <a href="/accounts/google/login/" className="btn w-full">{t('google')}</a>}
        <form key={mode} onSubmit={onSubmit} className="space-y-3">
          {mode === 'register' && <Field label={t('firstName')} error={fields.first_name}><input name="first_name" autoComplete="given-name" required className="input" /></Field>}
          <Field label={mode === 'login' ? t('username') : t('newUsername')} error={fields.username}><input name="username" autoComplete="username" autoCapitalize="none" required className="input" /></Field>
          {mode === 'register' && <Field label={t('email')} error={fields.email}><input name="email" type="email" autoComplete="email" required className="input" /></Field>}
          <Field label={t('password')} error={fields.password}>
            <input name="password" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={mode === 'register' ? 8 : undefined} required className="input" />
          </Field>
          {account.isError && !Object.keys(fields).length && <Alert>{errorText(account.error)}</Alert>}
          <button className="btn btn-primary w-full" disabled={account.isPending}>{t(mode)}</button>
        </form>
      </div>
    </>
  );
}

function Signed() {
  const { user, language, t } = useApp();
  const logout = useAccount<void>('/api/auth/logout/');
  const dashboard = useDashboard(language);
  const initials = (user?.name ?? '').split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();
  return (
    <>
      <div className="flex items-center gap-3">
        <span className="grid size-14 place-items-center rounded-full bg-ink-soft text-xl font-bold text-ink">{initials}</span>
        <div className="mr-auto">
          <p className="text-sm text-muted">{t('namaste')}</p>
          <h1 className="text-2xl">{user?.name}</h1>
        </div>
        <button type="button" className="icon-btn" aria-label={t('logout')} onClick={() => logout.mutate()}><LogOut size={18} /></button>
      </div>
      <Query query={dashboard}>
        {(data) => (
          <>
            <div className="rise rounded-2xl bg-teal p-5 text-white">
              <p className="text-sm text-white/75">{t('totalCover')}</p>
              <p className="text-3xl font-bold">{rupees(data.total_coverage)}</p>
              <div className="mt-4 grid grid-cols-2 gap-2">
                <Stat label={t('activePolicies')} value={data.active_count} />
                <Stat label={t('openClaims')} value={data.claims.length} />
              </div>
            </div>
            <section className="space-y-3">
              <h2>{t('myPolicies')}</h2>
              {data.policies.length
                ? [...data.policies].sort((a, b) => a.days_left - b.days_left).map((p) => <PolicyCard key={p.id} policy={p} />)
                : <p className="text-muted">{t('noPolicies')}</p>}
            </section>
          </>
        )}
      </Query>
    </>
  );
}

const Stat = ({ label, value }: { label: string; value: number }) => (
  <div className="rounded-2xl bg-white/12 px-3 py-2"><p className="text-xl font-bold">{value}</p><p className="text-xs text-white/75">{label}</p></div>
);

const THEMES: [ThemeChoice, MessageKey, typeof Sun][] = [['system', 'themeSystem', Monitor], ['light', 'themeLight', Sun], ['dark', 'themeDark', Moon]];

function Settings() {
  const { current, t } = useApp();
  const { choice, setChoice } = useTheme();
  const [choosing, setChoosing] = useState(false);
  return (
    <section className="space-y-3">
      <h2>{t('settings')}</h2>
      <div className="card space-y-4">
        <button type="button" onClick={() => setChoosing(true)} className="flex w-full cursor-pointer items-center gap-3 text-left">
          <span className="grid size-10 place-items-center rounded-2xl bg-ink-soft text-ink"><Languages size={20} /></span>
          <span className="flex-1"><span className="block font-semibold">{t('language')}</span><span className="text-sm text-muted">{current.native}</span></span>
        </button>
        <div className="grid grid-cols-3 gap-1 rounded-full bg-surface-alt p-1">
          {THEMES.map(([value, label, Icon]) => (
            <button key={value} type="button" aria-pressed={choice === value} onClick={() => setChoice(value)}
              className={`flex min-h-10 cursor-pointer items-center justify-center gap-1.5 rounded-full text-sm transition ${choice === value ? 'bg-surface font-semibold text-text shadow-[var(--shadow)]' : 'text-muted'}`}>
              <Icon size={15} aria-hidden /> <span className="truncate">{t(label)}</span>
            </button>
          ))}
        </div>
      </div>
      {choosing && <LanguageSheet onClose={() => setChoosing(false)} />}
    </section>
  );
}
