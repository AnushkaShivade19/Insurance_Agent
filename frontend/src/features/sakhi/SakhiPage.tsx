import { Mic, Phone, RotateCcw, SendHorizontal, ThumbsDown, ThumbsUp, Volume2, VolumeX } from 'lucide-react';
import { type FormEvent, type KeyboardEvent, type ReactNode, useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router';
import { api } from '../../api/client';
import type { MessageKey } from '@shared/messages';
import type { ChatCard } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { speak, stopSpeaking } from '../../lib/speech';
import { readPreference, savePreference } from '../../lib/storage';
import { SAKHI } from '../../ui';
import { Card } from '../chat/Cards';
import { RichText } from '../chat/RichText';
import { askSakhi } from '../chat/stream';
import { CallScreen } from './CallScreen';

interface Entry { key: string; id?: number; role: 'user' | 'assistant'; text: string; cards?: ChatCard[]; sources?: { title: string; url: string }[]; suggestions?: string[] }
type Stage = Extract<MessageKey, 'thinking' | 'searching' | 'checking' | 'translating'>;
const TRY: MessageKey[] = ['voice1', 'voice2', 'voice3', 'voice4'];

let counter = 0;
const nextKey = () => `local-${(counter += 1)}`;

/** Sakhi: type to her, or tap the call button and just talk. */
export default function SakhiPage() {
  const { config, language, speechCode, t, errorText } = useApp();
  const [params, setParams] = useSearchParams();
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [stage, setStage] = useState<Stage | null>(null);
  const [draft, setDraft] = useState('');
  const [calling, setCalling] = useState(false);
  const [aloud, setAloud] = useState(() => readPreference('speak', 'on') === 'on');
  const log = useRef<HTMLDivElement>(null);
  const busy = useRef(false);

  const add = useCallback((entry: Omit<Entry, 'key'>) => setEntries((old) => [...(old ?? []), { key: nextKey(), ...entry }]), []);
  const load = useCallback(() => api.get<{ messages: { id: number; role: Entry['role']; text: string }[] }>('/api/chat/history/')
    .then(({ messages }) => setEntries(messages.map((m) => ({ key: String(m.id), id: m.id, role: m.role, text: m.text }))))
    .catch(() => setEntries([])), []);

  const ask = useCallback(async (raw: string) => {
    const text = raw.trim();
    if (!text || busy.current) return;
    busy.current = true;
    stopSpeaking();
    setDraft('');
    add({ role: 'user', text });
    setStage('thinking');
    try {
      const answer = await askSakhi(text, language, setStage);
      add({ role: 'assistant', id: answer.id, text: answer.text, cards: answer.cards, sources: answer.sources, suggestions: answer.suggestions });
      if (aloud) void speak(answer.text, answer.language, speechCode(answer.language));
    } catch (error) {
      add({ role: 'assistant', text: errorText(error) });
    } finally {
      busy.current = false;
      setStage(null);
    }
  }, [add, aloud, errorText, language, speechCode]);

  // Earlier messages, then a question or a call another page asked for (/sakhi?ask=... or ?call=1).
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const question = params.get('ask');
    const callNow = params.get('call') === '1';
    void load().then(() => {
      if (question || callNow) setParams({}, { replace: true });
      if (question) void ask(question);
      if (callNow) setCalling(true);
    });
  }, [ask, load, params, setParams]);
  useEffect(() => stopSpeaking, []);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: 'smooth' }); }, [entries, stage]);

  const reset = async () => { stopSpeaking(); await api.post('/api/chat/reset/').catch(() => {}); setEntries([]); };
  const toggleAloud = () => { if (aloud) stopSpeaking(); savePreference('speak', aloud ? 'off' : 'on'); setAloud(!aloud); };
  const onSubmit = (event: FormEvent) => { event.preventDefault(); void ask(draft); };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void ask(draft); }
  };
  const last = entries?.[entries.length - 1];

  return (
    <section aria-label={t('sakhiName')} className="mx-auto flex h-[calc(100dvh-4rem)] w-full max-w-xl flex-col">
      <header className="flex items-center gap-3 border-b border-line px-4 py-3">
        <span className="relative">
          <img src={SAKHI.face} alt="" className="size-11 rounded-full object-cover" />
          <span className="absolute -right-0.5 -bottom-0.5 size-3.5 rounded-full border-2 border-bg bg-[#22c55e]" />
        </span>
        <div className="mr-auto min-w-0">
          <p className="font-bold text-text">{t('sakhiName')}</p>
          <p className="truncate text-sm text-muted">{stage ? t(stage) : t('sakhiRole')}</p>
        </div>
        <button type="button" className="grid size-10 cursor-pointer place-items-center rounded-full bg-ink text-on-ink" aria-label={t('talkToSakhi')} onClick={() => setCalling(true)}><Phone size={18} /></button>
        <button type="button" className="icon-btn" aria-label={t('readAloud')} aria-pressed={aloud} onClick={toggleAloud}>{aloud ? <Volume2 size={18} /> : <VolumeX size={18} />}</button>
        <button type="button" className="icon-btn" aria-label={t('newChat')} onClick={reset}><RotateCcw size={18} /></button>
      </header>

      <div ref={log} role="log" aria-live="polite" className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-4">
        {entries?.length === 0 && !stage && <Welcome onCall={() => setCalling(true)} onPick={ask} />}
        {entries?.map((entry) => (
          <div key={entry.key} className="flex flex-col gap-3">
            <Bubble role={entry.role}>{entry.role === 'user' ? entry.text : <RichText text={entry.text} />}</Bubble>
            {entry.role === 'assistant' && entry.id && <Feedback id={entry.id} />}
            {entry.cards?.map((card) => (
              <div key={card.type} className="pl-10">
                <Card card={card} onSubmitted={(id) => add({ role: 'assistant', text: `${t('submitted')} ${id}` })} />
              </div>
            ))}
            {!!entry.sources?.length && (
              <div className="flex flex-wrap gap-2 pl-10">
                {entry.sources.map((s) => <a key={s.title} href={s.url} className="tag">{s.title}</a>)}
              </div>
            )}
          </div>
        ))}
        {!stage && !!entries?.length && !!last?.suggestions?.length && (
          <div className="flex flex-wrap gap-2 pl-10">
            {last.suggestions.map((text) => <button key={text} type="button" onClick={() => void ask(text)} className="chip">{text}</button>)}
          </div>
        )}
        {stage && (
          <Bubble role="assistant">
            <span className="flex items-center gap-2 text-muted" role="status">
              <span className="flex gap-1" aria-hidden>{[0, 1, 2].map((n) => <span key={n} className="typing-dot size-1.5 rounded-full bg-ink" style={{ animationDelay: `${n * 160}ms` }} />)}</span>
              {t(stage)}
            </span>
          </Bubble>
        )}
      </div>

      <form onSubmit={onSubmit} className="px-3 pt-1 pb-3">
        <div className="flex items-end gap-2 rounded-2xl bg-surface-alt p-1.5">
          <button type="button" onClick={() => setCalling(true)} aria-label={t('talkToSakhi')}
            className="grid size-11 shrink-0 cursor-pointer place-items-center rounded-full bg-ink text-on-ink"><Mic size={20} aria-hidden /></button>
          <textarea rows={1} value={draft} maxLength={config.max_message_chars} placeholder={t('placeholder')} aria-label={t('chat')}
            onChange={(event) => setDraft(event.target.value)} onKeyDown={onKeyDown}
            className="max-h-32 min-h-11 min-w-0 flex-1 resize-none self-center bg-transparent px-2 py-2.5 text-text outline-none field-sizing-content placeholder:text-muted/70" />
          <button type="submit" disabled={!!stage || !draft.trim()} aria-label={t('send')}
            className="grid size-11 shrink-0 cursor-pointer place-items-center rounded-full bg-ink text-on-ink transition disabled:opacity-30"><SendHorizontal size={20} aria-hidden /></button>
        </div>
      </form>
      {calling && <CallScreen onClose={() => { setCalling(false); void load(); }} />}
    </section>
  );
}

