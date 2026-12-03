export const rupees = (value: number | string) => `₹${Number(value).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

export const date = (value: string | null | undefined, language = 'en') =>
  value ? new Date(value).toLocaleDateString(`${language}-IN`, { day: 'numeric', month: 'short', year: 'numeric' }) : '';

/** Today in the visitor's own time zone, for date inputs. */
export const today = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
};

/** Only paths on this site are followed after login. */
export const safePath = (value: string | null, fallback: string) =>
  value?.startsWith('/') && !['/', '\\'].includes(value.charAt(1)) ? value : fallback;

/** Only web addresses become links. */
export const webUrl = (value: string) => (/^https?:\/\//i.test(value) ? value : undefined);
