import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, CircleCheck, Mic, Play, Square } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import type { Product } from '@shared/types';
import { rupees } from '@shared/format';
import { api } from '../../api/client';
import { useProduct } from '../../api/queries';
import { typeKey } from '@shared/messages';
import { useApp } from '../../app/AppProvider';
import { Alert, ConfirmButton, Query, Photo } from '../../ui';

/** A plan this site sells: price and cover first, hear it, apply with one confirmation. */
export default function PlanPage() {
  const { id = '' } = useParams();
  const { language } = useApp();
  return <Query query={useProduct(id, language)}>{(product) => <View key={`${product.id}-${language}`} product={product} />}</Query>;
}

function View({ product }: { product: Product }) {
  const { user, language, t, errorText } = useApp();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const client = useQueryClient();
  const buy = useMutation({
    mutationFn: () => api.post(`/api/products/${product.id}/buy/`),
    onSuccess: () => { void client.invalidateQueries({ queryKey: ['dashboard'] }); navigate('/me'); },
  });
  return (
    <div className="pb-28">
      <div className="relative h-60 overflow-hidden rounded-b-[2rem]">
        <Photo type={product.product_type} eager className="settle absolute inset-0 size-full" />
        <span className="absolute inset-0 bg-gradient-to-b from-black/30 via-transparent to-black/85" />
        <button type="button" onClick={() => navigate(-1)} aria-label={t('cancel')} className="absolute top-3 left-3 grid size-10 place-items-center rounded-full bg-black/30 text-white backdrop-blur"><ArrowLeft size={20} /></button>
        <div className="absolute inset-x-5 bottom-10">
          <p className="text-sm font-semibold text-saffron-light">{t(typeKey(product.product_type))}</p>
          <h1 className="text-white">{product.name}</h1>
        </div>
      </div>
      <div className="relative -mt-6 space-y-4 px-4">
        <section className="card rise grid grid-cols-3 divide-x divide-line text-center">
          <Fact value={rupees(product.base_premium)} label={t('perYear')} strong />
          {product.coverage_amount > 0 && <Fact value={rupees(product.coverage_amount)} label={t('cover')} />}
          <Fact value={`${product.min_entry_age}–${product.max_entry_age}`} label={t('age')} />
        </section>
        <section className="card space-y-3">
          <p className="leading-relaxed">{product.description}</p>
          <Listen src={`/api/products/${product.id}/audio/?lang=${language}`} />
          {product.features.length > 0 && (
            <ul className="space-y-1.5 border-t border-line pt-3">
              {product.features.map((f) => <li key={f} className="flex gap-2"><CircleCheck size={18} className="mt-0.5 shrink-0 text-ink" aria-hidden />{f}</li>)}
            </ul>
          )}
        </section>
        {user
          ? <ConfirmButton label={t('buy')} question={t('buyConfirm')} yes={t('buyYes')} disabled={buy.isPending} onConfirm={() => buy.mutate()} />
          : <Link to={`/me?next=${encodeURIComponent(pathname)}`} className="btn btn-primary w-full">{t('loginFirst')}</Link>}
        {buy.isError && <Alert>{errorText(buy.error)}</Alert>}
        <Link to={`/sakhi?ask=${encodeURIComponent(product.name)}`} className="btn w-full"><Mic size={18} aria-hidden /> {t('talkToSakhi')}</Link>
      </div>
    </div>
  );
}

const Fact = ({ value, label, strong }: { value: string; label: string; strong?: boolean }) => (
  <div className="px-1"><p className={`font-bold ${strong ? 'text-xl text-ink' : 'text-base'}`}>{value}</p><p className="text-xs text-muted">{label}</p></div>
);

function Listen({ src }: { src: string }) {
  const { t } = useApp();
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  useEffect(() => () => audio.current?.pause(), []);
  const toggle = () => {
    if (playing) { audio.current?.pause(); return; }
    audio.current = new Audio(src);
    audio.current.onended = audio.current.onpause = () => setPlaying(false);
    setPlaying(true);
    audio.current.play().catch(() => setPlaying(false));
  };
  return (
    <button type="button" className="btn btn-small" onClick={toggle}>
      {playing ? <Square size={15} aria-hidden /> : <Play size={16} aria-hidden />} {playing ? t('stopListening') : t('listen')}
    </button>
  );
}
