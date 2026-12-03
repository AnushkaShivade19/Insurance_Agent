import { CircleAlert, CircleCheck, CircleX } from 'lucide-react';
import { useState } from 'react';
import type { Assessment as Opinion, Checklist } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { rupees, webUrl } from '@shared/format';
import type { MessageKey } from '@shared/messages';
import { Alert } from '../../ui';

const STYLE: Record<Opinion['verdict'], string> = {
  PAYABLE: 'bg-green-100 text-green-900', NOT_PAYABLE: 'bg-red-100 text-red-900', MORE_INFO: 'bg-orange-100 text-orange-900', PERSON: 'bg-amber-100 text-amber-900',
};
const ICON = { pass: CircleCheck, fail: CircleX, ask: CircleAlert };
const COLOR = { pass: 'text-ink', fail: 'text-danger', ask: 'text-gold-ink' };

/** A first opinion on the claim. Documents are read only after the customer ticks the box. */
export function Assessment({ state, busy, disabled, onAssess }: {
  state: Checklist; busy: boolean; disabled: boolean; onAssess: (consent: boolean) => void;
}) {
  const { t } = useApp();
  const [consent, setConsent] = useState(state.ai_consent);
  const opinion = state.assessment;
  if (!opinion && !state.editable) return null;
  return (
    <section className="space-y-3 rounded-xl border border-line bg-paper p-4" aria-label={t('firstOpinion')}>
      <h4 className="font-semibold">{t('firstOpinion')}</h4>
      {opinion && <Result opinion={opinion} />}
      {state.editable && (
        <>
          {!state.ai_consent && (
            <label className="flex items-start gap-3 text-sm">
              <input type="checkbox" className="mt-1 size-5 shrink-0" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
              <span>{t('consentText')}</span>
            </label>
          )}
          <button type="button" className="btn" disabled={disabled} onClick={() => onAssess(consent)}>
            {busy ? t('checkingClaim') : opinion ? t('checkAgain') : t('checkClaim')}
          </button>
        </>
      )}
    </section>
  );
}

function Result({ opinion }: { opinion: Opinion }) {
  const { t } = useApp();
  return (
    <div className="space-y-3" role="status">
      <p className="flex flex-wrap items-center gap-2">
        <span className={`tag ${STYLE[opinion.verdict]}`}>{t(`v_${opinion.verdict}` as MessageKey)}</span>
        {opinion.estimate && <strong>{t('upTo')} {rupees(opinion.estimate)}</strong>}
      </p>
      {opinion.summary && <p>{opinion.summary}</p>}
      {!opinion.complete && <Alert kind="info">{t('wordingNotRead')}</Alert>}
      <ul className="space-y-1 text-sm">
        {opinion.checks.map((check) => {
          const Icon = ICON[check.status];
          return (
            <li key={check.code} className="flex items-start gap-2">
              <Icon size={18} className={`mt-0.5 shrink-0 ${COLOR[check.status]}`} aria-hidden />
              <span><strong>{t(`c_${check.code}` as MessageKey)}</strong> <span className="text-muted">{check.detail}</span></span>
            </li>
          );
        })}
      </ul>
      {opinion.clauses.length > 0 && (
        <div className="space-y-2">
          <h5 className="font-semibold">{t('fromYourPolicy')}</h5>
          {opinion.clauses.map((clause) => (
            <blockquote key={clause.quote} className="border-l-4 border-line pl-3 text-sm">
              “{clause.quote}” <a className="underline" href={webUrl(clause.url)} target="_blank" rel="noopener noreferrer">{t('page')} {clause.page}</a>
            </blockquote>
          ))}
        </div>
      )}
      <p className="text-sm text-muted">{t('personDecides')}</p>
    </div>
  );
}
