import { Link, useRouteError } from 'react-router';
import { useApp } from './AppProvider';

export function NotFound() {
  const { t } = useApp();
  return (
    <div className="page space-y-4 text-center">
      <h1>{t('notFound')}</h1>
      <Link to="/" className="btn">{t('home')}</Link>
    </div>
  );
}

/** Also reached when a new release removed a file this open tab still wants: reloading fixes that. */
export function RouteError() {
  const { t } = useApp();
  console.error(useRouteError());
  return (
    <div className="page space-y-4 text-center" role="alert">
      <h1>{t('failed')}</h1>
      <button className="btn btn-ink" onClick={() => location.reload()}>{t('retry')}</button>
    </div>
  );
}
