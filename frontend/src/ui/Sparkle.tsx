/** The four-pointed star from the logo, for small moments of delight. */
export function Sparkle({ className = '', style }: { className?: string; style?: React.CSSProperties }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={className} style={style}>
      <path fill="currentColor" d="M12 0c.6 5.6 2.9 9.6 12 12-9.1 2.4-11.4 6.4-12 12-.6-5.6-2.9-9.6-12-12C9.1 9.6 11.4 5.6 12 0Z" />
    </svg>
  );
}
