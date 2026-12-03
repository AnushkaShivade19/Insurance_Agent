import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Printer } from 'lucide-react';
import { useState } from 'react';
import { useParams } from 'react-router';
import { api } from '../../api/client';
import { useClaim } from '../../api/queries';
import type { ClaimDetail } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { ClaimChecklist } from '../claims/ClaimChecklist';
import { DetailsForm, type DetailValues } from '../claims/DetailsForm';
import { date, rupees } from '@shared/format';
import { Alert, Query, StatusTag } from '../../ui';

export default function ClaimPage() {
  const { id = '' } = useParams();
  const { language } = useApp();
  return <Query query={useClaim(id, language)}>{(detail) => <View key={id} id={id} detail={detail} />}</Query>;
}

function View({ id, detail }: { id: string; detail: ClaimDetail }) {
  const { language, t, errorText } = useApp();
  const client = useQueryClient();
  const { checklist } = detail;
  const [editing, setEditing] = useState(checklist.editable && checklist.missing_details.length > 0);
  const [submitted, setSubmitted] = useState(false);
  const store = (next: ClaimDetail) => client.setQueryData(['claim', id, language], next);
  const save = useMutation({
    mutationFn: (values: DetailValues) => api.patch<ClaimDetail>(`/api/claims/${id}/?lang=${language}`, values),
    onSuccess: (next) => { store(next); setEditing(false); void client.invalidateQueries({ queryKey: ['dashboard'] }); },
  });

  return (
    <div className="page">
      <div className="flex flex-wrap items-center gap-3">
        <h1>{t('claim')} #{checklist.claim_id}</h1>
        <StatusTag status={checklist.status} label={checklist.status_label} />
        <button type="button" className="btn btn-small ml-auto" onClick={() => window.print()}><Printer size={18} aria-hidden /> {t('print')}</button>
      </div>
      {submitted && <Alert kind="success">{t('submitted')} {checklist.claim_id}</Alert>}
      {checklist.admin_note && <Alert kind="info"><strong>{t('teamNote')}:</strong> {checklist.admin_note}</Alert>}

      {editing ? (
        <DetailsForm label={t('save')} pending={save.isPending} error={save.isError ? errorText(save.error) : undefined}
          initial={{ incident_date: checklist.incident_date, amount: checklist.amount, description: detail.description }}
          onSave={(values) => save.mutate(values)} />
      ) : (
        <section className="card space-y-3">
          <h2>{checklist.product}</h2>
          <p className="text-muted">{checklist.policy_number}</p>
          <p>{t('incidentDate')} <strong>{date(checklist.incident_date, language) || t('notGiven')}</strong></p>
          <p>{t('amount')}: <strong>{checklist.amount ? rupees(checklist.amount) : t('notGiven')}</strong></p>
          <p className="whitespace-pre-line">{detail.description}</p>
          {checklist.editable && <button type="button" className="btn btn-small" onClick={() => setEditing(true)}>{t('editDetails')}</button>}
        </section>
      )}

      <section className="card space-y-3">
        <h2>{t('documents')}</h2>
        {/* Re-mounted when the details change, so a newly complete claim shows its submit button. */}
        <ClaimChecklist key={checklist.missing_details.join()} embedded initial={checklist} onChange={store} onSubmitted={() => setSubmitted(true)} />
      </section>

      <section className="card space-y-3">
        <h2>{t('steps')}</h2>
        <ol className="list-decimal space-y-2 pl-5">{detail.steps.map((step) => <li key={step}>{step}</li>)}</ol>
      </section>
    </div>
  );
}
