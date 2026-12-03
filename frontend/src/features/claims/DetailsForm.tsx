import { Mic } from 'lucide-react';
import { type FormEvent, type ReactNode, useState } from 'react';
import { useApp } from '../../app/AppProvider';
import { today } from '@shared/format';
import { Alert, Field } from '../../ui';
import { useVoiceInput } from '../chat/useVoiceInput';

export interface DetailValues { incident_date: string; amount: string; description: string }

/** The date, amount and story of a claim, for a new draft or an edit. */
export function DetailsForm({ initial, error, pending, label, onSave, children }: {
  initial: DetailValues; error?: string; pending: boolean; label: string; onSave: (values: DetailValues) => void; children?: ReactNode;
}) {
  const { t } = useApp();
  const [values, setValues] = useState(initial);
  const voice = useVoiceInput((text) => setValues((old) => ({ ...old, description: `${old.description} ${text}`.trim() })));
  const set = (change: Partial<DetailValues>) => setValues({ ...values, ...change });
  const onSubmit = (event: FormEvent) => { event.preventDefault(); onSave(values); };
  return (
    <form onSubmit={onSubmit} className="card space-y-4">
      {children}
      <Field label={t('incidentDate')}><input type="date" max={today()} required className="input" value={values.incident_date} onChange={(e) => set({ incident_date: e.target.value })} /></Field>
      <Field label={t('claimAmount')}><input type="number" inputMode="decimal" min="1" step="0.01" required className="input" value={values.amount} onChange={(e) => set({ amount: e.target.value })} /></Field>
      <div className="space-y-2">
        <Field label={t('whatHappened')}><textarea rows={4} minLength={10} maxLength={4000} required className="input" value={values.description} onChange={(e) => set({ description: e.target.value })} /></Field>
        <button type="button" className="btn btn-small" onClick={voice.toggle} disabled={voice.phase === 'processing'} aria-pressed={voice.phase === 'listening'}>
          <Mic size={18} aria-hidden /> {voice.phase === 'listening' ? t('listening') : voice.phase === 'processing' ? t('transcribing') : t('speak')}
        </button>
        {voice.failed && <p role="alert" className="text-danger">{t('noVoice')}</p>}
      </div>
      {error && <Alert>{error}</Alert>}
      <button className="btn btn-primary" disabled={pending}>{label}</button>
    </form>
  );
}
