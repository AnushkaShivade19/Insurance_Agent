/** One photo for each kind of insurance, as small WebP files for slow networks (sources in docs/brand/PHOTOS.md).
    `small` is for tiles and rows; the full size is for page headers. */
const TYPES = new Set(['HEALTH', 'LIFE', 'VEHICLE', 'CROP', 'PROPERTY', 'LIVESTOCK']);
export const photoFor = (type: string, small = false) =>
  `/img/${TYPES.has(type) ? type.toLowerCase() : 'rules'}${small ? '-sm' : ''}.webp`;

/** Where the people (or the animal, or the tractor) are in each photo, so any crop keeps them in view. */
const FOCUS: Record<string, string> = {
  HEALTH: '55% 50%', LIFE: '50% 14%', CROP: '50% 20%', LIVESTOCK: '42% 55%', PROPERTY: '62% 50%', VEHICLE: '52% 62%',
};
export const focusFor = (type: string) => FOCUS[type] ?? '50% 50%';

export const SAKHI = { face: '/img/sakhi.webp' };
export const LOGO = '/img/logo.webp';
