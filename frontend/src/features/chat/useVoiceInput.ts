import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../api/client';
import { useApp } from '../../app/AppProvider';
import { listen, type Listener, stopSpeaking } from '../../lib/speech';

type Phase = 'idle' | 'listening' | 'processing';

// If the server cannot transcribe, use the phone's own recognition for the rest of the visit.
let serverWorks = true;

/** Tap to start, tap to stop. Used by the chat and by the claim form. */
export function useVoiceInput(onText: (text: string) => void) {
  const { config, language, speechCode } = useApp();
  const [phase, setPhase] = useState<Phase>('idle');
  const [failed, setFailed] = useState(false);
  const recorder = useRef<Listener | null>(null);
  const latest = useRef(onText);
  useEffect(() => { latest.current = onText; });
  useEffect(() => () => recorder.current?.stop(), []);

  const toggle = useCallback(async () => {
    if (recorder.current) { recorder.current.stop(); return; }
    stopSpeaking();
    setFailed(false);
    try {
      recorder.current = await listen({
        server: config.server_speech && serverWorks,
        language,
        speechCode: speechCode(),
        onProcessing: () => setPhase('processing'),
        onText: (text) => { if (text.trim()) latest.current(text.trim()); else setFailed(true); },
        onError: (error) => {
          if (error instanceof ApiError && error.status === 503) serverWorks = false; // not for a lost network or a busy minute
          setFailed(true);
        },
        onEnd: () => { recorder.current = null; setPhase('idle'); },
      });
      setPhase('listening');
    } catch {
      recorder.current = null;
      setPhase('idle');
      setFailed(true);
    }
  }, [config.server_speech, language, speechCode]);

  return { phase, failed, toggle };
}
