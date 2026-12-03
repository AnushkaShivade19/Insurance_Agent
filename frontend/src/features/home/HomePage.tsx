import { ChevronRight } from 'lucide-react';
import { Link } from 'react-router';
import { typeKey } from '@shared/messages';
import { useDashboard } from '../../api/queries';
import { useApp } from '../../app/AppProvider';
import { Photo } from '../../ui';
import { Hero } from './Hero';
import { Schemes, WhyInsurance } from './WhyInsurance';

/** Like a fintech home: greeting and Sakhi, my policies at a glance, what can be insured,
    low-cost government schemes, and why cover matters. */
export default function HomePage() {
  const { config, user, t } = useApp();
  return (
    <div className="page space-y-8">
      <Hero />

      {user && <MyPolicies />}

      <section className="space-y-3">
        <div className="section-head">
          <h2>{t('explore')}</h2>
          <Link to="/policies" className="flex items-center text-sm font-semibold text-ink">{t('seeAll')} <ChevronRight size={16} /></Link>
        </div>
        <div className="grid grid-cols-3 gap-x-3 gap-y-4">
          {config.product_types.map((type) => (
            <Link key={type.code} to={`/policies?type=${type.code}`} className="space-y-1.5 text-center transition active:scale-95">
              <Photo type={type.code} small className="aspect-square w-full rounded-2xl" />
              <span className="block text-sm font-semibold">{t(typeKey(type.code))}</span>
            </Link>
          ))}
        </div>
      </section>

      <Schemes />
      <WhyInsurance />
    </div>
  );
}

/** Each policy as a small tile: what it is and how many days are left, nearest end first. */
function MyPolicies() {
  const { language, t } = useApp();
  const dashboard = useDashboard(language);
  const policies = [...(dashboard.data?.policies ?? [])].sort((a, b) => a.days_left - b.days_left);
  if (!policies.length) return null;
  return (
    <section className="space-y-3">
      <div className="section-head">
        <h2>{t('myPolicies')}</h2>
        <Link to="/me" className="flex items-center text-sm font-semibold text-ink">{t('seeAll')} <ChevronRight size={16} /></Link>
      </div>
      <div className="scroll-row gap-3">
        {policies.map((p) => {
          const pending = p.status === 'PENDING_APPROVAL';
          const soon = !pending && p.days_left <= 30;
          return (
            <Link key={p.id} to="/me" className="w-40 shrink-0 space-y-3 rounded-2xl border border-line p-3 transition active:scale-[0.98]">
              <Photo type={p.product_type} small className="size-10 rounded-xl" />
              <p className="truncate text-sm font-semibold">{p.product_name}</p>
              {pending ? <span className="tag bg-gold-soft text-gold-ink">{t('pendingApproval')}</span> : (
                <p className="leading-none">
                  <strong className={`text-2xl ${p.days_left < 0 ? 'text-danger' : soon ? 'text-gold-ink' : 'text-ink'}`}>{Math.abs(p.days_left)}</strong>{' '}
                  <span className="text-xs text-muted">{p.days_left < 0 ? t('ended') : t('days')}</span>
                </p>
              )}
            </Link>
          );
        })}
      </div>
    </section>
  );
}
