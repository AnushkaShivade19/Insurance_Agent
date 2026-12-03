import { Check, Mic, Search, Volume2, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Language } from '@shared/types';
import { useApp } from './AppProvider';

const POPULAR = ['en', 'hi', 'mr', 'bn', 'ta', 'te'];

/** Pick a language: six common ones as big buttons, then all 23 in a list, each in its own script. */
export function LanguageSheet({ onClose }: { onClose: () => void }) {
  const { config, language, setLanguage, t } = useApp();
  const [search, setSearch] = useState('');
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', close);
    document.body.style.overflow = 'hidden';
    return () => { window.removeEventListener('keydown', close); document.body.style.overflow = ''; };
  }, [onClose]);
  const pick = (code: string) => { setLanguage(code); onClose(); };
  const words = search.trim().toLowerCase();
  const shown = config.languages.filter((l) => !words || `${l.name} ${l.native} ${l.code}`.toLowerCase().includes(words));
  const popular = POPULAR.map((code) => config.languages.find((l) => l.code === code)).filter((l): l is Language => !!l);

  // Drawn at the top of the page: inside the blurred top bar, "fixed" would only cover the bar.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/45 backdrop-blur-[2px] sm:items-center" onClick={onClose}>
      <div role="dialog" aria-modal aria-label={t('chooseLanguage')} onClick={(event) => event.stopPropagation()}
        className="rise flex max-h-[88dvh] w-full max-w-xl flex-col rounded-t-[1.75rem] bg-bg shadow-2xl sm:rounded-[1.75rem]">
        <div className="mx-auto mt-2.5 h-1.5 w-10 rounded-full bg-line sm:hidden" aria-hidden />
        <header className="flex items-center gap-3 px-5 pt-3 pb-2">
          <h2 className="mr-auto text-xl">{t('chooseLanguage')}</h2>
          <button type="button" className="icon-btn" aria-label={t('cancel')} onClick={onClose}><X size={18} /></button>
        </header>

        <label className="mx-5 my-2 flex items-center gap-2 rounded-2xl bg-surface-alt px-4 focus-within:ring-2 focus-within:ring-ink/30">
          <Search size={18} className="text-muted" aria-hidden />
          <input ref={box} value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t('searchLanguages')} aria-label={t('searchLanguages')}
            className="min-h-12 flex-1 bg-transparent outline-none placeholder:text-muted/70" />
          {search && <button type="button" onClick={() => { setSearch(''); box.current?.focus(); }} aria-label={t('cancel')} className="text-muted"><X size={16} /></button>}
        </label>

        <div className="overflow-y-auto overscroll-contain px-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))]">
          {!words && (
            <div className="grid grid-cols-3 gap-2 py-2">
              {popular.map((l) => (
                <button key={l.code} type="button" onClick={() => pick(l.code)} aria-pressed={l.code === language}
                  className={`flex min-h-16 cursor-pointer flex-col items-center justify-center rounded-2xl border px-2 transition active:scale-95 ${
                    l.code === language ? 'border-ink bg-ink text-on-ink' : 'border-line bg-surface'}`}>
                  <span className="text-lg leading-tight font-bold">{l.native}</span>
                  <span className={`text-[11px] ${l.code === language ? 'opacity-80' : 'text-muted'}`}>{l.name}</span>
                </button>
              ))}
            </div>
          )}

          <ul className="mt-2 divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface">
            {shown.map((l) => <Row key={l.code} language={l} chosen={l.code === language} onPick={() => pick(l.code)} />)}
            {!shown.length && <li className="px-4 py-6 text-center text-muted">—</li>}
          </ul>
          <p className="mt-3 flex items-center justify-center gap-4 text-xs text-muted">
            <span className="flex items-center gap-1"><Mic size={13} className="text-gold" /> {t('mic')}</span>
            <span className="flex items-center gap-1"><Volume2 size={13} className="text-gold" /> {t('listen')}</span>
          </p>
        </div>
      </div>
    </div>,
    document.body,
  );
}

function Row({ language: l, chosen, onPick }: { language: Language; chosen: boolean; onPick: () => void }) {
  return (
    <li>
      <button type="button" onClick={onPick} aria-pressed={chosen}
        className={`flex w-full cursor-pointer items-center gap-3 px-4 py-3 text-left transition active:bg-surface-alt ${chosen ? 'bg-ink-soft' : ''}`}>
        <span aria-hidden className={`grid size-10 shrink-0 place-items-center rounded-full text-lg font-bold ${chosen ? 'bg-ink text-on-ink' : 'bg-surface-alt text-ink'}`}>
          {Array.from(l.native)[0]}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold">{l.native}</span>
          <span className="block text-xs text-muted">{l.name}</span>
        </span>
        <span className="flex gap-1.5 text-gold" aria-hidden>
          {l.hears && <Mic size={15} />}
          {l.speaks && <Volume2 size={15} />}
        </span>
        {chosen ? <Check size={20} className="text-ink" aria-label="✓" /> : <span className="w-5" />}
      </button>
    </li>
  );
}
