import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Mic, RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { api } from '../../api/client';
import { date, rupees } from '@shared/format';
import type { Policy } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { Alert, Photo } from '../../ui';

const YEAR = 365;

/** One of my policies at a glance: how much of the year is left, when to renew, and a button to do it. */
export function PolicyCard({ policy }: { policy: Policy }) {
  const { language, t, errorText } = useApp();
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const renew = useMutation({
    mutationFn: () => api.post(`/api/policies/${policy.id}/renew/`),
    onSuccess: () => { setAsking(false); void client.invalidateQueries({ queryKey: ['dashboard'] }); },
  });
  const left = policy.days_left;
  const pending = policy.status === 'PENDING_APPROVAL';
  const tone = pending ? 'text-gold-ink' : left < 0 ? 'text-danger' : left <= 30 ? 'text-coral' : 'text-ink';
  const bar = pending ? 'bg-gold' : left < 0 ? 'bg-danger' : left <= 30 ? 'bg-coral' : 'bg-ink';
  const used = Math.min(1, Math.max(0, (YEAR - left) / YEAR));

  return (
    <article className="card space-y-3">
      <div className="flex items-center gap-3">
        <Photo type={policy.product_type} small className="size-14 rounded-2xl" />
        <div className="min-w-0 flex-1">
          <h3 className="truncate">{policy.product_name}</h3>
          <p className="text-sm text-muted">{policy.policy_number} · {rupees(policy.sum_assured)}</p>
        </div>
        {!pending && (
          <p className={`text-right leading-none ${tone}`}>
            <strong className="block text-2xl">{Math.abs(left)}</strong>
            <span className="text-xs text-muted">{left < 0 ? t('ended') : t('days')}</span>
          </p>
        )}
      </div>
      {pending ? <span className="tag bg-gold-soft text-gold-ink">{t('pendingApproval')}</span> : (
        <div className="space-y-1">
          <div className="h-1.5 overflow-hidden rounded-full bg-surface-alt"><div className={`h-full rounded-full ${bar}`} style={{ width: `${used * 100}%` }} /></div>
          <p className="flex justify-between text-xs text-muted">
            <span>{left < 0 ? t('ended') : t('endsIn')} · {date(policy.expiry_date, language)}</span>
            {left >= 0 && left <= 30 && <strong className={tone}>{t('renewDue')}</strong>}
          </p>
        </div>
      )}
      {renew.isError && <Alert>{errorText(renew.error)}</Alert>}
      {renew.isSuccess ? <Alert kind="success">{t('renewSent')}</Alert> : asking ? (
        <div className="space-y-2">
          <p className="text-sm">{t('renewAsk')}</p>
          <div className="flex gap-2">
            <button type="button" className="btn btn-primary btn-small flex-1" disabled={renew.isPending} onClick={() => renew.mutate()}>{t('renewNow')}</button>
            <button type="button" className="btn btn-small flex-1" onClick={() => setAsking(false)}>{t('notYet')}</button>
          </div>
        </div>
      ) : (
        <div className="flex gap-2">
          {policy.can_renew && <button type="button" className="btn btn-primary btn-small flex-1" onClick={() => setAsking(true)}><RefreshCw size={16} aria-hidden /> {t('renewNow')}</button>}
          <Link to={`/sakhi?ask=${encodeURIComponent(`${t('voice3')}: ${policy.policy_number}`)}`} className="btn btn-small flex-1"><Mic size={16} aria-hidden /> {t('changeByVoice')}</Link>
        </div>
      )}
    </article>
  );
}
