import { ChevronDown, Mic, MessageSquareText, Pause, PhoneOff } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { ChatCard, FinalEvent } from '@shared/types';
import { useApp } from '../../app/AppProvider';
import { SAKHI } from '../../ui';
import { Card } from '../chat/Cards';
import { RichText } from '../chat/RichText';
import { type CallStatus, useVoiceCall } from './useVoiceCall';

interface Turn { key: number; who: 'you' | 'sakhi'; text: string; cards?: ChatCard[]; sources?: FinalEvent['sources'] }
let turnKey = 0;
const BARS = 28;

/** A call with Sakhi: full screen, hands-free, written down as it goes, with every link and card. */
export function CallScreen({ onClose }: { onClose: () => void }) {
  const { config, language, setLanguage, speechCode, t } = useApp();
  const [turns, setTurns] = useState<Turn[]>([]);
  const log = useRef<HTMLDivElement>(null);
  const add = (turn: Omit<Turn, 'key'>) => setTurns((old) => [...old, { key: (turnKey += 1), ...turn }]);
  const call = useVoiceCall({
    language,
    greeting: t('sakhiIntro'),
    speechCode,
    supported: (code) => config.languages.some((l) => l.code === code),
    onYou: (text) => add({ who: 'you', text }),
    onSakhi: (answer) => add({ who: 'sakhi', text: answer.text, cards: answer.cards, sources: answer.sources }),
    onLanguage: setLanguage,
  });
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    call.start();  // opened by a tap, so sound and the microphone are allowed
  }, [call]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: 'smooth' }); }, [turns, call.status]);

  const close = () => { call.end(); onClose(); };
  const label: Record<CallStatus, string> = {
    idle: '', greeting: t('speaking'), listening: t('hearing'), hearing: t('understanding'), thinking: t('thinking'), speaking: t('speaking'), paused: t('paused'),
  };
  const native = config.languages.find((l) => l.code === language)?.native ?? language;
  const busy = call.status === 'hearing' || call.status === 'thinking';

  return (
    <div role="dialog" aria-modal aria-label={t('talkToSakhi')} className="fixed inset-0 z-50 flex flex-col overflow-hidden bg-deep text-white">
      <img src={SAKHI.face} alt="" className="absolute inset-0 size-full scale-125 object-cover opacity-30 blur-3xl" />
      <div className="absolute inset-0 bg-gradient-to-b from-deep/40 via-deep/80 to-deep" />

      <div className="relative mx-auto flex w-full max-w-xl flex-1 flex-col pt-[env(safe-area-inset-top)]">
        <header className="flex items-center justify-between px-4 py-3">
          <button type="button" onClick={close} aria-label={t('endCall')} className="grid size-10 place-items-center rounded-full bg-white/10"><ChevronDown /></button>
          <span className="rounded-full bg-white/10 px-3 py-1.5 text-sm font-semibold">{native}</span>
        </header>

        <button type="button" onClick={call.tap} aria-label={label[call.status]} className="relative mx-auto mt-1 grid size-44 cursor-pointer place-items-center">
          <Aura status={call.status} level={call.level} />
          <img src={SAKHI.face} alt={t('sakhiName')} className="relative size-28 rounded-full border-4 border-deep object-cover" />
          {call.status === 'paused' && <span className="absolute grid size-28 place-items-center rounded-full bg-black/45"><Mic size={36} /></span>}
        </button>
        <div className="text-center">
          <p className="text-2xl font-bold">{t('sakhiName')}</p>
          <p className={`text-white/70 ${busy ? 'animate-pulse' : ''}`}>{label[call.status]}{busy ? '…' : ''}</p>
        </div>

        <div ref={log} className="mt-3 flex-1 space-y-3 overflow-y-auto px-4 pb-3">
          {turns.map((turn) => turn.who === 'you' ? (
            <p key={turn.key} className="rise ml-auto max-w-[85%] rounded-3xl rounded-br-lg bg-teal px-4 py-2.5 text-white">{turn.text}</p>
          ) : (
            <div key={turn.key} className="rise space-y-2">
              <div className="flex items-start gap-2">
                <img src={SAKHI.face} alt="" className="size-8 shrink-0 rounded-full" />
                <div className="max-w-[90%] rounded-3xl rounded-tl-lg bg-white px-4 py-2.5 text-[#1f1e1d] [overflow-wrap:anywhere]"><RichText text={turn.text} /></div>
              </div>
              {turn.cards?.map((card) => <div key={card.type} className="pl-10 text-text"><Card card={card} onSubmitted={() => {}} /></div>)}
              {!!turn.sources?.length && (
                <div className="flex flex-wrap gap-2 pl-10">
                  {turn.sources.map((s) => <a key={s.url} href={s.url} className="rounded-full bg-white/12 px-3 py-1 text-sm font-semibold text-saffron-light">{s.title}</a>)}
                </div>
              )}
            </div>
          ))}
        </div>

        <Wave level={call.level} speaking={call.status === 'speaking' || call.status === 'greeting'} />
        <footer className="flex items-center justify-evenly px-6 pt-2 pb-[calc(1.25rem+env(safe-area-inset-bottom))]">
          <Control label={t('type')} onClick={close}><MessageSquareText /></Control>
          <Control label={call.status === 'paused' ? t('paused') : t('pause')} big onClick={() => (call.status === 'paused' ? call.tap() : call.pause())}>
            {call.status === 'paused' ? <Mic size={30} /> : <Pause size={30} />}
          </Control>
          <Control label={t('endCall')} danger onClick={close}><PhoneOff /></Control>
        </footer>
      </div>
    </div>
  );
}

