import { Linking, Platform } from 'react-native';
import type { LngLatPoint } from '@/api/types';

/** URL that opens the phone's maps app at the venue (spec Screen 2 AC 5). */
export function directionsUrl(p: LngLatPoint, label: string, os: string = Platform.OS): string {
  const name = encodeURIComponent(label);
  if (os === 'ios') return `http://maps.apple.com/?daddr=${p.lat},${p.lng}&q=${name}`;
  return `geo:${p.lat},${p.lng}?q=${p.lat},${p.lng}(${name})`;
}

export async function openDirections(p: LngLatPoint, label: string) {
  const url = directionsUrl(p, label);
  try {
    await Linking.openURL(url);
  } catch {
    // No maps app: fall back to Google Maps on the web.
    await Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lng}`);
  }
}
