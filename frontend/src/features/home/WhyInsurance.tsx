import { ChevronRight, HeartPulse, type LucideIcon, Users, Wheat } from 'lucide-react';
import { Link } from 'react-router';
import type { MessageKey } from '@shared/messages';
import type { ProductType } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { Photo, SAKHI } from '../../ui';

/* Central government schemes, as of 2026: PMSBY ₹20 a year for ₹2 lakh accident cover, PMJJBY ₹436 a year for
   ₹2 lakh life cover, Ayushman Bharat PM-JAY free care up to ₹5 lakh a year per eligible family, and PMFBY where
   a farmer pays at most 2% of the sum insured for kharif crops. Check these before every launch. */
const SCHEMES: { name: MessageKey; line: MessageKey; figure: string; yearly: boolean; photo: ProductType }[] = [
  { name: 'pmsby', line: 'pmsbyLine', figure: '₹20', yearly: true, photo: 'VEHICLE' },
  { name: 'pmjjby', line: 'pmjjbyLine', figure: '₹436', yearly: true, photo: 'LIFE' },
  { name: 'pmjay', line: 'pmjayLine', figure: '₹0', yearly: false, photo: 'HEALTH' },
  { name: 'pmfby', line: 'pmfbyLine', figure: '2%', yearly: false, photo: 'CROP' },
];

const REASONS: { text: MessageKey; Icon: LucideIcon; tint: string }[] = [
  { text: 'why1', Icon: HeartPulse, tint: 'bg-rose-50 text-rose-600 dark:bg-rose-500/15 dark:text-rose-300' },
  { text: 'why2', Icon: Users, tint: 'bg-violet-50 text-violet-600 dark:bg-violet-500/15 dark:text-violet-300' },
  { text: 'why3', Icon: Wheat, tint: 'bg-lime-50 text-lime-700 dark:bg-lime-500/15 dark:text-lime-300' },
];

/** Government schemes that cost very little, then why cover matters. Each scheme opens Sakhi to explain it. */
export function Schemes() {
  const { t } = useApp();
  return (
    <section className="space-y-3">
      <h2>{t('schemesTitle')}</h2>
      <div className="scroll-row gap-3">
        {SCHEMES.map((s) => (
          <Link key={s.name} to={`/sakhi?ask=${encodeURIComponent(t(s.name))}`}
            className="flex w-56 shrink-0 flex-col overflow-hidden rounded-2xl border border-line transition active:scale-[0.98]">
            <Photo type={s.photo} small className="h-24 w-full" />
            <span className="flex flex-1 flex-col gap-1 p-3">
              <span className="text-xs font-semibold text-muted">{t(s.name)}</span>
              <span className="leading-none">
                <strong className="text-[1.75rem] text-ink">{s.figure}</strong>
                {s.yearly && <span className="text-sm text-muted"> / {t('perYearShort')}</span>}
              </span>
              <span className="text-sm leading-snug">{t(s.line)}</span>
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}

export function WhyInsurance() {
  const { t } = useApp();
  return (
    <>
      <section className="space-y-3">
        <h2>{t('whyTitle')}</h2>
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {REASONS.map(({ text, Icon, tint }) => (
            <li key={text} className="flex items-center gap-3 p-3.5">
              <span className={`grid size-11 shrink-0 place-items-center rounded-xl ${tint}`}><Icon size={22} aria-hidden /></span>
              <span className="leading-snug font-semibold">{t(text)}</span>
            </li>
          ))}
        </ul>
      </section>

      <Link to={`/sakhi?ask=${encodeURIComponent(t('whatCoverAsk'))}`} className="flex items-center gap-3 rounded-2xl bg-ink-soft p-4 transition active:scale-[0.98]">
        <img src={SAKHI.face} alt="" width="56" height="56" className="size-14 shrink-0 rounded-full object-cover" />
        <span className="min-w-0 flex-1">
          <span className="block font-bold">{t('helpChoose')}</span>
          <span className="block text-sm text-muted">{t('helpChooseLine')}</span>
        </span>
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-ink text-on-ink"><ChevronRight size={20} aria-hidden /></span>
      </Link>
    </>
  );
}
