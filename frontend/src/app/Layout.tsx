import { ChevronDown, Download, FileText, House, Languages, ShieldCheck, UserRound, WifiOff } from 'lucide-react';
import { type ReactNode, useEffect, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router';
import type { MessageKey } from '@shared/messages';
import { useInstall, useOnline } from '../lib/pwa';
import { LOGO, SAKHI } from '../ui';
import { useApp } from './AppProvider';
import { LanguageSheet } from './LanguageSheet';

const TABS: [string, MessageKey, typeof House][] = [['/', 'home', House], ['/policies', 'products', ShieldCheck]];
const TABS_RIGHT: [string, MessageKey, typeof House][] = [['/claims', 'claims', FileText], ['/me', 'dashboard', UserRound]];

/** Phone-shaped everywhere: a slim top bar, the page, and five places at the bottom with Sakhi in the middle. */
export function Layout({ children }: { children: ReactNode }) {
  const { t } = useApp();
  const { pathname } = useLocation();
  const onSakhi = pathname.startsWith('/sakhi');
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return (
    <div className="min-h-dvh bg-bg">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-full focus:bg-surface focus:px-4 focus:py-2">{t('skip')}</a>
      {!onSakhi && <TopBar />}
      <Offline />
      <main id="main" className="mx-auto w-full max-w-xl">{children}</main>
      <BottomBar />
    </div>
  );
}

function TopBar() {
  const { user, current, t } = useApp();
  const [choosing, setChoosing] = useState(false);
  const install = useInstall();
  const initials = (user?.name ?? '').split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-bg pt-[env(safe-area-inset-top)]">
      <div className="mx-auto flex h-14 max-w-xl items-center gap-2 px-4">
        <Link to="/" className="mr-auto flex items-center gap-2 font-bold text-text" aria-label="BimaSakhi">
          <img src={LOGO} alt="" width="36" height="36" className="size-9 rounded-xl bg-white object-contain" />
          <span className="text-lg">Bima<span className="text-gold">Sakhi</span></span>
        </Link>
        {install && (
          <button type="button" onClick={() => void install()} className="flex h-9 cursor-pointer items-center gap-1.5 rounded-lg bg-gold px-3 text-sm font-bold text-white">
            <Download size={16} aria-hidden /> {t('install')}
          </button>
        )}
        <button type="button" onClick={() => setChoosing(true)} aria-label={`${t('chooseLanguage')}: ${current.name}`}
          className="flex h-9 max-w-[9.5rem] cursor-pointer items-center gap-1.5 rounded-lg bg-surface-alt pr-2 pl-2.5 text-sm font-semibold transition active:scale-95">
          <Languages size={17} className="shrink-0 text-ink" aria-hidden />
          <span className="truncate">{current.native}</span>
          <ChevronDown size={15} className="shrink-0 text-muted" aria-hidden />
        </button>
        <Link to="/me" aria-label={t('dashboard')} className="grid size-9 place-items-center rounded-full bg-ink-soft text-sm font-bold text-ink">
          {user ? initials || '•' : <UserRound size={18} />}
        </Link>
      </div>
      {choosing && <LanguageSheet onClose={() => setChoosing(false)} />}
    </header>
  );
}

/** A slim line while the phone has no network: what was opened before still works. */
function Offline() {
  const { t } = useApp();
  if (useOnline()) return null;
  return (
    <p role="status" className="sticky top-14 z-20 mx-auto flex max-w-xl items-center justify-center gap-2 bg-gold-soft px-4 py-1.5 text-sm font-semibold text-gold-ink">
      <WifiOff size={15} aria-hidden /> {t('offline')}
    </p>
  );
}

function BottomBar() {
  const { t } = useApp();
  const tab = ([to, label, Icon]: [string, MessageKey, typeof House]) => (
    <NavLink key={to} to={to} end={to === '/'}
      className={({ isActive }) => `flex flex-1 flex-col items-center gap-0.5 pt-2 text-[11px] font-semibold transition ${isActive ? 'text-ink' : 'text-muted'}`}>
      {({ isActive }) => <><Icon size={22} strokeWidth={isActive ? 2.4 : 1.8} aria-hidden />{t(label)}</>}
    </NavLink>
  );
  return (
    <nav aria-label={t('mainNav')} className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-bg pb-[env(safe-area-inset-bottom)]">
      <div className="mx-auto flex h-16 max-w-xl items-stretch px-2">
        {TABS.map(tab)}
        <NavLink to="/sakhi" className="flex flex-1 flex-col items-center gap-0.5 text-[11px] font-semibold text-muted" aria-label={t('talkToSakhi')}>
          {({ isActive }) => (
            <>
              <span className={`mt-1.5 rounded-full p-0.5 ring-2 transition ${isActive ? 'ring-ink' : 'ring-transparent'}`}>
                <img src={SAKHI.face} alt="" className="size-7 rounded-full object-cover" />
              </span>
              <span className={isActive ? 'text-ink' : ''}>{t('sakhiName')}</span>
            </>
          )}
        </NavLink>
        {TABS_RIGHT.map(tab)}
      </div>
    </nav>
  );
}
