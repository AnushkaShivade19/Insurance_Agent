import type { ReactNode } from 'react';

const ITEM = /^\s*(?:[-*•]|\d+[.)])\s+(.*)$/;

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/).map((part, i) =>
    part.length > 4 && part.startsWith('**') && part.endsWith('**') ? <strong key={i}>{part.slice(2, -2)}</strong> : part);
}

/** Paragraphs, lists and bold. Never parses HTML: React escapes everything. */
export function RichText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let items: string[] = [];
  let ordered = false;
  const flush = () => {
    if (!items.length) return;
    const List = ordered ? 'ol' : 'ul';
    blocks.push(
      <List key={blocks.length} className={`pl-5 ${ordered ? 'list-decimal' : 'list-disc'}`}>
        {items.map((item, i) => <li key={i}>{inline(item)}</li>)}
      </List>);
    items = [];
  };
  for (const line of text.split('\n')) {
    const item = line.match(ITEM)?.[1];
    if (item !== undefined) {
      if (!items.length) ordered = /^\s*\d/.test(line);
      items.push(item);
    } else {
      flush();
      if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ''))}</p>);
    }
  }
  flush();
  return <div className="space-y-2">{blocks}</div>;
}
