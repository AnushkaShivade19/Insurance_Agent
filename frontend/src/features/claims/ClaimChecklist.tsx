import { useQueryClient } from '@tanstack/react-query';
import { CircleCheck, Circle } from 'lucide-react';
import { useId, useState } from 'react';
import { Link } from 'react-router';
import { api, ApiError } from '../../api/client';
import type { Checklist, ClaimDetail, ClaimDocument } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { shrinkImage } from '../../lib/image';
import type { MessageKey } from '@shared/messages';
import { Alert, ConfirmButton, StatusTag } from '../../ui';
import { Assessment } from './Assessment';

interface Props {
  initial: Checklist;
  /** Called with the server's answer after every change. */
  onChange?: (detail: ClaimDetail) => void;
  onSubmitted?: (claimId: number) => void;
  /** The claim page has its own heading and needs no link to itself. */
  embedded?: boolean;
}

/** Uploads and submission for one claim. Used in the chat and on the claim page. */
export function ClaimChecklist({ initial, onChange, onSubmitted, embedded }: Props) {
  const { language, t, errorText } = useApp();
  const client = useQueryClient();
  const [state, setState] = useState(initial);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  async function run(key: string, action: () => Promise<ClaimDetail>) {
    setBusy(key);
    setError('');
    try {
      const detail = await action();
      setState(detail.checklist);
      onChange?.(detail);
      void client.invalidateQueries({ queryKey: ['dashboard'] });
      return true;
    } catch (failure) {
      // A refused change still answers with the current state of the claim.
      const body = failure instanceof ApiError ? (failure.body as Partial<ClaimDetail> | null) : null;
      if (body?.checklist) setState(body.checklist);
      setError(errorText(failure));
      return false;
    } finally {
      setBusy('');
    }
  }

  const upload = (code: string, file: File) => run(code, async () => {
    const form = new FormData();
    form.append('code', code);
    form.append('file', await shrinkImage(file));
    return api.post<ClaimDetail>(state.urls.upload, form);
  });

  async function submit() {
    if (await run('submit', () => api.post<ClaimDetail>(state.urls.submit))) onSubmitted?.(state.claim_id);
  }

  return (
    <div className="space-y-4">
      {!embedded && (
        <div>
          <StatusTag status={state.status} label={state.status_label} />
          <h3 className="mt-1">{state.product}</h3>
          <p className="text-muted">#{state.claim_id} · {state.policy_number}</p>
        </div>
      )}
      {state.editable && state.missing_details.length > 0 && (
        <Alert kind="info">{t('stillNeeded')}: {state.missing_details.map((d) => t(`d_${d}` as MessageKey)).join(', ')}</Alert>
      )}
      <ul className="divide-y divide-line border-y border-line">
        {state.documents.map((doc) => (
          <DocumentRow key={doc.code} doc={doc} editable={state.editable} busy={busy === doc.code} disabled={!!busy}
            onUpload={(file) => upload(doc.code, file)}
            onRemove={(url) => run(doc.code, () => api.delete<ClaimDetail>(url))} />
        ))}
      </ul>
      {state.missing_details.length === 0 && (
        <Assessment key={String(state.ai_consent)} state={state} busy={busy === 'assess'} disabled={!!busy}
          onAssess={(consent) => run('assess', () => api.post<ClaimDetail>(`${state.urls.assess}?lang=${language}`, { consent }))} />
      )}
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        {state.ready && (
          <ConfirmButton label={t('submit')} question={t('submitAsk')} yes={t('submitYes')} disabled={!!busy} onConfirm={submit} />
        )}
        {!embedded && <Link to={state.urls.detail} className="btn">{t('openClaim')}</Link>}
      </div>
    </div>
  );
}

function DocumentRow({ doc, editable, busy, disabled, onUpload, onRemove }: {
  doc: ClaimDocument; editable: boolean; busy: boolean; disabled: boolean;
  onUpload: (file: File) => void; onRemove: (url: string) => void;
}) {
  const { t } = useApp();
  const id = useId();
  const done = doc.files.length > 0;
  return (
    <li className="flex flex-wrap items-start gap-x-3 gap-y-2 py-3">
      {done ? <CircleCheck className="mt-0.5 shrink-0 text-ink" aria-hidden /> : <Circle className={`mt-0.5 shrink-0 ${doc.mandatory ? 'text-coral' : 'text-muted'}`} aria-hidden />}
      <div className="min-w-0 flex-1 basis-40 [overflow-wrap:anywhere]">
        <strong>{doc.name}</strong>
        <p className="text-sm text-muted">{doc.mandatory ? t('required') : t('optional')} · {doc.help}</p>
        {doc.files.map((file) => (
          <p key={file.id} className="text-sm">
            <a href={file.url} target="_blank" rel="noopener" className="underline">{file.name}</a>
            {file.status === 'PROBLEM' && file.note && <span className="text-amber-900"> {file.note}</span>}
            {editable && (
              <button type="button" className="ml-2 cursor-pointer text-danger underline" disabled={disabled}
                aria-label={`${t('remove')} ${file.name}`} onClick={() => onRemove(file.url)}>{t('remove')}</button>
            )}
          </p>
        ))}
      </div>
      {editable && (
        <>
          <input id={id} type="file" className="peer sr-only" accept="image/jpeg,image/png,image/webp,application/pdf"
            aria-label={`${t('upload')} ${doc.name}`} disabled={disabled}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = ''; // lets the same file be chosen again after an error
              if (file) onUpload(file);
            }} />
          <label htmlFor={id} className="btn btn-small peer-focus-visible:outline-3 peer-focus-visible:outline-gold peer-disabled:opacity-55">
            {busy ? t('uploading') : done ? t('more') : t('upload')}
          </label>
        </>
      )}
    </li>
  );
}
