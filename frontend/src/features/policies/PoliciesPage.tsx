import { Search, Square, Volume2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useRealPolicies } from '../../api/queries';
import { typeKey } from '@shared/messages';
import { useApp } from '../../app/AppProvider';
import { listenToPolicy, stopSpeaking } from '../../lib/speech';
import { Query, Photo } from '../../ui';

/** Real policies of insurers and government schemes, one photo for each kind, one tap to hear any of them. */
export default function PoliciesPage() {
  const { config, language, t } = useApp();
  const [params, setParams] = useSearchParams();
  const type = params.get('type') ?? '';
  const [search, setSearch] = useState('');
  const [playing, setPlaying] = useState('');
  const policies = useRealPolicies(language);
  useEffect(() => stopSpeaking, []);
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);

  async function listen(id: string) {
    if (playing === id) { stopSpeaking(); setPlaying(''); return; }
    setPlaying(id);
    await listenToPolicy(id, language);
    setPlaying((now) => (now === id ? '' : now));
  }

  return (
    <div className="page">
      <h1>{t('products')}</h1>
      <label className="flex items-center gap-2 rounded-2xl border border-line bg-surface px-4">
        <Search size={18} className="text-muted" aria-hidden />
        <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t('searchDocuments')} aria-label={t('searchDocuments')}
          className="min-h-12 flex-1 bg-transparent outline-none placeholder:text-muted/70" />
      </label>
      <div className="scroll-row">
        <button type="button" className="chip" aria-pressed={!type} onClick={() => setParams({})}>{t('allPlans')}</button>
        {config.product_types.map((p) => (
          <button key={p.code} type="button" className="chip" aria-pressed={type === p.code} onClick={() => setParams(type === p.code ? {} : { type: p.code })}>
            {t(typeKey(p.code))}
          </button>
        ))}
      </div>

      <Query query={policies}>
        {(all) => {
          const shown = all.filter((p) => (!type || p.product_type === type) && words.every((w) => `${p.name} ${p.insurer} ${p.name_en ?? ''} ${p.insurer_en ?? ''}`.toLowerCase().includes(w)));
          const groups = config.product_types.map((kind) => ({ kind, items: shown.filter((p) => p.product_type === kind.code) })).filter((g) => g.items.length);
          if (!groups.length) return <p className="py-10 text-center text-muted">{t('noProducts')}</p>;
          return (
            <div className="space-y-5">
              {groups.map(({ kind, items }) => (
                <section key={kind.code} className="rise overflow-hidden rounded-2xl border border-line bg-surface">
                  <div className="relative h-28">
                    <Photo type={kind.code} className="absolute inset-0 size-full" />
                    <span className="absolute inset-0 bg-gradient-to-b from-transparent to-black/70" />
                    <span className="absolute inset-x-4 bottom-3 flex items-end justify-between">
                      <h2 className="text-white">{t(typeKey(kind.code))}</h2>
                      <span className="rounded-full bg-white/90 px-2.5 py-0.5 text-xs font-bold text-[#0f2624]">{items.length}</span>
                    </span>
                  </div>
                  <ul>
                    {items.map((p) => {
                      const on = playing === p.id;
                      return (
                        <li key={p.id} className={`flex items-center gap-3 border-t border-line px-4 py-3 first:border-t-0 ${on ? 'bg-ink-soft' : ''}`}>
                          <Link to={`/policies/${p.id}`} className="min-w-0 flex-1">
                            <p className="font-semibold leading-snug">{p.name}</p>
                            <p className="flex items-center gap-2 text-sm text-muted">
                              <span className="truncate">{p.insurer}</span>
                              {p.kinds.includes('brochure') && <span className="tag bg-gold-soft text-gold-ink">{t('kind_brochure')}</span>}
                            </p>
                          </Link>
                          <button type="button" onClick={() => void listen(p.id)} aria-label={on ? t('stopListening') : t('listen')}
                            className={`grid size-10 shrink-0 cursor-pointer place-items-center rounded-full transition active:scale-90 ${on ? 'bg-ink text-on-ink' : 'bg-ink-soft text-ink'}`}>
                            {on ? <Square size={15} /> : <Volume2 size={18} />}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))}
            </div>
          );
        }}
      </Query>
    </div>
  );
}