/** Light around her face: it swells with your voice, breathes while she speaks, turns while she thinks. */
function Aura({ status, level }: { status: CallStatus; level: number }) {
  const speaking = status === 'speaking' || status === 'greeting';
  const thinking = status === 'hearing' || status === 'thinking';
  const swell = 1 + level * 0.35;
  return (
    <span aria-hidden className={`absolute inset-0 grid place-items-center ${status === 'paused' ? 'opacity-35' : ''}`}>
      <span className="absolute size-40 rounded-full bg-[var(--orb-b)] transition-transform duration-150" style={{ transform: `scale(${swell})`, opacity: 0.18 + level * 0.3 }} />
      <span className="absolute size-36 rounded-full bg-[#fa7501] transition-transform duration-150" style={{ transform: `scale(${0.95 + level * 0.25})`, opacity: 0.12 + level * 0.3 }} />
      <span className={`absolute size-32 rounded-full ${thinking ? 'spin-fast' : 'spin-slow'} ${speaking ? 'breathe' : ''}`}
        style={{ background: 'conic-gradient(#fa7501, var(--orb-a), var(--orb-b), #ffb26b, #fa7501)' }} />
    </span>
  );
}

function Wave({ level, speaking }: { level: number; speaking: boolean }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!speaking) return;
    const id = setInterval(() => setTick((n) => n + 1), 140);
    return () => clearInterval(id);
  }, [speaking]);
  return (
    <div aria-hidden className="flex h-10 items-center justify-center gap-1">
      {Array.from({ length: BARS }, (_, i) => {
        const shape = Math.sin((i / (BARS - 1)) * Math.PI);
        const wobble = speaking ? 0.35 + 0.35 * Math.abs(Math.sin(tick * 0.7 + i * 0.9)) : level * (0.6 + 0.4 * Math.abs(Math.sin(i * 1.7 + level * 9)));
        return <span key={i} className="w-1 rounded-full bg-white/85 transition-[height] duration-150" style={{ height: 4 + 32 * shape * wobble }} />;
      })}
    </div>
  );
}

function Control({ label, big, danger, onClick, children }: { label: string; big?: boolean; danger?: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-label={label} className="flex cursor-pointer flex-col items-center gap-1.5">
      <span className={`grid place-items-center rounded-full transition active:scale-90 ${big ? 'size-18 bg-white text-[#002f2c]' : 'size-14'} ${danger ? 'bg-[#ef4444]' : big ? '' : 'bg-white/14'}`}>{children}</span>
      <span className="text-xs text-white/70">{label}</span>
    </button>
  );
}
