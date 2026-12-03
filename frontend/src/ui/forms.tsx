import { cloneElement, type ReactElement, useId, useState } from 'react';
import { useApp } from '../app/AppProvider';

type Control = ReactElement<{ id?: string; 'aria-invalid'?: boolean; 'aria-describedby'?: string }>;

/** Label, control and error, linked for screen readers. */
export function Field({ label, error, children }: { label: string; error?: string; children: Control }) {
  const id = useId();
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      {cloneElement(children, { id, 'aria-invalid': !!error, 'aria-describedby': error ? `${id}-error` : undefined })}
      {error && <p id={`${id}-error`} className="mt-1 text-danger">{error}</p>}
    </div>
  );
}

/** A button that asks once more before doing something that cannot be undone. */
export function ConfirmButton({ label, question, yes, onConfirm, disabled }: {
  label: string; question: string; yes: string; onConfirm: () => void; disabled?: boolean;
}) {
  const { t } = useApp();
  const [asking, setAsking] = useState(false);
  if (!asking) return <button type="button" className="btn btn-primary" onClick={() => setAsking(true)}>{label}</button>;
  return (
    <div className="space-y-3">
      <p>{question}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-primary" disabled={disabled} onClick={onConfirm}>{yes}</button>
        <button type="button" className="btn" onClick={() => setAsking(false)}>{t('notYet')}</button>
      </div>
    </div>
  );
}
