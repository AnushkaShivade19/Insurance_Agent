import { FileText, Phone } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { type MessageKey, typeKey } from '@shared/messages';
import type { ChatCard } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { webUrl } from '@shared/format';
import { StatusTag } from '../../ui';
import { ClaimChecklist } from '../claims/ClaimChecklist';

const Grid = ({ children }: { children: ReactNode }) =>
  <div className="grid gap-3 sm:grid-cols-[repeat(auto-fit,minmax(220px,1fr))]">{children}</div>;

export function Card({ card, onSubmitted }: { card: ChatCard; onSubmitted: (claimId: number) => void }) {
  const { t } = useApp();
  switch (card.type) {
    case 'policies':
      return (
        <Grid>
          {card.data.map((plan, i) => (
            <article key={plan.id} className={`card flex flex-col gap-2 ${i === 0 ? 'border-2 border-gold' : ''}`}>
              <div className="flex flex-wrap gap-2">
                <span className="tag">{plan.type ? t(typeKey(plan.type)) : plan.type_label}</span>
                {i === 0 && <span className="tag bg-gold-soft text-gold-ink">{t('bestMatch')}</span>}
              </div>
              <h3>{plan.name}</h3>
              <p><strong className="text-lg">₹{plan.premium}</strong> {t('perYear')}</p>
              {plan.coverage && <p className="text-muted">{t('cover')} ₹{plan.coverage}</p>}
              <ul className="list-disc pl-5 text-sm">{(plan.reason_codes?.map((code) => t(`reason_${code}` as MessageKey)) ?? plan.reasons).map((reason) => <li key={reason}>{reason}</li>)}</ul>
              <Link to={plan.url} className="btn mt-auto">{t('view')}</Link>
            </article>
          ))}
        </Grid>
      );
    case 'claim_process':
      return (
        <article className="card space-y-3">
          <h3>{card.data.product_type ? t(typeKey(card.data.product_type)) : card.data.label}</h3>
          <h4 className="font-semibold">{t('steps')}</h4>
          <ol className="list-decimal space-y-1 pl-5">{card.data.steps.map((step) => <li key={step}>{step}</li>)}</ol>
          <h4 className="font-semibold">{t('documents')}</h4>
          <ul className="list-disc space-y-1 pl-5">
            {card.data.documents.map((doc) => <li key={doc.code}>{doc.name} <span className="text-muted">({doc.mandatory ? t('required') : t('optional')})</span></li>)}
          </ul>
        </article>
      );
    case 'claim_checklist':
      return <article className="card"><ClaimChecklist initial={card.data} onSubmitted={onSubmitted} /></article>;
    case 'claims':
      return (
        <Grid>
          {card.data.map((claim) => (
            <article key={claim.claim_id} className="card flex flex-col items-start gap-2">
              <StatusTag status={claim.status} label={claim.status_label} />
              <h3>#{claim.claim_id} · {claim.product}</h3>
              {claim.note_from_team && <p>{claim.note_from_team}</p>}
              <Link to={claim.url} className="btn mt-auto">{t('openClaim')}</Link>
            </article>
          ))}
        </Grid>
      );
    case 'agents':
      return (
        <Grid>
          {card.data.map((agent) => (
            <article key={agent.name + agent.phone} className="card flex flex-col gap-2">
              <h3>{agent.name}</h3>
              <p className="text-muted">{agent.location} · {agent.languages}</p>
              <p>{agent.specialization}</p>
              <a className="btn btn-ink mt-auto" href={`tel:${agent.phone.replace(/[^+\d]/g, '')}`}><Phone size={18} aria-hidden /> {agent.phone}</a>
            </article>
          ))}
        </Grid>
      );
    case 'policy_documents':
      return (
        <div className="space-y-2">
          <Grid>
            {card.data.map((doc) => (
              <article key={doc.url} className="card flex flex-col gap-2">
                {doc.type_label && <span className="tag self-start">{doc.product_type ? t(typeKey(doc.product_type)) : doc.type_label}</span>}
                <h3>{doc.insurer}</h3>
                <p>{doc.title}</p>
                {doc.uin && <p className="text-sm text-muted">UIN {doc.uin}</p>}
                <a className="btn mt-auto" href={webUrl(doc.url)} target="_blank" rel="noopener noreferrer">
                  <FileText size={18} aria-hidden /> {t('openDocument')} · {t('page')} {doc.page}
                </a>
              </article>
            ))}
          </Grid>
          <p className="text-sm text-muted">{t('notSoldHere')}</p>
        </div>
      );
    case 'login':
      return <Link to="/me?next=/sakhi" className="btn btn-primary">{t('loginFirst')}</Link>;
  }
}
