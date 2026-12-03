import type { ReactNode } from 'react';
import { useApp } from '../app/AppProvider';

export function Loading() {
  const { t } = useApp();
  return <p className="page text-muted" role="status">{t('loading')}</p>;
}

/** Shows loading, an error with a retry, or the content. */
export function Query<T>({ query, children }: {
  query: { data: T | undefined; error: unknown; refetch: () => unknown };
  children: (data: T) => ReactNode;
}) {
  const { t, errorText } = useApp();
  if (query.data !== undefined) return children(query.data);
  if (query.error) {
    return (
      <div className="page space-y-4" role="alert">
        <p>{errorText(query.error)}</p>
        <button className="btn" onClick={() => query.refetch()}>{t('retry')}</button>
      </div>
    );
  }
  return <Loading />;
}

export function Alert({ kind = 'error', children }: { kind?: 'error' | 'success' | 'info'; children: ReactNode }) {
  const style = { error: 'border-red-200 bg-red-50 text-red-900', success: 'border-green-200 bg-green-50 text-green-900', info: 'border-amber-200 bg-amber-50 text-amber-950' }[kind];
  return <div role={kind === 'error' ? 'alert' : 'status'} className={`rounded-2xl border px-4 py-3 ${style}`}>{children}</div>;
}
