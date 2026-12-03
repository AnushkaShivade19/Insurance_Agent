import { focusFor, photoFor } from './media';

/** The photo for a kind of insurance, cropped around its subject whatever the shape of the frame. */
export function Photo({ type, small, className = '', eager }: { type: string; small?: boolean; className?: string; eager?: boolean }) {
  return (
    <img src={photoFor(type, small)} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async"
      className={`object-cover ${className}`} style={{ objectPosition: focusFor(type) }} />
  );
}
