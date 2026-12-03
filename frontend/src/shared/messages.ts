/* Interface text. English, Hindi and Marathi are written by hand and travel with the apps.
   The other languages are machine translated by Bhashini (`manage.py translate_interface`)
   and fetched from /api/messages/<code>/ when chosen. Missing keys fall back to English.
   Have a native speaker check every language before launch. */
import en from './locales/en.json';
import hi from './locales/hi.json';
import mr from './locales/mr.json';

export type MessageKey = keyof typeof en;
export type Messages = Partial<Record<MessageKey, string>>;

export const MESSAGES: Record<string, Messages> = { en, hi, mr };

/** True when the app carries this language and need not fetch it. */
export const isBuiltIn = (language: string) => language in MESSAGES;

/** Keep text fetched from the server, so `translate` can use it. */
export function addMessages(language: string, messages: Messages) {
  MESSAGES[language] = messages;
}

/** The key for a kind of insurance or a claim status, so its name follows the chosen language. */
export const typeKey = (code: string) => `type_${code}` as MessageKey;
export const statusKey = (code: string) => `status_${code}` as MessageKey;

export const translate = (language: string, key: MessageKey): string => MESSAGES[language]?.[key] ?? en[key];
