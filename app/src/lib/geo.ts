import type { BBox, LngLatPoint } from '@/api/types';

/** City centre (MG Road) used to rank when the user hasn't shared location (spec A8). */
export const CITY_CENTRE: LngLatPoint = { lng: 77.5946, lat: 12.9716 };

/** Rough box around Bengaluru, used to open the map. */
export const CITY_BBOX: BBox = [77.45, 12.84, 77.75, 13.1];

/** Seed neighbourhoods and a few more, with approximate centres. */
export const LOCALITIES: { name: string; point: LngLatPoint }[] = [
  { name: 'Indiranagar', point: { lng: 77.6408, lat: 12.9784 } },
  { name: 'Koramangala', point: { lng: 77.6271, lat: 12.9352 } },
  { name: 'HSR Layout', point: { lng: 77.6501, lat: 12.9116 } },
  { name: 'Church Street', point: { lng: 77.6033, lat: 12.9756 } },
  { name: 'Malleshwaram', point: { lng: 77.5713, lat: 13.0035 } },
  { name: 'Cubbon Park', point: { lng: 77.5929, lat: 12.9763 } },
  { name: 'Basavanagudi', point: { lng: 77.5738, lat: 12.9416 } },
  { name: 'Jayanagar', point: { lng: 77.5838, lat: 12.925 } },
  { name: 'Whitefield', point: { lng: 77.7499, lat: 12.9698 } },
];

/** Great-circle distance in km. */
export function distanceKm(a: LngLatPoint, b: LngLatPoint): number {
  const R = 6371;
  const toRad = (x: number) => (x * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

export function nearestLocality(p: LngLatPoint): string {
  let best = LOCALITIES[0];
  let bestD = Infinity;
  for (const l of LOCALITIES) {
    const d = distanceKm(p, l.point);
    if (d < bestD) {
      bestD = d;
      best = l;
    }
  }
  return best.name;
}

export function inBBox(p: LngLatPoint, b: BBox): boolean {
  return p.lng >= b[0] && p.lng <= b[2] && p.lat >= b[1] && p.lat <= b[3];
}

/**
 * Snaps a box outward to a grid so small pans reuse the same query (and cache
 * entry) instead of refetching on every frame.
 */
export function snapBBox(b: BBox, step = 0.01): BBox {
  const down = (n: number) => Math.floor(n / step) * step;
  const up = (n: number) => Math.ceil(n / step) * step;
  const r = (n: number) => Math.round(n * 1e5) / 1e5;
  return [r(down(b[0])), r(down(b[1])), r(up(b[2])), r(up(b[3]))];
}

export function formatKm(km: number): string {
  return km < 10 ? `${km.toFixed(1)} km` : `${Math.round(km)} km`;
}
