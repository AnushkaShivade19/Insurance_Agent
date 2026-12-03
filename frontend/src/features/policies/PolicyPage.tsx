import { ArrowLeft, CircleCheck, CircleUser, CircleX, ExternalLink, Mic, Play, Square } from 'lucide-react';
import { type ReactNode, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import type { MessageKey } from '@shared/messages';
import { useRealPolicy } from '../../api/queries';
import { useApp } from '../../app/AppProvider';
import { listenToPolicy, stopSpeaking } from '../../lib/speech';
import { Query, Photo } from '../../ui';

/** One real policy: hear it in any language, read the short version, open the original papers. */
export default function PolicyPage() {
  const { id = '' } = useParams();
  const { config, language, t } = useApp();
  const navigate = useNavigate();
  const [voice, setVoice] = useState(language);
  const [playing, setPlaying] = useState(false);
  const policy = useRealPolicy(id, language);
  useEffect(() => stopSpeaking, []);
  const voices = config.languages.filter((l) => l.speaks !== false);

  async function play(code: string) {
    if (playing && code === voice) { stopSpeaking(); setPlaying(false); return; }
    setVoice(code);
    setPlaying(true);
    await listenToPolicy(id, code);
    setPlaying(false);
  }

  return (
    <Query query={policy}>
      {(p) => (
        <div className="pb-28">
          <div className="relative h-64 overflow-hidden rounded-b-[2rem]">
            <Photo type={p.product_type} eager className="settle absolute inset-0 size-full" />
            <span className="absolute inset-0 bg-gradient-to-b from-black/30 via-transparent to-black/85" />
            <button type="button" onClick={() => navigate(-1)} aria-label={t('cancel')} className="absolute top-3 left-3 grid size-10 place-items-center rounded-full bg-black/30 text-white backdrop-blur"><ArrowLeft size={20} /></button>
            <div className="absolute inset-x-5 bottom-10">
              <p className="text-sm font-semibold text-saffron-light">{p.insurer}</p>
              <h1 className="text-white">{p.name}</h1>
              {p.name_en && p.name_en !== p.name && <p className="text-sm text-white/70">{p.name_en} · {p.insurer_en}</p>}
            </div>
          </div>

          <div className="relative -mt-6 space-y-4 px-4">
            <section className="card rise space-y-3">
              <div className="flex items-center gap-4">
                <button type="button" onClick={() => void play(voice)} aria-label={playing ? t('stopListening') : t('listen')}
                  className="relative grid size-16 shrink-0 cursor-pointer place-items-center rounded-full bg-ink text-on-ink active:scale-95">
                  {playing && <span className="pulse-ring absolute inset-0 rounded-full bg-ink" />}
                  {playing ? <Square size={22} className="relative" /> : <Play size={26} className="relative ml-1" />}
                </button>
                <div>
                  <p className="text-lg font-bold">{playing ? t('speaking') : t('listen')}</p>
                  <p className="text-sm text-muted">{config.languages.find((l) => l.code === voice)?.native}</p>
                </div>
              </div>
              <div className="scroll-row">
                {voices.map((l) => <button key={l.code} type="button" className="chip" aria-pressed={l.code === voice} onClick={() => void play(l.code)}>{l.native}</button>)}
              </div>
            </section>

            {p.text && (
              <section className="card rise space-y-4">
                <p className="text-[1.05rem] leading-relaxed">{p.text.summary}</p>
                <Points title={t('paysFor')} items={p.text.covers} icon={<CircleCheck size={18} className="text-ink" />} />
                <Points title={t('notCovered')} items={p.text.not_covered} icon={<CircleX size={18} className="text-danger" />} />
                {p.text.who && <Points title={t('whoCanBuy')} items={[p.text.who]} icon={<CircleUser size={18} className="text-gold-ink" />} />}
                <p className="text-xs text-muted">{t('summaryNote')}</p>
              </section>
            )}

            <section className="space-y-2">
              <h2>{t('originalDocs')}</h2>
              {p.documents.map((d) => (
                <a key={d.slug} href={d.url} target="_blank" rel="noopener noreferrer" className="card card-link flex items-center gap-3">
                  <span className="grid h-12 w-10 shrink-0 place-items-center rounded-lg bg-danger-soft text-xs font-bold text-danger">PDF</span>
                  <span className="min-w-0 flex-1">
                    <span className={`tag ${d.kind === 'brochure' ? 'bg-gold-soft text-gold-ink' : ''}`}>{t(`kind_${d.kind}` as MessageKey)}</span>
                    <span className="block truncate font-semibold">{d.title}</span>
                    <span className="text-xs text-muted">{d.pages} {t('pages')}</span>
                  </span>
                  <ExternalLink size={18} className="text-muted" aria-hidden />
                </a>
              ))}
            </section>
            <Link to={`/sakhi?ask=${encodeURIComponent(`${t('askAbout')}: ${p.name_en ?? p.name}, ${p.insurer_en ?? p.insurer}`)}`} className="btn btn-primary w-full">
              <Mic size={18} aria-hidden /> {t('talkToSakhi')}
            </Link>
          </div>
        </div>
      )}
    </Query>
  );
}

function Points({ title, items, icon }: { title: string; items: string[]; icon: ReactNode }) {
  if (!items.length) return null;
  return (
    <div className="space-y-1.5">
      <h3>{title}</h3>
      <ul className="space-y-1.5">{items.map((item) => <li key={item} className="flex gap-2"><span className="mt-0.5 shrink-0">{icon}</span>{item}</li>)}</ul>
    </div>
  );
}
