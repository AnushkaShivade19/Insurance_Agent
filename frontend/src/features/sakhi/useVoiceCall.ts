import { useCallback, useEffect, useRef, useState } from 'react';
import type { FinalEvent } from '@shared/types';
import { speak, stopSpeaking, transcribeAuto, unlockAudio } from '../../lib/speech';
import { askSakhi } from '../chat/stream';

export type CallStatus = 'idle' | 'greeting' | 'listening' | 'hearing' | 'thinking' | 'speaking' | 'paused';

const QUIET_MS = 1300;     // this long quiet after speech ends a turn
const NOBODY_MS = 8000;    // nothing said for this long: pause
const LONGEST_MS = 28_000; // the speech services take up to 30 seconds
const MISSES = 2;          // turns in a row with no words before pausing

interface Options {
  language: string;
  greeting: string;
  speechCode: (code?: string) => string;
  supported: (code: string) => boolean;
  onYou: (text: string) => void;
  onSakhi: (answer: FinalEvent | { text: string; language: string; cards?: undefined; sources?: undefined }) => void;
  onLanguage: (code: string) => void;
}

/**
 * A hands-free call with Sakhi. She greets, listens, notices the end of what you say from the loudness of the
 * microphone, works out your language from your voice, answers aloud and listens again.
 */
export function useVoiceCall(options: Options) {
  const [status, setStatus] = useState<CallStatus>('idle');
  const [level, setLevel] = useState(0);
  const latest = useRef(options);
  useEffect(() => { latest.current = options; });
  const live = useRef(false);
  const lang = useRef(options.language);
  const mic = useRef<{ stream: MediaStream; context: AudioContext; analyser: AnalyserNode } | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const frame = useRef(0);
  const misses = useRef(0);

  const release = useCallback(() => {
    cancelAnimationFrame(frame.current);
    if (recorder.current?.state === 'recording') { recorder.current.onstop = null; recorder.current.stop(); }
    recorder.current = null;
    mic.current?.stream.getTracks().forEach((track) => track.stop());
    void mic.current?.context.close().catch(() => {});
    mic.current = null;
    setLevel(0);
  }, []);

  const pause = useCallback(() => {
    cancelAnimationFrame(frame.current);
    if (recorder.current?.state === 'recording') { recorder.current.onstop = null; recorder.current.stop(); }
    stopSpeaking();
    setLevel(0);
    setStatus('paused');
  }, []);

  const listen = useCallback(async () => {
    if (!live.current) return;
    try {
      if (!mic.current) {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
        const context = new AudioContext();
        const analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        context.createMediaStreamSource(stream).connect(analyser);
        mic.current = { stream, context, analyser };
      }
    } catch {
      setStatus('paused');  // no microphone, or permission refused
      return;
    }
    const { stream, analyser } = mic.current;
    const chunks: Blob[] = [];
    const rec = new MediaRecorder(stream);
    recorder.current = rec;
    rec.ondataavailable = (event) => chunks.push(event.data);
    rec.onstop = () => void finish(new Blob(chunks, { type: rec.mimeType }));
    rec.start();
    setStatus('listening');

    // Loudness decides when the turn ends. The first moments set the room's own noise level.
    const samples = new Float32Array(analyser.fftSize);
    const started = performance.now();
    let floor = 0.01, heard = false, lastLoud = started;
    const tick = () => {
      analyser.getFloatTimeDomainData(samples);
      const rms = Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length);
      const now = performance.now();
      if (now - started < 300) floor = Math.max(floor, rms);
      const loud = rms > Math.max(0.02, floor * 2.5);
      if (loud) { heard = true; lastLoud = now; }
      setLevel(Math.min(1, rms * 7));
      const done = (heard && now - lastLoud > QUIET_MS) || now - started > LONGEST_MS;
      if (!heard && now - started > NOBODY_MS) { pause(); return; }
      if (done) { if (rec.state === 'recording') rec.stop(); return; }
      frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- finish is declared below and only read at stop time
  }, [pause]);

  const say = useCallback(async (text: string, code: string) => {
    if (!live.current) return;
    setStatus('speaking');
    await speak(text, code, latest.current.speechCode(code));
    if (live.current) void listen();
  }, [listen]);

  const finish = useCallback(async (recording: Blob) => {
    cancelAnimationFrame(frame.current);
    setLevel(0);
    if (!live.current) return;
    setStatus('hearing');
    try {
      const heard = await transcribeAuto(recording, lang.current);
      if (!live.current) return;
      if (!heard.text.trim()) {
        misses.current += 1;
        if (misses.current >= MISSES) setStatus('paused'); else void listen();
        return;
      }
      misses.current = 0;
      const code = latest.current.supported(heard.language) ? heard.language : lang.current;
      if (code !== lang.current) { lang.current = code; latest.current.onLanguage(code); }
      latest.current.onYou(heard.text);
      setStatus('thinking');
      const answer = await askSakhi(heard.text, code, () => {});
      if (!live.current) return;
      latest.current.onSakhi(answer);
      await say(answer.text, answer.language);
    } catch {
      if (live.current) setStatus('paused');
    }
  }, [listen, say]);

  /** Must run from a tap: it unlocks sound and the microphone. */
  const start = useCallback(() => {
    unlockAudio();
    live.current = true;
    misses.current = 0;
    lang.current = latest.current.language;
    setStatus('greeting');
    latest.current.onSakhi({ text: latest.current.greeting, language: latest.current.language });
    void say(latest.current.greeting, latest.current.language);
  }, [say]);

  const resume = useCallback(() => { misses.current = 0; stopSpeaking(); void listen(); }, [listen]);

  /** While listening: send now. While she speaks: interrupt her and listen. Paused: listen again. */
  const tap = useCallback(() => {
    if (status === 'listening') { if (recorder.current?.state === 'recording') recorder.current.stop(); return; }
    if (status === 'speaking' || status === 'greeting' || status === 'paused') resume();
  }, [resume, status]);

  const end = useCallback(() => {
    live.current = false;
    stopSpeaking();
    release();
    setStatus('idle');
  }, [release]);

  useEffect(() => () => { live.current = false; stopSpeaking(); release(); }, [release]);

  return { status, level, start, tap, pause, end };
}
