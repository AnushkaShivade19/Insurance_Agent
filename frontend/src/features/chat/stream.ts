import { send } from '../../api/client';
import { readLines } from '@shared/stream';
import type { FinalEvent } from '@shared/types';

/** One chat turn. Calls onStage while the agent works and returns the answer. */
export async function askSakhi(message: string, language: string, onStage: (stage: 'thinking' | 'searching' | 'checking' | 'translating') => void): Promise<FinalEvent> {
  const response = await send('/api/chat/messages/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, language }),
  });
  let final: FinalEvent | null = null;
  for await (const event of readLines(response.body!)) {
    if (event.type === 'status') onStage(event.stage);
    else final = event;
  }
  if (!final) throw new Error('The answer was cut off');
  return final;
}