function Welcome({ onCall, onPick }: { onCall: () => void; onPick: (text: string) => void }) {
  const { t } = useApp();
  return (
    <div className="m-auto flex flex-col items-center gap-5 py-6 text-center">
      <button type="button" onClick={onCall} aria-label={t('talkToSakhi')} className="relative grid size-32 cursor-pointer place-items-center">
        <span className="pulse-ring absolute inset-0 rounded-full bg-gold/50" />
        <img src={SAKHI.face} alt="" className="relative size-32 rounded-full object-cover" />
      </button>
      <h1 className="text-2xl">{t('sakhiHello')}</h1>
      <button type="button" onClick={onCall} className="btn btn-primary"><Mic size={20} aria-hidden /> {t('talkToSakhi')}</button>
      <div className="flex flex-wrap justify-center gap-2">
        {TRY.map((key) => <button key={key} type="button" onClick={() => onPick(t(key))} className="chip">“{t(key)}”</button>)}
      </div>
    </div>
  );
}

/** Thumbs up or down: stored with the answer's trace, so weak answers can be found and fixed. */
function Feedback({ id }: { id: number }) {
  const { t } = useApp();
  const [given, setGiven] = useState<1 | -1 | null>(null);
  const rate = (rating: 1 | -1) => {
    setGiven(rating);
    void api.post('/api/chat/feedback/', { message: id, rating }).catch(() => setGiven(null));
  };
  return (
    <div className="-mt-1.5 flex items-center gap-1 pl-10 text-muted">
      {given ? <span className="text-xs">{t('thanksFeedback')}</span> : (
        <>
          <button type="button" aria-label={t('helpful')} onClick={() => rate(1)} className="grid size-8 cursor-pointer place-items-center rounded-full active:scale-90"><ThumbsUp size={15} /></button>
          <button type="button" aria-label={t('notHelpful')} onClick={() => rate(-1)} className="grid size-8 cursor-pointer place-items-center rounded-full active:scale-90"><ThumbsDown size={15} /></button>
        </>
      )}
    </div>
  );
}

function Bubble({ role, children }: { role: Entry['role']; children: ReactNode }) {
  if (role === 'user') {
    return <div className="rise ml-auto max-w-[85%] rounded-3xl rounded-br-lg bg-ink px-4 py-2.5 whitespace-pre-wrap text-on-ink [overflow-wrap:anywhere]">{children}</div>;
  }
  return (
    <div className="rise flex items-start gap-2">
      <img src={SAKHI.face} alt="" className="size-8 shrink-0 rounded-full object-cover" />
      <div className="max-w-[88%] rounded-3xl rounded-tl-lg bg-surface-alt px-4 py-2.5 [overflow-wrap:anywhere]">{children}</div>
    </div>
  );
}
