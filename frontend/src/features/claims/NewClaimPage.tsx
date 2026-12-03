import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { api } from '../../api/client';
import { useClaimablePolicies } from '../../api/queries';
import type { ClaimDetail } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { DetailsForm, type DetailValues } from '../claims/DetailsForm';
import { Mic } from 'lucide-react';
import { Field, Query, SAKHI } from '../../ui';

export default function NewClaim() {
  const { t, errorText } = useApp();
  const navigate = useNavigate();
  const client = useQueryClient();
  const policies = useClaimablePolicies();
  const [policy, setPolicy] = useState('');
  const create = useMutation({
    mutationFn: (values: DetailValues) => api.post<ClaimDetail>('/api/claims/', { policy_number: policy, ...values }),
    onSuccess: ({ checklist }) => {
      void client.invalidateQueries({ queryKey: ['dashboard'] });
      navigate(`/claims/${checklist.claim_id}`, { replace: true });
    },
  });
  return (
    <div className="page">
      <h1>{t('claimTitle')}</h1>
      <Link to={`/sakhi?ask=${encodeURIComponent(t('askClaim'))}`} className="card card-link flex items-center gap-3 bg-ink text-on-ink">
        <img src={SAKHI.face} alt="" className="size-12 rounded-full border-2 border-white object-cover" />
        <span className="flex-1 font-bold">{t('talkToSakhi')}</span>
        <Mic size={22} aria-hidden />
      </Link>
      <Query query={policies}>
        {(list) => list.length ? (
          <DetailsForm initial={{ incident_date: '', amount: '', description: '' }} label={t('next')} pending={create.isPending}
            error={create.isError ? errorText(create.error) : undefined} onSave={(values) => create.mutate(values)}>
            <Field label={t('policy')}>
              <select required className="input" value={policy} onChange={(e) => setPolicy(e.target.value)}>
                <option value="">{t('choosePolicy')}</option>
                {list.map((p) => <option key={p.id} value={p.policy_number}>{p.product_name} · {p.policy_number}</option>)}
              </select>
            </Field>
          </DetailsForm>
        ) : <p>{t('noClaimable')} <Link to="/policies" className="underline">{t('products')}</Link></p>}
      </Query>
    </div>
  );
}
