/* Voice for the whole app. The server (Sarvam or Bhashini) first, then the phone's own voice. */
import { send } from '../api/client';

const MAX_SECONDS = 28; // the speech API accepts up to 30 seconds
const SAMPLE_RATE = 16000;

export interface Listener { stop: () => void }
export interface ListenOptions {
  server: boolean;
  language: string;
  speechCode: string;
  onProcessing: () => void;
  onText: (text: string) => void;
  onError: (error?: unknown) => void;
  onEnd: () => void;
}

/* ------------------------------------------------------------- recording */
export function encodeWav(samples: Float32Array, rate = SAMPLE_RATE): Blob {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (offset: number, value: string) => [...value].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)));
  text(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); text(8, 'WAVEfmt ');
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, 'data'); view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * 0x7fff, true));
  return new Blob([view.buffer as ArrayBuffer], { type: 'audio/wav' });
}

/** Every provider accepts 16 kHz mono WAV, whatever format the phone recorded. */
async function toWav(recording: Blob): Promise<Blob> {
  const context = new AudioContext();
  try {
    const decoded = await context.decodeAudioData(await recording.arrayBuffer());
    const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * SAMPLE_RATE)), SAMPLE_RATE);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    return encodeWav((await offline.startRendering()).getChannelData(0));
  } finally {
    void context.close();
  }
}

async function listenOnServer(options: ListenOptions): Promise<Listener> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const recorder = new MediaRecorder(stream);
  const parts: Blob[] = [];
  const stop = () => { if (recorder.state !== 'inactive') recorder.stop(); };
  const timer = setTimeout(stop, MAX_SECONDS * 1000);
  recorder.ondataavailable = (event) => parts.push(event.data);
  recorder.onstop = async () => {
    clearTimeout(timer);
    stream.getTracks().forEach((track) => track.stop());
    options.onProcessing();
    try {
      const form = new FormData();
      form.append('audio', await toWav(new Blob(parts, { type: recorder.mimeType })), 'speech.wav');
      form.append('language', options.language);
      const result = (await (await send('/api/speech/transcribe/', { method: 'POST', body: form })).json()) as { text: string };
      options.onText(result.text);
    } catch (error) {
      options.onError(error);
    } finally {
      options.onEnd();
    }
  };
  recorder.start();
  return { stop };
}

interface Recognition {
  lang: string;
  onresult: (event: { results: { 0: { 0: { transcript: string } } } }) => void;
  onerror: () => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
}

function listenInBrowser(options: ListenOptions): Listener {
  const w = window as unknown as Record<string, (new () => Recognition) | undefined>;
  const Engine = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  if (!Engine) throw new Error('unsupported');
  const recognition = new Engine();
  recognition.lang = options.speechCode;
  recognition.onresult = (event) => options.onText(event.results[0][0].transcript);
  recognition.onerror = () => options.onError();
  recognition.onend = options.onEnd;
  recognition.start();
  return { stop: () => recognition.stop() };
}

export async function listen(options: ListenOptions): Promise<Listener> {
  const canRecord = 'MediaRecorder' in window && !!navigator.mediaDevices;
  return options.server && canRecord ? listenOnServer(options) : listenInBrowser(options);
}

/** Sends a recording to the server, which works out the language from the voice. `hint` is the language spoken last. */
export async function transcribeAuto(recording: Blob, hint: string): Promise<{ text: string; language: string }> {
  const form = new FormData();
  form.append('audio', await toWav(recording), 'speech.wav');
  form.append('language', 'auto');
  form.append('hint', hint);
  return (await (await send('/api/speech/transcribe/', { method: 'POST', body: form })).json()) as { text: string; language: string };
}

/* -------------------------------------------------------------- speaking */
// One player for the whole visit. Phones only let a page play sound it started from a tap, so the first tap
// unlocks this player and every later answer plays through it, even when it arrives seconds afterwards.
let audio: HTMLAudioElement | null = null;
let turn = 0; // a newer request silences an older one that is still loading
let finished: ((heard: boolean) => void) | null = null;

function player() {
  audio ??= new Audio();
  return audio;
}

/** Call from a tap before anything plays by itself later, such as Sakhi's call. */
export function unlockAudio() {
  const element = player();
  element.src = URL.createObjectURL(encodeWav(new Float32Array(SAMPLE_RATE / 10)));  // a tenth of a second of silence
  element.play().catch(() => {});
}

export function stopSpeaking() {
  turn += 1;
  audio?.pause();
  window.speechSynthesis?.cancel();
  finished?.(false);
  finished = null;
}

/** Plays what the server sends. Resolves true when it was heard to the end, false when stopped or refused. */
async function play(fetchAudio: () => Promise<Response>): Promise<boolean> {
  stopSpeaking();
  const mine = turn;
  const response = await fetchAudio();
  const url = URL.createObjectURL(await response.blob());
  if (mine !== turn) { URL.revokeObjectURL(url); return false; }
  const element = player();
  return new Promise<boolean>((resolve) => {
    finished = resolve;
    element.onended = () => { URL.revokeObjectURL(url); finished = null; resolve(true); };
    element.src = url;
    element.play().catch(() => { finished = null; resolve(false); });
  });
}

/** A policy's summary, read by Bhashini in the language asked for. */
export const listenToPolicy = (policyId: string, language: string) =>
  play(() => send(`/api/real-policies/${policyId}/audio/?lang=${language}`)).catch(() => false);

function speakInBrowser(text: string, speechCode: string, onEnd: () => void) {
  const voice = window.speechSynthesis?.getVoices().find((v) => v.lang.replace('_', '-') === speechCode);
  if (!voice) return onEnd(); // silence is better than the wrong accent
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = voice;
  utterance.lang = speechCode;
  utterance.onend = utterance.onerror = onEnd;
  window.speechSynthesis.speak(utterance);
}

/** Reads a reply aloud with the server's voice, or the phone's own one if the server has none. */
export async function speak(text: string, language: string, speechCode: string, onEnd: () => void = () => {}) {
  const mine = turn + 1;
  try {
    const heard = await play(() => send('/api/speech/synthesize/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language }),
    }));
    onEnd();
    return heard;
  } catch {
    if (mine !== turn) { onEnd(); return false; }
    return new Promise<boolean>((resolve) => speakInBrowser(text, speechCode, () => { onEnd(); resolve(true); }));
  }
}
