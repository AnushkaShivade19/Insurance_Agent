import { ChevronRight, Mic, Plus } from 'lucide-react';
import { Link } from 'react-router';
import { date, rupees } from '@shared/format';
import { useDashboard } from '../../api/queries';
import { useApp } from '../../app/AppProvider';
import { Query, StatusTag } from '../../ui';

/** My claims, and two ways to start one: tell Sakhi, or fill it in. */
export default function ClaimsPage() {
  const { language, t } = useApp();
  return (
    <div className="page">
      <h1>{t('claims')}</h1>
      <div className="grid grid-cols-2 gap-3">
        <Link to={`/sakhi?ask=${encodeURIComponent(t('askClaim'))}`} className="card card-link flex flex-col gap-3 bg-ink text-on-ink">
          <Mic size={26} aria-hidden />
          <span className="font-bold">{t('talkToSakhi')}</span>
        </Link>
        <Link to="/claims/new" className="card card-link flex flex-col gap-3">
          <Plus size={26} className="text-ink" aria-hidden />
          <span className="font-bold">{t('newClaim')}</span>
        </Link>
      </div>
      <Query query={useDashboard(language)}>
        {(data) => data.claims.length ? (
          <ul className="space-y-2">
            {data.claims.map((claim) => (
              <li key={claim.id}>
                <Link to={`/claims/${claim.id}`} className="card card-link flex items-center gap-3">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">#{claim.id} · {claim.product_name}</span>
                    <span className="text-sm text-muted">{date(claim.incident_date ?? claim.date_filed, language)} · {claim.claim_amount ? rupees(claim.claim_amount) : t('notGiven')}</span>
                  </span>
                  <StatusTag status={claim.status} label={claim.status_label} />
                  <ChevronRight size={18} className="text-muted" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        ) : <p className="py-8 text-center text-muted">{t('noClaims')}</p>}
      </Query>
    </div>
  );
}
