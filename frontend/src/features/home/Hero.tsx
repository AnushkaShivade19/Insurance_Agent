import { Mic } from 'lucide-react';
import { Link } from 'react-router';
import type { MessageKey } from '@shared/messages';
import { useApp } from '../../app/AppProvider';
import { SAKHI } from '../../ui';

const TRY: MessageKey[] = ['voice1', 'voice2', 'voice4'];

/** A plain greeting, then one flat bar to ask Sakhi: tap the words to chat, the microphone to talk. */
export function Hero() {
  const { user, t } = useApp();
  const first = user?.name?.split(/\s+/)[0];
  return (
    <section className="space-y-4">
      <div className="rise">
        <h1 className="text-[1.75rem]">{t('namaste')}{first ? `, ${first}` : ''}</h1>
        <p className="text-muted">{t('askAnything')}</p>
      </div>

      <div className="rise flex items-center gap-3 rounded-2xl bg-surface-alt p-2 pl-2.5" style={{ animationDelay: '60ms' }}>
        <Link to="/sakhi" className="flex min-h-12 min-w-0 flex-1 items-center gap-3">
          <span className="relative shrink-0">
            <img src={SAKHI.face} alt="" width="44" height="44" className="size-11 rounded-full object-cover" />
            <span aria-hidden className="absolute -right-0.5 -bottom-0.5 size-3.5 rounded-full border-2 border-surface-alt bg-[#22c55e]" />
          </span>
          <span className="min-w-0">
            <span className="block text-[15px] font-bold leading-tight">{t('sakhiName')}</span>
            <span className="block truncate text-sm text-muted">{t('placeholder')}</span>
          </span>
        </Link>
        <Link to="/sakhi?call=1" aria-label={t('talkToSakhi')}
          className="grid size-12 shrink-0 place-items-center rounded-xl bg-gold text-white transition active:scale-90">
          <Mic size={22} aria-hidden />
        </Link>
      </div>

      <div className="scroll-row rise" style={{ animationDelay: '120ms' }}>
        {TRY.map((key) => (
          <Link key={key} to={`/sakhi?ask=${encodeURIComponent(t(key))}`} className="chip">{t(key)}</Link>
        ))}
      </div>
    </section>
  );
}
