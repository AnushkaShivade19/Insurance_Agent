import type { ReactNode } from 'react';

/** The top of every page: a small label, the title and one line on what the page is for. */
export function PageHeader({ eyebrow, title, intro, children }: { eyebrow?: string; title: ReactNode; intro?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl space-y-2">
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1 className="text-3xl sm:text-4xl">{title}</h1>
        {intro && <p className="text-muted sm:text-lg">{intro}</p>}
      </div>
      {children}
    </header>
  );
}
