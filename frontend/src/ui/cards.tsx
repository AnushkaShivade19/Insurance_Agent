import { HeartPulse, House, type LucideIcon, PawPrint, Shield, Tractor, Users, Wheat } from 'lucide-react';
import { statusKey } from '@shared/messages';
import type { ClaimStatus, ProductType } from '@shared/types';
import { useApp } from '../app/AppProvider';

const ICONS: Record<ProductType, LucideIcon> = {
  HEALTH: HeartPulse, LIFE: Users, VEHICLE: Tractor, CROP: Wheat, PROPERTY: House, LIVESTOCK: PawPrint,
};
/** Each kind of insurance keeps one colour everywhere, so it is recognised before it is read. */
const TINTS: Record<ProductType, string> = {
  HEALTH: 'bg-rose-50 text-rose-700', LIFE: 'bg-violet-50 text-violet-700', VEHICLE: 'bg-sky-50 text-sky-700',
  CROP: 'bg-lime-50 text-lime-700', PROPERTY: 'bg-amber-50 text-amber-700', LIVESTOCK: 'bg-orange-50 text-orange-700',
};
export function TypeIcon({ type, small = false }: { type: ProductType; small?: boolean }) {
  const Icon = ICONS[type] ?? Shield;
  return (
    <span className={`grid shrink-0 place-items-center ${small ? 'size-10 rounded-xl' : 'size-12 rounded-2xl'} ${TINTS[type] ?? 'bg-ink-soft text-ink'}`}>
      <Icon size={small ? 20 : 24} aria-hidden />
    </span>
  );
}

const STATUS: Partial<Record<ClaimStatus, string>> = {
  FILED: 'bg-amber-100 text-amber-900', IN_REVIEW: 'bg-amber-100 text-amber-900', MORE_INFO: 'bg-orange-100 text-orange-900',
  APPROVED: 'bg-green-100 text-green-900', REJECTED: 'bg-red-100 text-red-900',
};
/** The status in the chosen language; the server's English label is only a fallback. */
export function StatusTag({ status, label }: { status: ClaimStatus; label: string }) {
  const { t } = useApp();
  return <span className={`tag ${STATUS[status] ?? ''}`}>{status ? t(statusKey(status)) : label}</span>;
}
